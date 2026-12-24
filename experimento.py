"""Teste 11: a conferência final, com a frase anterior à vista, nas edições já publicadas."""
import json
import sys
import time
from datetime import date
from pathlib import Path

from pipeline.adaptation import CHECK_SCHEMA, Editor
from pipeline.ingestion import Article
from pipeline.prompts import EDITOR, article_source, check_prompt

sys.stdout.reconfigure(line_buffering=True)
day, index = sys.argv[1], int(sys.argv[2])
info = json.loads(Path(f"site/editions/{day}.json").read_text())["articles"][index]["source"]
article = Article(
    title=info["title"], link=info["url"], source=info["name"], license=info["license"], license_url=info["license_url"],
    published=date.fromisoformat(info["published"]), author=info["author"],
    text=json.loads(Path("originais.json").read_text())[f"{day} {index}"]["texto"],
)
editor, source = Editor(), article_source(article)
for item in json.loads(Path("frases.json").read_text()):
    if (item["dia"], item["indice"]) != (day, index):
        continue
    start = time.time()
    answer = editor._ask(EDITOR, check_prompt(source, item["frase"], item["antes"]), CHECK_SCHEMA)
    print("@@VEZ@@ " + json.dumps({**item, "jeito": "F", "errada": answer["wrong"], "resposta": answer, "s": round(time.time() - start, 1)}, ensure_ascii=False))
