"""Teste: refaz uma notícia já publicada com o fluxo novo e mede o que a conferência pega no texto antigo."""
import json
import sys
import time
from datetime import date
from pathlib import Path

from pipeline import adaptation
from pipeline.checks import LEVELS, clean_text, lines_of
from pipeline.ingestion import collect, fetch
from pipeline.prompts import article_source

sys.stdout.reconfigure(line_buffering=True)
day, index, steps = sys.argv[1], int(sys.argv[2]), sys.argv[3]


def post(url, key, payload):
    start = time.time()
    answer = adaptation._post(url, key, payload)
    timings = answer.get("timings", {})
    print("@@PEDIDO@@ " + json.dumps({
        "s": round(time.time() - start), "lidos": timings.get("prompt_n"), "reaproveitados": timings.get("cache_n"),
        "escritos": timings.get("predicted_n"), "leitura": timings.get("prompt_per_second"),
        "escrita": timings.get("predicted_per_second"), "pedido": payload["messages"][1]["content"],
        "resposta": answer["choices"][0]["message"]["content"]}, ensure_ascii=False))
    return answer


old = json.loads(Path(f"site/editions/{day}.json").read_text())["articles"][index]
articles, _ = collect(json.loads(Path("sources.json").read_text()), set(), date.today(), fetch)
article = next(item for item in articles if item.link == old["source"]["url"])
print("@@ORIGINAL@@ " + json.dumps({"titulo": article.title, "texto": article.text, "link": article.link}, ensure_ascii=False))
editor = adaptation.Editor(post=post)

if "conferir" in steps:
    for name in reversed(LEVELS):
        lines = lines_of(clean_text(old["levels"][name]))
        wrong = editor._wrong_lines(name, article_source(article), lines)
        for line in lines:
            print("@@CONFERE@@ " + json.dumps([name, line, wrong.get(line, "")], ensure_ascii=False))

if "refazer" in steps:
    start = time.time()
    adapted = editor.adapt(article)
    print("@@NOTICIA@@ " + json.dumps({"source": old["source"], **adapted}, ensure_ascii=False))
    print(f"Pronta em {(time.time() - start) / 60:.0f} minutos")
