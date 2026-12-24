"""Comando do projeto: `python -m pipeline` gera a edição do dia; `--check` só testa as fontes."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .adaptation import Editor
from .edition import adapt_edition, candidates, save, today_in_brasilia
from .ingestion import Article, SourceReport

ROOT = Path(__file__).resolve().parent.parent
EDITIONS = ROOT / "site" / "editions"


def print_reports(reports: list[SourceReport]) -> None:
    print("Fontes:")
    for report in reports:
        if report.error:
            print(f"- {report.name}: FALHOU ({report.error})")
            continue
        skipped = ", ".join(f"{amount} {reason}" for reason, amount in report.skipped.items()) or "nenhuma"
        print(
            f"- {report.name}: {report.found} notícias, {report.usable} podem ser usadas "
            f"(mais nova: {report.newest}; fora: {skipped})"
        )


def print_picks(picks: list[Article]) -> None:
    print("Primeiras da fila:")
    for article in picks:
        print(f"- [{article.source}, {article.published}, {article.words} palavras] {article.title}\n  {article.link}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline", description="Gera a edição do dia do English News.")
    parser.add_argument("--check", action="store_true", help="só testa as fontes; não chama a IA nem grava nada")
    parser.add_argument("--force", action="store_true", help="refaz a edição mesmo se ela já existir")
    parser.add_argument("--date", type=date.fromisoformat, help="data da edição (AAAA-MM-DD); sem ela, vale hoje")
    options = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # mostra o andamento na hora e não trava no terminal do Windows
            stream.reconfigure(errors="replace", line_buffering=True)

    config = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    amount = config["articles_per_edition"]
    day = options.date or today_in_brasilia()
    if not options.check and not options.force and (EDITIONS / f"{day}.json").exists():
        print(f"A edição de {day} já existe. Use --force para refazer.")
        return 0

    ranked, reports = candidates(config, EDITIONS, day)
    print_reports(reports)
    print_picks(ranked[: amount * 2])
    if options.check:
        return 0 if len(ranked) >= amount else 1

    editor = Editor.from_environment()
    print(f"Adaptando com {editor.model}:")
    articles = adapt_edition(ranked, editor, amount)
    if not articles:
        print("Nenhuma notícia ficou pronta hoje; o site continua com a última edição.")
        return 1
    path = save(EDITIONS, {"date": day.isoformat(), "articles": articles})
    print(f"Edição pronta com {len(articles)} notícia(s): {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
