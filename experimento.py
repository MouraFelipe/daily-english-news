"""Teste 4: refaz as notícias já publicadas com o programa novo, do jeito que ele vai rodar todo dia."""
import json
import sys
import time
from datetime import date
from pathlib import Path

from pipeline import adaptation
from pipeline.ingestion import Article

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
texts, info = json.loads(Path("originais.json").read_text()), old["source"]
article = Article(
    title=info["title"], link=info["url"], source=info["name"], license=info["license"], license_url=info["license_url"],
    published=date.fromisoformat(info["published"]), text=texts[f"{day} {index}"]["texto"], author=info["author"],
)
start = time.time()
adapted = adaptation.Editor(post=post).adapt(article)
print("@@NOTICIA@@ " + json.dumps({"id": old["id"], "source": old["source"], **adapted}, ensure_ascii=False))
print(f"Pronta em {(time.time() - start) / 60:.0f} minutos")
