"""Edição: junta a coleta e a adaptação e grava os arquivos que o site lê."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .adaptation import AdaptationError, Editor, ProviderUnavailable
from .ingestion import Article, SourceReport, fetch, collect, rank, title_key

BRASILIA = timezone(timedelta(hours=-3))
INDEX = "index.json"
EXTRA_ATTEMPTS = 3


def today_in_brasilia() -> date:
    return datetime.now(BRASILIA).date()


def read_index(folder: Path) -> list[dict]:
    path = folder / INDEX
    return json.loads(path.read_text(encoding="utf-8"))["editions"] if path.exists() else []


def _write_json(path: Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def slug(title: str) -> str:
    """Endereço curto da notícia, sem cortar palavra no meio."""
    words = title_key(title).split()
    while len("-".join(words)) > 60 and len(words) > 1:
        words.pop()
    return "-".join(words)[:60] or "news"


def edition_article(article: Article, adapted: dict) -> dict:
    return {
        "id": slug(article.title),
        "category": adapted["category"],
        "source": {
            "name": article.source,
            "title": article.title,
            "url": article.link,
            "author": article.author,
            "published": article.published.isoformat() if article.published else "",
            "license": article.license,
            "license_url": article.license_url,
        },
        "adapted_by": adapted["adapted_by"],
        "levels": adapted["levels"],
    }


def index_entry(edition: dict) -> dict:
    """Resumo usado na lista de edições anteriores e para não repetir notícia."""
    return {
        "date": edition["date"],
        "articles": [
            {
                "id": article["id"],
                "category": article["category"],
                "title": article["levels"]["A2"]["title"],
                "source": article["source"]["name"],
                "url": article["source"]["url"],
            }
            for article in edition["articles"]
        ],
    }


def save(folder: Path, edition: dict) -> Path:
    path = folder / f"{edition['date']}.json"
    _write_json(path, edition)
    others = [entry for entry in read_index(folder) if entry["date"] != edition["date"]]
    editions = sorted([*others, index_entry(edition)], key=lambda entry: entry["date"], reverse=True)
    _write_json(folder / INDEX, {"editions": editions})
    return path


def candidates(
    config: dict, folder: Path, today: date, fetcher=fetch
) -> tuple[list[Article], list[SourceReport]]:
    """Notícias que podem sair hoje, já na ordem de preferência."""
    previous = [entry for entry in read_index(folder) if entry["date"] != today.isoformat()]
    used_links = {article["url"] for entry in previous for article in entry["articles"]}
    last_used: dict[str, str] = {}
    for entry in previous:
        for article in entry["articles"]:
            last_used[article["source"]] = max(entry["date"], last_used.get(article["source"], ""))
    articles, reports = collect(config, used_links, today, fetcher)
    return rank(articles, last_used), reports


def adapt_edition(ranked: list[Article], editors: list[Editor], amount: int, log=print) -> list[dict]:
    """Adapta até completar a edição. Notícia com problema é trocada pela próxima da fila."""
    editors = list(editors)
    ready: list[dict] = []
    for article in ranked[: amount + EXTRA_ATTEMPTS]:
        log(f"- {article.source}: {article.title}")
        while editors:
            try:
                ready.append(edition_article(article, editors[0].adapt(article)))
                break
            except AdaptationError as error:
                log(f"  descartada: {error}")
                break
            except ProviderUnavailable as error:
                log(f"  {editors[0].name} indisponível: {error}")
                editors.pop(0)
        if len(ready) == amount or not editors:
            break
    return ready
