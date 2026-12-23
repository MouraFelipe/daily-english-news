"""Coleta: baixa os feeds, padroniza os itens, tira repetidas e ordena as candidatas do dia."""
from __future__ import annotations

import calendar
import re
import time
import unicodedata
import urllib.request
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import feedparser

USER_AGENT = "english-news/1.0 (+https://github.com/MouraFelipe/english-news)"
TIMEOUT_SECONDS = 30
MAX_FEED_BYTES = 15 * 1024 * 1024


@dataclass
class Article:
    """Notícia original, como veio da fonte."""

    title: str
    link: str
    source: str
    license: str
    license_url: str
    published: date | None
    text: str
    author: str = ""
    tags: list[str] = field(default_factory=list)

    @property
    def words(self) -> int:
        return len(self.text.split())


@dataclass
class SourceReport:
    """Resultado da coleta de uma fonte, para o log."""

    name: str
    found: int = 0
    usable: int = 0
    newest: date | None = None
    error: str = ""
    skipped: dict[str, int] = field(default_factory=dict)


_BREAK = "\x00"  # separa parágrafos; quebra de linha comum no HTML é só espaço


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "figure", "figcaption", "aside", "iframe", "noscript", "svg"}
    BLOCK = {"p", "div", "br", "li", "ul", "ol", "blockquote", "tr", "section", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skipping += 1
        elif tag in self.BLOCK:
            self.parts.append(_BREAK)

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skipping = max(0, self._skipping - 1)
        elif tag in self.BLOCK:
            self.parts.append(_BREAK)

    def handle_data(self, data):
        if not self._skipping:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    """Texto puro, um parágrafo por linha, sem legendas de foto."""
    extractor = _TextExtractor()
    extractor.feed(html or "")
    extractor.close()
    lines = (re.sub(r"\s+", " ", line).strip() for line in "".join(extractor.parts).split(_BREAK))
    return "\n".join(line for line in lines if line)


# linhas que qualquer site coloca em volta da notícia: rodapé do WordPress, tempo de leitura e links "veja mais →"
_NOISE = re.compile(r"^(the post .+ appeared first on .+|\d+ min read|.*→)$", re.IGNORECASE)


def clean_text(text: str, source: dict) -> str:
    """Deixa só a notícia. `drop_lines` e `stop_at` vêm do sources.json, porque cada site tem as suas sobras."""
    drop = tuple(prefix.lower() for prefix in source.get("drop_lines", []))
    stop = {line.lower() for line in source.get("stop_at", [])}
    kept = []
    for line in text.split("\n"):
        lowered = line.lower()
        if lowered in stop:
            break
        if not _NOISE.match(line) and not (drop and lowered.startswith(drop)):
            kept.append(line)
    return "\n".join(kept)


def normalize_link(url: str) -> str:
    """Mesma notícia, mesmo link: sem parâmetros de rastreio, sem âncora e sem barra no fim."""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(("utm_", "fbclid", "gclid"))]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))


def title_key(title: str) -> str:
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", plain.lower()).strip()


