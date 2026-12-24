"""Teste 2: compara jeitos de conferir (nas frases já publicadas) e de escrever o B1, com e sem raciocínio."""
import json
import sys
import time
from datetime import date
from pathlib import Path

from pipeline.adaptation import TEXT_SCHEMAS, _array, _object, _post, _TEXT, extract_json
from pipeline.checks import clean_text, lines_of
from pipeline.ingestion import collect, fetch
from pipeline.prompts import EDITOR, article_source, text_prompt

sys.stdout.reconfigure(line_buffering=True)
day, index = sys.argv[1], int(sys.argv[2])
SYSTEM = EDITOR.replace("English.\n", "English. Today is 2026-12-24.\n", 1)
RULES = """A line is wrong when a reader would believe something that the source does not say or that is false:
- it adds a place, a date, a cause, a result, a feeling or an opinion that the source does not have;
- it changes the meaning: who did it, what it is, how much, since when, until when, or a special term that became \
another thing;
- it is not correct and natural English, for example when something finished is in the present (only a headline can).
Simpler words, missing details and correct explanations of a word are fine."""


def ask(kind, prompt, schema, think, limit=6000):
    start = time.time()
    answer = _post("http://127.0.0.1:8080/v1/chat/completions", "", {
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        "temperature": 0.3, "seed": 1, "max_tokens": limit,
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        "chat_template_kwargs": {"enable_thinking": think},
    })
    message, timings = answer["choices"][0]["message"], answer.get("timings", {})
    print("@@RESPOSTA@@ " + json.dumps({
        "tipo": kind, "s": round(time.time() - start), "lidos": timings.get("prompt_n"), "reapr": timings.get("cache_n"),
        "escritos": timings.get("predicted_n"), "leitura": timings.get("prompt_per_second"),
        "escrita": timings.get("predicted_per_second"), "fim": answer["choices"][0].get("finish_reason"),
        "raciocinio": message.get("reasoning_content") or "", "resposta": message.get("content")}, ensure_ascii=False))
    try:
        return extract_json(message.get("content") or "")
    except ValueError as error:
        print("resposta ruim:", error)
        return {}


old = json.loads(Path(f"site/editions/{day}.json").read_text())["articles"][index]
articles, _ = collect(json.loads(Path("sources.json").read_text()), set(), date.today(), fetch)
article = next(item for item in articles if item.link == old["source"]["url"])
source = article_source(article)

for think in (True, False):
    ask(f"escrever B1 {'com' if think else 'sem'} raciocínio", text_prompt(source, "B1"), TEXT_SCHEMAS["B1"], think)

for name in ("B1", "A2", "A1"):
    lines = lines_of(clean_text(old["levels"][name]))
    print("@@FRASES@@ " + json.dumps([name, lines], ensure_ascii=False))
    listed = "\n".join(f"{number}. {line}" for number, line in enumerate(lines, 1))
    head = f"{source}\n\nSomeone used this source to write these lines for learners of English at CEFR level {name}:\n{listed}\n\n"
    strict = "You are now a strict fact-checker and English teacher. Find every mistake before the text is published.\n"
    # A: raciocínio, só as frases com problema e já com a correção
    found = _object(line={"type": "integer", "enum": list(range(1, len(lines) + 1))}, problem=_TEXT, corrected=_TEXT)
    ask(f"A {name}", f"""{head}{strict}{RULES}
"problems": only the wrong lines. "problem" says what is wrong, in up to 20 words. "corrected" is the line rewritten with \
only what the source says, as one sentence with words of the same level, or an empty string if nothing useful is left. \
Give an empty list if every line is right.""", _object(problems=_array(found, 0, len(lines))), True)
    # B: sem raciocínio, uma resposta por frase, com o número na frente
    item = _object(evidence=_TEXT, problem=_TEXT)
    ask(f"B {name}", f"""{head}{strict}{RULES}
Answer for every line number:
"evidence": the words copied from the source that prove the line, up to 12 words, or "none".
"problem": what is wrong with the line, in up to 15 words, or an empty string if it is right.""",
        _object(**{str(number): item for number in range(1, len(lines) + 1)}), False, 2500)
    # C: sem raciocínio, um pedido por frase
    for number, line in enumerate(lines, 1):
        ask(f"C {name} {number}", f"""{head}{strict}{RULES}
Look only at line {number}: "{line}"
"evidence": the words copied from the source that are about the same thing, up to 25 words, or "none".
"difference": what the line says that this evidence does not say, or "nothing".
"wrong": true if the line is wrong, false if it is right.""",
            _object(evidence=_TEXT, difference=_TEXT, wrong={"type": "boolean"}), False, 300)
