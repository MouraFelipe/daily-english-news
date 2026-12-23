import json
from pathlib import Path

import pytest

from pipeline.adaptation import AdaptationError, AiUnavailable
from pipeline.checks import LEVELS, check_level
from pipeline.edition import adapt_edition, candidates, edition_article, index_entry, read_index, save, slug

from helpers import CONFIG, TODAY, adaptation, article, feed, item

SITE_EDITIONS = Path(__file__).resolve().parent.parent / "site" / "editions"


class FakeEditor:
    def __init__(self, *results):
        self.results = list(results)

    def adapt(self, story):
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return {**adaptation(), "adapted_by": "test"}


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


def adapt(titles, *results, amount=3, **options):
    stories = [article(title) for title in titles.split()]
    ready = adapt_edition(stories, FakeEditor(*results), amount, log=lambda text: None, **options)
    return [story["id"] for story in ready]


def test_story_with_a_problem_is_replaced_by_the_next_one():
    assert adapt("one two three four", "ok", AdaptationError("ruim"), "ok", "ok") == ["one", "three", "four"]


def test_edition_does_not_try_the_whole_queue():
    assert adapt("a b c d e f g h", *[AdaptationError("ruim")] * 6) == []


def test_edition_goes_out_with_what_is_ready_when_the_ai_stops():
    assert adapt("one two three", "ok", AiUnavailable("caiu")) == ["one"]


def test_edition_goes_out_with_what_is_ready_when_time_is_over():
    times = iter([0, 50 * 60, 80 * 60])
    assert adapt("one two three", "ok", "ok", minutes=75, clock=lambda: next(times)) == ["one", "two"]


def test_first_story_is_awaited_even_when_it_takes_too_long():
    times = iter([0, 100 * 60])
    assert adapt("one two", AdaptationError("ruim"), "ok", minutes=75, clock=lambda: next(times)) == ["two"]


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
        assert list(story["levels"]) == list(LEVELS)
        assert [problem for name in LEVELS for problem in check_level(name, story["levels"][name])] == []
        assert story["source"]["url"].startswith("https://")
        assert story["source"]["license"] and story["source"]["published"] and story["adapted_by"]
