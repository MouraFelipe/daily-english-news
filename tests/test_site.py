"""O site em um navegador de verdade, lendo edições gravadas pelo próprio programa."""
import functools
import http.server
import json
import os
import shutil
import threading
import time
from pathlib import Path

import pytest

from pipeline.edition import edition_article, save

from helpers import adaptation, article

playwright = pytest.importorskip("playwright.sync_api", reason="os testes do site precisam do Playwright")

SITE = Path(__file__).resolve().parent.parent / "site"
VOICE = Path(__file__).with_name("fake_voice.js").read_text(encoding="utf-8")
DANGEROUS = "<img src=x onerror=\"document.title='invadido'\">"


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".webmanifest": "application/manifest+json",
    }

    def log_message(self, *arguments):
        pass


class Server:
    def __init__(self, folder):
        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(folder)))
        self.url = f"http://127.0.0.1:{self.http.server_port}/"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def stop(self):
        self.http.shutdown()
        self.http.server_close()


def make_edition(day, *titles):
    stories = []
    for title in titles:
        adapted = adaptation()
        for name, level in adapted["levels"].items():
            level["title"] = f"{title} for {name}"
            level["title_pt"] = f"{title} em português"
        stories.append(edition_article(article(title), {**adapted, "adapted_by": "Modelo de teste"}))
    return {"date": day, "articles": stories}


@pytest.fixture(scope="session")
def browser():
    with playwright.sync_playwright() as tool:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        browser = tool.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        yield browser
        browser.close()


@pytest.fixture
def site(tmp_path):
    folder = tmp_path / "site"
    shutil.copytree(SITE, folder, ignore=shutil.ignore_patterns("editions"))
    save(folder / "editions", make_edition("2026-12-20", "Old park"))
    save(folder / "editions", make_edition("2026-12-21", "New park", "Second park", "Third park"))
    server = Server(folder)
    server.folder = folder
    yield server
    server.stop()


@pytest.fixture
def open_page(browser):
    """Abre páginas do tamanho de um celular e, no fim, falha se alguma teve erro de JavaScript."""
    contexts, errors = [], []

    def open_page(url, script="", offline_copy=False, **options):
        options = {"viewport": {"width": 390, "height": 844}, **options}
        context = browser.new_context(service_workers="allow" if offline_copy else "block", **options)
        contexts.append(context)
        context.add_init_script(script + ";" + VOICE)
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        page.wait_for_selector("main :is(h1, h2, .notice)")
        return page

    yield open_page
    for context in contexts:
        context.close()
    assert errors == []


def publish(site, edition):
    """Grava uma edição com o site já aberto."""
    folder = site.folder / "editions"
    # o servidor de teste só percebe mudanças feitas em outro segundo; o GitHub Pages não tem esse limite
    for path in (save(folder, edition), folder / "index.json"):
        os.utime(path, (time.time() + 60,) * 2)


def titles(page):
    return page.locator(".story h2").all_text_contents()


def open_story(open_page, site, **options):
    page = open_page(site.url + "#2026-12-21-new-park", **options)
    page.wait_for_selector(".reading")
    return page


def test_front_page_shows_the_newest_edition_at_level_a2(open_page, site):
    page = open_page(site.url)
    assert titles(page) == ["New park for A2", "Second park for A2", "Third park for A2"]
    assert page.locator("#date").text_content() == "Monday, December 21, 2026"
    assert page.locator(".archive a").all_text_contents() == ["Sunday, December 20, 2026"]


def test_level_changes_everywhere_and_is_remembered(open_page, site):
    page = open_page(site.url)
    page.locator('input[value="B1"]').check()
    page.wait_for_function("document.querySelector('.story h2').textContent.includes('B1')")
    page.locator(".story h2 a").first.click()
    page.wait_for_selector(".reading")
    assert page.locator("h1").text_content() == "New park for B1"
    page.reload()
    page.wait_for_selector(".reading")
    assert page.locator("h1").text_content() == "New park for B1"
    assert page.title() == "New park for B1 | English News"


def test_sentence_shows_and_hides_its_translation(open_page, site):
    page = open_story(open_page, site)
    sentence = page.locator(".sentence").nth(1)
    assert not sentence.locator(".gloss").is_visible()
    sentence.locator(".en").click()
    assert "O novo parque é perto de um rio grande." in sentence.locator(".gloss").text_content()
    assert page.locator(".gloss:visible").count() == 1
    sentence.locator(".en").click()
    assert page.locator(".gloss:visible").count() == 0


def test_marked_word_shows_its_meaning_and_is_marked_only_once(open_page, site):
    page = open_story(open_page, site)
    assert page.locator(".text .word").all_text_contents() == ["park", "near", "river"]
    page.locator(".text .word", has_text="river").click()
    assert page.locator(".gloss:visible b").text_content() == "river: rio"


def test_translation_button_shows_everything_and_is_remembered(open_page, site):
    page = open_story(open_page, site)
    page.get_by_role("button", name="Tradução").click()
    assert page.locator(".gloss:visible").count() == page.locator(".sentence").count()
    assert page.get_by_text("New park em português").is_visible()
    page.reload()
    page.wait_for_selector(".reading")
    assert page.locator(".gloss:visible").count() == page.locator(".sentence").count()


