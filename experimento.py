"""Teste 4: refaz as notícias já publicadas com o programa novo, do jeito que ele vai rodar todo dia."""
import json
import sys
import time
from datetime import date
from pathlib import Path

from pipeline import adaptation
from pipeline.ingestion import collect, fetch

sys.stdout.reconfigure(line_buffering=True)
day, index = sys.argv[1], int(sys.argv[2])


def post(url, key, payload):
    start = time.time()
    answer = adaptation._post(url, key, payload)
    timings, schema = answer.get("timings", {}), payload["response_format"]["json_schema"]["schema"]["properties"]
    print("@@PEDIDO@@ " + json.dumps({
        "tipo": "+".join(schema)[:40], "s": round(time.time() - start), "lidos": timings.get("prompt_n"),
        "reapr": timings.get("cache_n"), "escritos": timings.get("predicted_n"), "leitura": timings.get("prompt_per_second"),
        "escrita": timings.get("predicted_per_second"), "pedido": payload["messages"][1]["content"][-700:],
        "resposta": answer["choices"][0]["message"]["content"]}, ensure_ascii=False))
    return answer


old = json.loads(Path(f"site/editions/{day}.json").read_text())["articles"][index]
articles, _ = collect(json.loads(Path("sources.json").read_text()), set(), date.today(), fetch)
article = next(item for item in articles if item.link == old["source"]["url"])
start = time.time()
adapted = adaptation.Editor(post=post).adapt(article)
print("@@NOTICIA@@ " + json.dumps({"id": old["id"], "source": old["source"], **adapted}, ensure_ascii=False))
print(f"Pronta em {(time.time() - start) / 60:.0f} minutos")
