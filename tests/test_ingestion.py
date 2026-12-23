import io
import json
from datetime import date
from pathlib import Path

import pytest

from pipeline.ingestion import clean_text, collect, fetch, html_to_text, normalize_link, parse_feed, rank

from helpers import CONFIG, LONG_TEXT, SOURCE, TODAY, article, feed, item


def reasons(config, *items, used=frozenset()):
    articles, reports = collect(config, set(used), TODAY, lambda url: feed(*items))
    return articles, reports[0].skipped


def test_html_to_text_keeps_paragraphs_and_drops_captions_and_scripts():
    html = (
        "<p>First &amp; best.</p><figure><img src='x'><figcaption>Photo by Ana</figcaption></figure>"
        "<script>alert(1)</script><p>Second\n line.</p>"
    )
    assert html_to_text(html) == "First & best.\nSecond line."


def test_clean_text_removes_what_is_around_the_story():
    text = "\n".join(
        [
            "2 min read",
            "Written by Ana",
            "The story.",
            "Explore the data →",
            "The end of it.",
            "The post Story appeared first on Test News.",
            "Share",
            "Another story you may like",
        ]
    )
    source = {"drop_lines": ["Written by "], "stop_at": ["share"]}
    assert clean_text(text, source) == "The story.\nThe end of it."


class FlakySite:
    """Site que falha algumas vezes antes de responder."""

    def __init__(self, failures):
        self.failures = failures
        self.calls = 0

    def __call__(self, request, timeout):
        self.calls += 1
        if self.calls <= self.failures:
            raise TimeoutError("timed out")
        return io.BytesIO(b"feed")


def test_fetch_tries_again_before_giving_up():
    site, waits = FlakySite(failures=2), []
    assert fetch("https://news.example/feed", opener=site, sleep=waits.append) == b"feed"
    assert waits == [5, 10]
    with pytest.raises(TimeoutError):
        fetch("https://news.example/feed", opener=FlakySite(failures=3), sleep=waits.append)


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


def test_posts_that_are_not_news_are_left_out_by_the_title():
    config = {**CONFIG, "sources": [{**SOURCE, "skip_titles": ["My Job"]}]}
    assert reasons(config, item(title="My job: Ana Lima")) == ([], {"não é notícia": 1})


def test_story_already_published_is_left_out():
    assert reasons(CONFIG, item(), used={"https://news.example/park"}) == ([], {"já publicada": 1})


def test_story_republished_from_another_outlet_is_left_out():
    config = {**CONFIG, "sources": [{**SOURCE, "skip_phrases": ["originally published"]}]}
    partner = item(body="This story was Originally Published by a partner. " + LONG_TEXT)
    assert reasons(config, partner) == ([], {"texto de terceiros": 1})


def test_global_voices_signature_line_is_not_taken_for_a_republication():
    """Todo texto da Global Voices traz "Originally published on Global Voices"; só os de parceiros ficam de fora."""
    config = json.loads((Path(__file__).parent.parent / "sources.json").read_text(encoding="utf-8"))
    source = next(source for source in config["sources"] if source["name"] == "Global Voices")
    own = item(body="Originally published on Global Voices</p><p>" + LONG_TEXT)
    partner = item(
        title="Partner story",
        link="https://news.example/partner",
        body="The following version has been edited and republished on Global Voices.</p><p>" + LONG_TEXT,
    )
    articles, skipped = reasons({**config, "sources": [source]}, own, partner)
    assert [article.title for article in articles] == ["A new park"]
    assert articles[0].text == LONG_TEXT.strip()
    assert skipped == {"texto de terceiros": 1}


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
    last_used = {"A": "2026-12-20", "B": "2026-12-19"}
    assert [story.title for story in rank(stories, last_used)] == ["c", "b", "a new", "a old"]
    assert [story.title for story in rank(stories, last_used, every_day={"A"})] == ["a new", "c", "b", "a old"]