def test_reading_aloud_follows_the_text_until_the_end(open_page, site):
    page = open_story(open_page, site)
    page.get_by_role("button", name="Ouvir", exact=True).click()
    page.wait_for_function("window.spoken.length === 12")
    page.get_by_role("button", name="Ouvir", exact=True).wait_for()
    spoken = page.evaluate("window.spoken")
    assert [item["text"] for item in spoken] == page.locator(".sentence > .en").all_text_contents()
    assert {(item["lang"], item["rate"]) for item in spoken} == {("en-US", 0.85)}
    assert page.locator(".speaking").count() == 0


def test_pause_continues_from_the_same_sentence(open_page, site):
    page = open_story(open_page, site, script="window.speechTime = 150")
    page.get_by_role("button", name="Ouvir", exact=True).click()
    page.wait_for_function("window.spoken.length === 3")
    page.get_by_role("button", name="Pausar").click()
    page.wait_for_timeout(300)
    assert page.evaluate("window.spoken.length") == 3
    page.get_by_role("button", name="Ouvir", exact=True).click()
    page.wait_for_function("window.spoken.length === 4")
    assert page.locator(".sentence").nth(2).get_attribute("class") == "sentence speaking"


def test_leaving_the_story_stops_the_voice(open_page, site):
    page = open_story(open_page, site, script="window.speechTime = 200")
    page.get_by_role("button", name="Ouvir", exact=True).click()
    page.wait_for_function("window.spoken.length === 1")
    page.get_by_role("link", name="Voltar", exact=True).click()
    page.wait_for_selector(".stories")
    page.wait_for_timeout(500)
    assert page.evaluate("window.spoken.length") == 1


def test_device_without_english_voice_gets_an_explanation(open_page, site):
    page = open_story(open_page, site, script='window.voices = [{ name: "Luciana", lang: "pt-BR" }]')
    page.get_by_role("button", name="Ouvir", exact=True).click()
    page.get_by_text("não tem uma voz em inglês").wait_for()
    assert page.evaluate("window.spoken") == []


def test_questions_are_corrected_and_remembered(open_page, site):
    page = open_story(open_page, site)
    questions = page.locator(".question")
    for number, choice in enumerate((0, 0, 2)):
        questions.nth(number).locator(".option").nth(choice).click()
    assert page.get_by_text("Você acertou 2 de 3.").is_visible()
    assert questions.nth(2).locator(".option.wrong").text_content().startswith("Near the airport")
    assert questions.nth(2).locator(".option.right").text_content().startswith("Near the river")
    page.reload()
    page.get_by_text("Você acertou 2 de 3.").wait_for()
    page.get_by_role("link", name="Voltar", exact=True).click()
    page.wait_for_selector(".stories")
    assert "Você acertou 2 de 3" in page.locator(".story").first.text_content()
    page.go_back()
    page.get_by_role("button", name="Responder de novo").click()
    assert page.locator(".option:enabled").count() == 9


def test_old_answers_do_not_mark_the_questions_of_a_remade_edition(open_page, site):
    page = open_story(open_page, site)
    page.locator(".question").first.locator(".option").first.click()
    edition = make_edition("2026-12-21", "New park")
    edition["articles"][0]["levels"]["A2"]["questions"][0]["question"] = "Who made the park?"
    publish(site, edition)
    page.reload()
    page.get_by_text("Who made the park?").wait_for()
    assert page.locator(".option:enabled").count() == 9


def test_perfect_score_suggests_the_next_level(open_page, site):
    page = open_story(open_page, site)
    for number in range(3):
        page.locator(".question").nth(number).locator(".option").first.click()
    page.get_by_role("button", name="Ler no B1").click()
    page.wait_for_function("document.querySelector('h1').textContent.includes('B1')")


def test_story_gives_credit_to_the_source(open_page, site):
    page = open_story(open_page, site)
    credit = page.locator(".credit")
    assert credit.get_by_role("link", name="New park").get_attribute("href") == "https://news.example/new-park"
    assert "Por Ana Lima, Test News, 20 de dezembro de 2026" in credit.text_content()
    assert credit.get_by_role("link", name="CC BY 4.0").is_visible()
    assert "Modelo de teste" in credit.text_content()


@pytest.mark.parametrize("address", ["#nada", "#2020-01-01", "#2026-12-21-noticia-que-saiu", "#%E0%A4%A"])
def test_unknown_address_falls_back_to_a_front_page(open_page, site, address):
    assert len(titles(open_page(site.url + address))) == 3


def test_old_edition_opens_and_links_back_to_the_newest(open_page, site):
    page = open_page(site.url + "#2026-12-20")
    assert titles(page) == ["Old park for A2"]
    page.get_by_role("link", name="Ver a mais nova").click()
    page.wait_for_function("document.querySelectorAll('.story').length === 3")


def test_long_archive_starts_short(open_page, site):
    for day in range(1, 19):
        save(site.folder / "editions", make_edition(f"2026-11-{day:02}", "Older park"))
    page = open_page(site.url)
    assert page.locator(".archive li").count() == 12
    page.get_by_role("button", name="Ver todas as 19").click()
    assert page.locator(".archive li").count() == 19


