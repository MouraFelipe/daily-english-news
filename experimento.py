"""Teste 10: só a tradução, com o pedido novo, dos textos já conferidos."""
import json
import sys
from pathlib import Path

from pipeline.adaptation import Editor
from pipeline.checks import level_text, sentences_of
from pipeline.prompts import text_source

sys.stdout.reconfigure(line_buffering=True)
editor = Editor()
for story in json.loads(Path("prontas.json").read_text()):
    b1 = story["levels"]["B1"]
    context = text_source(b1["title"], level_text(b1))
    for name in ("A1", "A2", "B1"):
        old = story["levels"][name]
        new = editor._translated(name, old, "" if name == "B1" else context)
        for before, after in zip(sentences_of(old), sentences_of(new)):
            print("@@TRADUCAO@@ " + json.dumps([story["id"], name, before["en"], before["pt"], after["pt"]], ensure_ascii=False))
        print("@@TITULO@@ " + json.dumps([story["id"], name, old["title"], old["title_pt"], new["title_pt"]], ensure_ascii=False))
