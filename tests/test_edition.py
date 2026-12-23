import json
from pathlib import Path

import pytest

from pipeline.adaptation import AdaptationError, ProviderUnavailable, check_adaptation
from pipeline.edition import adapt_edition, candidates, edition_article, index_entry, read_index, save, slug

from helpers import CONFIG, TODAY, adaptation, article, feed, item

SITE_EDITIONS = Path(__file__).resolve().parent.parent / "site" / "editions"


class FakeEditor:
    def __init__(self, name, *results):
        self.name = name
        self.results = list(results)

    def adapt(self, story):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return {**adaptation(), "adapted_by": self.name}


def make_edition(day, *titles):
    adapted = {**adaptation(), "adapted_by": "test"}
    return {"date": day, "articles": [edition_article(article(title), adapted) for title in titles]}


def test_slug_is_short_and_never_cuts_a_word():
    assert slug("NASA’s “Moon” trip: 25 years!") == "nasas-moon-trip-25-years"
    assert slug("A community project trains women to become grassroots paralegals in Brazil") == (
        "a-community-project-trains-women-to-become-grassroots"
    )
    assert slug("日本") == "news"


def test_save_writes_the_edition_and_keeps_the_index_newest_first(tmp_path):
    save(tmp_path, make_edition("2026-12-20", "Old story"))
    save(tmp_path, make_edition("2026-12-21", "New story"))
    save(tmp_path, make_edition("2026-12-20", "Old story again"))
    assert [entry["date"] for entry in read_index(tmp_path)] == ["2026-12-21", "2026-12-20"]
    assert read_index(tmp_path)[1]["articles"][0]["id"] == "old-story-again"
    assert json.loads((tmp_path / "2026-12-21.json").read_text(encoding="utf-8"))["articles"][0]["id"] == "new-story"


def test_story_from_a_previous_edition_does_not_come_back(tmp_path):
    published = make_edition("2026-12-20", "Any")
    published["articles"][0]["source"]["url"] = "https://news.example/park"
    save(tmp_path, published)
    items = feed(item(), item(title="Fresh story", link="https://news.example/fresh"))
    ranked, _ = candidates(CONFIG, tmp_path, TODAY, lambda url: items)
    assert [story.title for story in ranked] == ["Fresh story"]


def test_remaking_today_can_use_the_same_stories(tmp_path):
    today = make_edition(TODAY.isoformat(), "Any")
    today["articles"][0]["source"]["url"] = "https://news.example/park"
    save(tmp_path, today)
    ranked, _ = candidates(CONFIG, tmp_path, TODAY, lambda url: feed(item()))
    assert [story.title for story in ranked] == ["A new park"]


def test_story_with_a_problem_is_replaced_by_the_next_one():
    stories = [article(title) for title in ("one", "two", "three", "four")]
    editor = FakeEditor("gemini", "ok", AdaptationError("ruim"), "ok", "ok")
    ready = adapt_edition(stories, [editor], 3, log=lambda text: None)
    assert [story["id"] for story in ready] == ["one", "three", "four"]


def test_second_provider_takes_over_when_the_first_one_stops():
    stories = [article(title) for title in ("one", "two")]
    first = FakeEditor("gemini", "ok", ProviderUnavailable("cota do dia"))
    second = FakeEditor("groq", "ok")
    ready = adapt_edition(stories, [first, second], 2, log=lambda text: None)
    assert [story["adapted_by"] for story in ready] == ["gemini", "groq"]


def test_no_provider_left_returns_what_is_ready():
    stories = [article(title) for title in ("one", "two", "three")]
    editor = FakeEditor("gemini", "ok", ProviderUnavailable("cota do dia"))
    assert len(adapt_edition(stories, [editor], 3, log=lambda text: None)) == 1


# --- edições publicadas no site ---

PUBLISHED = sorted(SITE_EDITIONS.glob("????-??-??.json"))


def test_index_lists_exactly_the_published_editions():
    editions = [json.loads(path.read_text(encoding="utf-8")) for path in reversed(PUBLISHED)]
    assert read_index(SITE_EDITIONS) == [index_entry(edition) for edition in editions]


@pytest.mark.parametrize("path", PUBLISHED, ids=lambda path: path.stem)
def test_published_edition_is_complete(path):
    edition = json.loads(path.read_text(encoding="utf-8"))
    assert edition["date"] == path.stem
    assert 1 <= len(edition["articles"]) <= 3
    assert len({story["id"] for story in edition["articles"]}) == len(edition["articles"])
    for story in edition["articles"]:
        content, problems, _ = check_adaptation(story)
        assert problems == []
        assert content["levels"] == story["levels"]
        assert story["source"]["url"].startswith("https://")
        assert story["source"]["license"] and story["source"]["published"]