def fetch(url: str, attempts: int = 3, opener=urllib.request.urlopen, sleep=time.sleep) -> bytes:
    """Baixa o feed. Os sites às vezes não respondem de primeira, então tenta de novo antes de desistir."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, */*"})
    for attempt in range(1, attempts + 1):
        try:
            with opener(request, timeout=TIMEOUT_SECONDS) as response:
                return response.read(MAX_FEED_BYTES)
        except OSError:
            if attempt == attempts:
                raise
            sleep(5 * attempt)
    raise AssertionError("attempts precisa ser pelo menos 1")


def _published(entry) -> date | None:
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key)
        if value:
            return datetime.fromtimestamp(calendar.timegm(value), timezone.utc).date()
    return None


def parse_feed(data: bytes, source: dict) -> list[Article]:
    parsed = feedparser.parse(data)
    if not parsed.entries:
        raise ValueError(f"feed vazio ou inválido ({parsed.get('bozo_exception', 'sem itens')})")
    articles = []
    for entry in parsed.entries:
        title = html_to_text(entry.get("title", "")).replace("\n", " ")
        link = entry.get("link", "")
        if not title or not link.startswith(("http://", "https://")):
            continue
        # alguns feeds trazem o texto inteiro em "content" e outros só em "summary": fica o maior
        bodies = [part.get("value", "") for part in entry.get("content", [])] + [entry.get("summary", "")]
        text = max((html_to_text(body) for body in bodies), key=len)
        articles.append(
            Article(
                title=title,
                link=normalize_link(link),
                source=source["name"],
                license=source["license"],
                license_url=source["license_url"],
                published=_published(entry),
                text=clean_text(text, source),
                author=html_to_text(entry.get("author", "")).replace("\n", " "),
                tags=[tag["term"] for tag in entry.get("tags", []) if tag.get("term")],
            )
        )
    return articles


def skip_reason(article: Article, config: dict, source: dict, used_links: set[str], today: date) -> str:
    """Por que a notícia fica de fora. Vazio quando ela pode ser usada."""
    if article.link in used_links:
        return "já publicada"
    if article.published is None:
        return "sem data"
    if article.published < today - timedelta(days=config["max_age_days"]):
        return "antiga"
    if article.words < config["min_words"]:
        return "texto curto"
    if any(phrase.lower() in article.title.lower() for phrase in source.get("skip_titles", [])):
        return "não é notícia"
    haystack = f"{article.title}\n{article.text}".lower()
    if any(phrase.lower() in haystack for phrase in source.get("skip_phrases", [])):
        return "texto de terceiros"
    if any(re.search(rf"\b{re.escape(word)}", haystack, re.IGNORECASE) for word in config.get("skip_words", [])):
        return "assunto evitado"
    return ""


def collect(config: dict, used_links: set[str], today: date, fetcher=fetch) -> tuple[list[Article], list[SourceReport]]:
    """Lê todas as fontes. Uma fonte fora do ar vira aviso e não derruba as outras."""
    articles: list[Article] = []
    reports: list[SourceReport] = []
    seen_links: set[str] = set()
    seen_titles: set[str] = set()
    for source in config["sources"]:
        report = SourceReport(source["name"])
        reports.append(report)
        try:
            items = parse_feed(fetcher(source["feed"]), source)
        except Exception as error:  # rede, XML quebrado, bloqueio: registra e segue
            report.error = f"{type(error).__name__}: {error}"
            continue
        report.found = len(items)
        report.newest = max((item.published for item in items if item.published), default=None)
        for item in items:
            key = title_key(item.title)
            if item.link in seen_links or key in seen_titles:
                reason = "repetida"
            else:
                reason = skip_reason(item, config, source, used_links, today)
            seen_links.add(item.link)
            seen_titles.add(key)
            if reason:
                report.skipped[reason] = report.skipped.get(reason, 0) + 1
            else:
                report.usable += 1
                articles.append(item)
    return articles, reports


def rank(articles: list[Article], last_used: dict[str, str], every_day: Collection[str] = ()) -> list[Article]:
    """Alterna as fontes para a edição ficar variada.

    As fontes de `every_day` abrem a fila todo dia e as outras se revezam: a que apareceu há mais tempo vem antes.
    Dentro de cada fonte, a notícia mais nova vem primeiro. `last_used` traz a data (AAAA-MM-DD) da última edição
    em que cada fonte apareceu.
    """
    pools: dict[str, list[Article]] = {}
    for article in sorted(articles, key=lambda item: item.published or date.min, reverse=True):
        pools.setdefault(article.source, []).append(article)
    order = sorted(pools, key=lambda name: (name not in every_day, last_used.get(name, "")))
    ranked = []
    while any(pools.values()):
        for name in order:
            if pools[name]:
                ranked.append(pools[name].pop(0))
    return ranked
