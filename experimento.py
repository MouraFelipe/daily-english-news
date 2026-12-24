"""Teste 3: escrever cada frase a partir de um trecho copiado da notícia, em vez de escrever e conferir depois."""
import json
import sys
import time
from datetime import date
from pathlib import Path

from pipeline.adaptation import _array, _object, _post, _TEXT, extract_json
from pipeline.checks import is_quoted
from pipeline.ingestion import collect, fetch
from pipeline.prompts import EDITOR, EXAMPLES, LEVEL_GUIDE, article_source

sys.stdout.reconfigure(line_buffering=True)
day, index = sys.argv[1], int(sys.argv[2])
SYSTEM = EDITOR.replace("English.\n", "English. Today is 2026-12-24.\n", 1)
HONEST = """- Write only what the source says. Never add a place, date, cause, result, feeling or opinion, not even to end the \
text. If a detail is unclear, leave it out.
- When a special term is hard to simplify, explain what it means in the source. Do not turn it into another idea.
- Do not write "yesterday", "last week" or "this year". Give the date or the month, or leave it out.
- Say who makes a claim ("The researchers say...", "The group says...")."""


def ask(kind, prompt, schema, limit=3000):
    start = time.time()
    answer = _post("http://127.0.0.1:8080/v1/chat/completions", "", {
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
        "temperature": 0.3, "seed": 1, "max_tokens": limit,
        "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        "chat_template_kwargs": {"enable_thinking": False},
    })
    timings, content = answer.get("timings", {}), answer["choices"][0]["message"]["content"] or ""
    print("@@RESPOSTA@@ " + json.dumps({
        "tipo": kind, "s": round(time.time() - start), "lidos": timings.get("prompt_n"), "reapr": timings.get("cache_n"),
        "escritos": timings.get("predicted_n"), "leitura": timings.get("prompt_per_second"),
        "escrita": timings.get("predicted_per_second"), "resposta": content}, ensure_ascii=False))
    try:
        return extract_json(content)
    except ValueError as error:
        print("resposta ruim:", error)
        return None


old = json.loads(Path(f"site/editions/{day}.json").read_text())["articles"][index]
articles, _ = collect(json.loads(Path("sources.json").read_text()), set(), date.today(), fetch)
article = next(item for item in articles if item.link == old["source"]["url"])
source = article_source(article)

# 1: os três níveis de uma vez, fato por fato
fact = _object(quote=_TEXT, B1=_TEXT, A2=_TEXT, A1=_TEXT)
table = ask("tabela", f"""{source}

Retell this news story for learners of English at three CEFR levels at the same time. Choose the 10 to 12 facts that a \
curious person would tell a friend, in the best order to tell the story. The first fact is the main news: what \
happened, to whom and when.

"title": the same short headline at each level, up to 9 words. Only the first word and names have a capital letter.
"paragraphs": 3 lists with 3 or 4 facts. For each fact:
"quote": copy the words of the source that tell it, up to 35 words.
"B1": one sentence that says the same as the quote in simpler words, for intermediate learners. 12 to 20 words. Explain \
a technical word inside the sentence.
"A2": the same in easier words, for elementary learners. One sentence with 8 to 14 words, mostly in the past simple.
"A1": the same in the easiest words, for beginners. One sentence with 5 to 10 words, without passive voice, "which" or \
"who". Use the past simple for what is finished and the present simple for what is true now.

{HONEST}
- The sentences of each level, read together, are a text that flows. Use "he", "it", "this", "but", "so" and "because".
- Write new sentences in correct and natural English. Do not copy the quote.

Example of one fact, from another story: {{"quote":"The team examined 48 white-tailed deer under ultraviolet light and \
found luminescent areas on the tail, the hind legs and between the toes","B1":"The team examined 48 white-tailed deer \
under ultraviolet light and found that some parts of their bodies glow.","A2":"The team looked at 48 deer under \
ultraviolet light, and parts of their bodies glowed.","A1":"They looked at 48 deer with a special light."}}""",
    _object(title=_object(B1=_TEXT, A2=_TEXT, A1=_TEXT), paragraphs=_array(_array(fact, 3, 4), 3, 3)))
if table:
    rows = [row for paragraph in table["paragraphs"] for row in paragraph]
    for number, row in enumerate(rows, 1):
        print("@@FATO@@ " + json.dumps({"n": number, "copiado": is_quoted(row["quote"], source), **row}, ensure_ascii=False))
        ask(f"confere fato {number}", f"""{source}

An editor used this quote from the source: "{row['quote']}"
And wrote the same fact at three levels of English:
B1: {row['B1']}
A2: {row['A2']}
A1: {row['A1']}

Now be a strict fact-checker. For each level, "difference" is what the sentence says that the source does not say, or what \
it changes (who, what, how much, when, cause), in up to 15 words. Write "nothing" if there is no difference. Simpler \
words and missing details are fine. "wrong" is true only if a reader would believe something false or not in the source.""",
            _object(**{name: _object(difference=_TEXT, wrong={"type": "boolean"}) for name in ("B1", "A2", "A1")}), 400)

# 2: o B1 com o trecho antes de cada frase, e os outros níveis frase a frase a partir dele
item = _object(quote=_TEXT, sentence=_TEXT)
text = ask("B1 com trecho", f"""{source}

Retell this news story in simple English. Choose the facts that a curious person would tell a friend, in the best order to \
tell the story. The first sentence is the main news: what happened, to whom and when.
{HONEST}
- Write new sentences in correct and natural English. Do not copy the quotes.

Write at {LEVEL_GUIDE['B1']}

Example of a good B1 text, about another story:
{EXAMPLES['B1']}

"title": a short headline, up to 9 words. Only the first word and names have a capital letter.
"paragraphs": lists of sentences. For each sentence, first copy the words of the source with its facts in "quote", up to \
35 words. Then write the "sentence", which says only what the quote says. The sentences together are a text that flows.""",
    _object(title=_TEXT, paragraphs=_array(_array(item, 3, 4), 3, 4)))
if text:
    b1 = [row["sentence"] for paragraph in text["paragraphs"] for row in paragraph]
    listed = "\n".join(f"{number}. {sentence}" for number, sentence in enumerate(b1, 1))
    easier = _object(a=_TEXT)
    for name in ("A2", "A1"):
        ask(f"{name} frase a frase", f"""<source>
{text['title']}

{listed}
</source>

Rewrite this text in simpler English, sentence by sentence, for learners at {LEVEL_GUIDE[name]}
{HONEST}

Example of a good {name} text, about another story:
{EXAMPLES[name]}

"title": the same headline in easier words, up to 9 words.
For each sentence number, write the same idea as one easier sentence, or an empty string if it is too difficult for this \
level. The sentences together are a text that flows, in correct and natural English.""",
            _object(title=_TEXT, **{str(number): _TEXT for number in range(1, len(b1) + 1)}))
