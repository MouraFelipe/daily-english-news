"""Comando do projeto: `python -m pipeline` gera a edição do dia; `--check` só testa as fontes."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .adaptation import PROVIDERS, available_editors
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
    parser = argparse.ArgumentParser(prog="python -m pipeline", description="Gera a edição do dia do Daily English News.")
    parser.add_argument("--check", action="store_true", help="só testa as fontes; não chama a IA nem grava nada")
    parser.add_argument("--force", action="store_true", help="refaz a edição de hoje mesmo se ela já existir")
    options = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # o terminal do Windows não conhece todos os caracteres

    config = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    amount = config["articles_per_edition"]
    today = today_in_brasilia()

    editors = []
    if not options.check:
        if (EDITIONS / f"{today}.json").exists() and not options.force:
            print(f"A edição de {today} já existe. Use --force para refazer.")
            return 0
        editors = available_editors()
        if not editors:
            print("Falta a chave da IA. Defina uma destas: " + " ou ".join(item["key"] for item in PROVIDERS.values()))
            return 1

    ranked, reports = candidates(config, EDITIONS, today)
    print_reports(reports)
    print_picks(ranked[:amount])
    if options.check:
        return 0 if len(ranked) >= amount else 1

    print("Adaptando:")
    articles = adapt_edition(ranked, editors, amount)
    if not articles:
        print("Nenhuma notícia ficou pronta hoje; o site continua com a última edição.")
        return 1
    path = save(EDITIONS, {"date": today.isoformat(), "articles": articles})
    print(f"Edição pronta com {len(articles)} notícia(s): {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
