from datetime import date

import pytest

from pipeline.ingestion import collect, html_to_text, normalize_link, parse_feed, rank

from helpers import CONFIG, LONG_TEXT, SOURCE, TODAY, article, feed, item


def reasons(config, *items, used=frozenset()):
    articles, reports = collect(config, set(used), TODAY, lambda url: feed(*items))
    return articles, reports[0].skipped


def test_html_to_text_keeps_paragraphs_and_drops_captions_scripts_and_footer():
    html = (
        "<p>First &amp; best.</p><figure><img src='x'><figcaption>Photo by Ana</figcaption></figure>"
        "<script>alert(1)</script><p>Second\n line.</p><p>The post First appeared first on Test News.</p>"
    )
    assert html_to_text(html) == "First & best.\nSecond line."


@pytest.mark.parametrize(
    "url",
    [
        "https://News.example/park/",
        "https://news.example/park?utm_source=rss&utm_medium=feed",
        "https://news.example/park#comments",
    ],
)
def test_same_story_always_gets_the_same_link(url):
    assert normalize_link(url) == "https://news.example/park"


def test_normalize_link_keeps_parameters_that_identify_the_page():
    assert normalize_link("https://news.example/?p=42&utm_source=rss") == "https://news.example?p=42"


def test_parse_feed_keeps_origin_and_uses_the_longest_text():
    parsed = parse_feed(feed(item(title="Parks &amp; rivers")), SOURCE)[0]
    assert parsed.title == "Parks & rivers"
    assert parsed.text == LONG_TEXT.strip()
    assert (parsed.source, parsed.license, parsed.author) == ("Test News", "CC BY 4.0", "Ana Lima")
    assert parsed.published == date(2026, 12, 20)
    assert parsed.tags == ["City"]


@pytest.mark.parametrize("data", [b"", b"<html>blocked</html>", feed()])
def test_parse_feed_rejects_empty_or_broken_feeds(data):
    with pytest.raises(ValueError):
        parse_feed(data, SOURCE)


def test_repeated_link_or_title_is_used_only_once():
    articles, skipped = reasons(
        CONFIG,
        item(),
        item(title="Other title", link="https://news.example/park/?utm_source=x"),
        item(title="A NEW park!", link="https://news.example/copy"),
    )
    assert [a.title for a in articles] == ["A new park"]
    assert skipped == {"repetida": 2}


@pytest.mark.parametrize(
    "bad_item, reason",
    [
        (item(when=""), "sem data"),
        (item(when="Sun, 01 Nov 2026 10:00:00 +0000"), "antiga"),
        (item(body="Too short."), "texto curto"),
        (item(title="Murder in the park"), "assunto evitado"),
    ],
)
def test_stories_that_cannot_be_used_are_left_out_with_a_reason(bad_item, reason):
    articles, skipped = reasons(CONFIG, bad_item)
    assert articles == []
    assert skipped == {reason: 1}


def test_story_already_published_is_left_out():
    assert reasons(CONFIG, item(), used={"https://news.example/park"}) == ([], {"já publicada": 1})


def test_story_republished_from_another_outlet_is_left_out():
    config = {**CONFIG, "sources": [{**SOURCE, "skip_phrases": ["originally published"]}]}
    partner = item(body="This story was Originally Published by a partner. " + LONG_TEXT)
    assert reasons(config, partner) == ([], {"de outro veículo": 1})


def test_one_broken_source_does_not_stop_the_others():
    other = {**SOURCE, "name": "Broken", "feed": "https://broken.example/feed"}

    def fetcher(url):
        if "broken" in url:
            raise TimeoutError("sem resposta")
        return feed(item())

    articles, reports = collect({**CONFIG, "sources": [other, SOURCE]}, set(), TODAY, fetcher)
    assert len(articles) == 1
    assert "sem resposta" in reports[0].error
    assert reports[1].usable == 1


def test_rank_alternates_sources_and_starts_with_the_one_unused_for_longer():
    old, new = date(2026, 12, 10), date(2026, 12, 20)
    stories = [
        article("a old", "A", published=old),
        article("a new", "A", published=new),
        article("b", "B", published=old),
        article("c", "C", published=old),
    ]
    order = rank(stories, {"A": "2026-12-20", "B": "2026-12-19"})
    assert [story.title for story in order] == ["c", "b", "a new", "a old"]
