"""Teste 7: quatro formatos de conferência em cada frase das edições já publicadas."""
import json
import sys
import time
from datetime import date
from pathlib import Path

from pipeline.adaptation import _TEXT, Editor, _object
from pipeline.ingestion import Article
from pipeline.prompts import EDITOR, article_source

sys.stdout.reconfigure(line_buffering=True)
day, index, variants = sys.argv[1], int(sys.argv[2]), sys.argv[3]
info = json.loads(Path(f"site/editions/{day}.json").read_text())["articles"][index]["source"]
article = Article(
    title=info["title"], link=info["url"], source=info["name"], license=info["license"], license_url=info["license_url"],
    published=date.fromisoformat(info["published"]), author=info["author"],
    text=json.loads(Path("originais.json").read_text())[f"{day} {index}"]["texto"],
)
RULES = """You are now a strict fact-checker and English teacher. Someone rewrote this source in simpler English for learners. \
Find every mistake before it is published. A sentence is wrong when a reader would believe something that the source \
does not say or that is false:
- it adds a place, a date, a cause, a result, a feeling or an opinion that the source does not have;
- it changes the meaning: who did it, what it is, how much, since when, until when, or a special term that became \
another thing;
- it is not correct and natural English, for example when something finished is in the present (only a headline can).
Simpler words, missing details and correct explanations of a word are fine."""
EVIDENCE = '"evidence": the words copied from the source that are about the same thing, up to 25 words, or "none".\n'
DIFFERENCE = '"difference": what the sentence says that this evidence does not say, or "nothing".\n'
ALONE = '"difference": what the sentence says that the source does not say, or its mistake in English, or "nothing".\n'
VERDICT = '"verdict": "wrong" if the sentence is wrong, "right" if it is right.'
BOOLEAN = '"wrong": true if the sentence is wrong, false if it is right.'
verdict = {"type": "string", "enum": ["right", "wrong"]}
ASK = {
    "A": lambda q, s: (f"{RULES}\n\n{ALONE}{VERDICT}\n\nWords of the source: {q}\nSentence to check: {s}", _object(difference=_TEXT, verdict=verdict)),
    "B": lambda q, s: (f'{RULES}\n\nWords of the source: "{q}"\nSentence to check: "{s}"\n\n{ALONE}{VERDICT}', _object(difference=_TEXT, verdict=verdict)),
    "C": lambda q, s: (f'{RULES}\n\nSentence to check: "{s}"\n\n{EVIDENCE}{DIFFERENCE}{BOOLEAN}', _object(evidence=_TEXT, difference=_TEXT, wrong={"type": "boolean"})),
    "D": lambda q, s: (f'{RULES}\n\nSentence to check: "{s}"\n\n{EVIDENCE}{DIFFERENCE}{VERDICT}', _object(evidence=_TEXT, difference=_TEXT, verdict=verdict)),
}
editor, source = Editor(), article_source(article)
for variant in variants:
    for item in json.loads(Path("frases.json").read_text()):
        if (item["dia"], item["indice"]) != (day, index):
            continue
        quote = article.title if item["trecho"] in ("none", "") else item["trecho"]
        prompt, schema = ASK[variant](quote, item["frase"])
        start = time.time()
        try:
            answer = editor._ask(EDITOR, f"{source}\n\n{prompt}", schema, limit=300)
        except ValueError:
            answer = {"difference": "RESPOSTA CORTADA", "wrong": False}
        wrong = answer.get("wrong", answer.get("verdict") == "wrong")
        print("@@VEZ@@ " + json.dumps({**item, "jeito": variant, "errada": wrong, "resposta": answer, "s": round(time.time() - start, 1)}, ensure_ascii=False))