def test_text_from_outside_is_never_read_as_html(open_page, site):
    edition = make_edition("2026-12-22", "Danger")
    story = edition["articles"][0]
    story["source"]["title"] = story["source"]["author"] = DANGEROUS
    for level in story["levels"].values():
        level["title"] = level["title_pt"] = DANGEROUS
        level["paragraphs"][0][0] = {"en": DANGEROUS, "pt": DANGEROUS}
        level["vocabulary"][0]["pt"] = level["questions"][0]["question"] = level["questions"][0]["options"][1] = DANGEROUS
    save(site.folder / "editions", edition)
    page = open_page(site.url)
    page.locator(".story h2 a").click()
    page.wait_for_selector(".reading")
    page.get_by_role("button", name="Tradução").click()
    assert page.locator("img").count() == 0
    assert "invadido" not in page.title().split("|")[-1]


def test_failed_download_can_be_tried_again(open_page, site):
    index = site.folder / "editions" / "index.json"
    hidden = index.rename(index.with_suffix(".off"))
    page = open_page(site.url)
    page.get_by_text("Não deu para carregar as notícias").wait_for()
    hidden.rename(index)
    page.get_by_role("button", name="Tentar de novo").click()
    page.wait_for_selector(".story")


def test_newest_edition_opens_without_internet(open_page, site):
    page = open_page(site.url, offline_copy=True)
    page.evaluate("navigator.serviceWorker.ready")
    page.wait_for_function("navigator.serviceWorker.controller !== null")
    site.stop()
    page.reload()
    page.wait_for_selector(".story")
    page.locator(".story h2 a").nth(1).click()
    page.wait_for_selector(".reading")
    assert page.locator("h1").text_content() == "Second park for A2"


def test_tomorrows_edition_waits_for_its_day_and_then_opens_without_internet(open_page, site):
    save(site.folder / "editions", make_edition("2999-01-02", "Future park"))
    page = open_page(site.url, offline_copy=True)
    assert titles(page) == ["New park for A2", "Second park for A2", "Third park for A2"]
    assert page.locator(".archive a").all_text_contents() == ["Sunday, December 20, 2026"]
    page.wait_for_function("navigator.serviceWorker.controller !== null")
    site.stop()
    page.clock.set_fixed_time("2999-01-01T23:59:00")
    page.reload()
    page.wait_for_selector(".story")
    assert titles(page)[0] == "New park for A2"
    page.clock.set_fixed_time("2999-01-02T06:00:00")
    page.reload()
    page.wait_for_selector(".story")
    assert titles(page) == ["Future park for A2"]


def test_site_works_where_the_browser_forbids_storage(open_page, site):
    forbid = "Object.defineProperty({}, '{}', {{ get() {{ throw new Error('proibido'); }} }})"
    script = ";".join([forbid.format("window", "localStorage"), forbid.format("navigator", "serviceWorker")])
    page = open_page(site.url, script=script)
    page.locator('input[value="A1"]').check()
    page.locator(".story h2 a", has_text="New park for A1").click()
    page.locator(".question .option").first.click()
    page.locator(".explanation", has_text="perto do rio").wait_for()


def test_new_edition_replaces_the_saved_copy(open_page, site):
    page = open_page(site.url, offline_copy=True)
    page.wait_for_function("navigator.serviceWorker.controller !== null")
    publish(site, make_edition("2026-12-22", "Fresh park"))
    page.reload()
    page.wait_for_selector(".story")
    assert titles(page) == ["Fresh park for A2"]


@pytest.mark.parametrize("width", [390, 768])
def test_number_in_the_headline_does_not_go_past_the_screen(open_page, site, width):
    """Na fonte estreita, os números ficam mais largos que as letras."""
    edition = make_edition("2026-12-22", "New park")
    edition["articles"][0]["levels"]["A1"]["title"] = "Modern dog genetic lines started 1,000 years ago"
    publish(site, edition)
    page = open_page(site.url, viewport={"width": width, "height": 800})
    page.locator('input[value="A1"]').check()
    page.wait_for_selector(".headline.set[data-level=A1]")
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") == 0


@pytest.mark.parametrize("width", [320, 390, 768, 1280])
def test_published_edition_fits_every_screen(open_page, width):
    server = Server(SITE)
    newest = json.loads((SITE / "editions" / "index.json").read_text(encoding="utf-8"))["editions"][0]
    addresses = ["", *(f"#{newest['date']}-{story['id']}" for story in newest["articles"])]
    page = open_page(server.url, viewport={"width": width, "height": 800})
    for address in addresses:
        page.goto(server.url + address)
        page.wait_for_selector(".reading" if address else ".stories")
        for level in ("A1", "A2", "B1"):
            page.locator(f'input[value="{level}"]').check()
            page.wait_for_function(f"document.querySelector('.headline').dataset.level === '{level}'")
            extra = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            assert extra == 0, f"{address or 'primeira página'} no {level} passa {extra}px da tela"
    server.stop()
