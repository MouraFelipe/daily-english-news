"""Mede quanto da notícia o servidor reaproveita entre conferências, com uma notícia curta e uma longa."""
import json, sys, time
from pipeline.adaptation import CHECK_SCHEMA, _post
from pipeline.prompts import EDITOR, check_prompt
texts = json.load(open("originais.json"))
for key in ("2026-12-24 2", "2026-12-24 1"):
    t = texts[key]; body = " ".join(t["texto"].split(" ")[:800])
    source = f"<source>\n{t['titulo']}\nPublished on 2026-12-24.\n\n{body}\n</source>"
    for sentence in ("The country changed a lot.", "People worked fewer hours.", "It is a big country.", "The dogs were small."):
        start = time.time()
        a = _post("http://127.0.0.1:8080/v1/chat/completions", "", {
            "messages": [{"role": "system", "content": EDITOR}, {"role": "user", "content": check_prompt(source, "some words of the source", sentence)}],
            "temperature": 0.3, "max_tokens": 200, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": CHECK_SCHEMA}}})
        m = a["timings"]; print(key, f"{time.time()-start:5.1f}s lidos {m['prompt_n']} reapr {m['cache_n']} {m['prompt_per_second']:.1f}/{m['predicted_per_second']:.1f} tok/s", a["choices"][0]["message"]["content"][:80], flush=True)
