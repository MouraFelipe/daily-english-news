"""Dados prontos para os testes: feeds de mentira e uma adaptação válida."""
from __future__ import annotations

import copy
from datetime import date

from pipeline.ingestion import Article

TODAY = date(2026, 12, 21)
LONG_TEXT = "The city opened a new park near the river in 2026. " * 25

SOURCE = {
    "name": "Test News",
    "feed": "https://news.example/feed",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
}
CONFIG = {
    "articles_per_edition": 3,
    "max_age_days": 21,
    "min_words": 180,
    "skip_words": ["murder"],
    "sources": [SOURCE],
}


def item(title="A new park", link="https://news.example/park", when="Sun, 20 Dec 2026 10:00:00 +0000", body=LONG_TEXT):
    published = f"<pubDate>{when}</pubDate>" if when else ""
    return (
        f"<item><title>{title}</title><link>{link}</link>{published}<dc:creator>Ana Lima</dc:creator>"
        f"<category>City</category><description>Short summary.</description>"
        f"<content:encoded><![CDATA[<p>{body}</p>]]></content:encoded></item>"
    )


def feed(*items):
    return (
        '<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" '
        'xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f"<channel><title>Test News</title>{''.join(items)}</channel></rss>"
    ).encode()


def article(title="A new park", source="Test News", link=None, published=date(2026, 12, 20), text=LONG_TEXT):
    return Article(
        title=title,
        link=link or f"https://news.example/{title.lower().replace(' ', '-')}",
        source=source,
        license="CC BY 4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        published=published,
        text=text,
        author="Ana Lima",
    )


ENGLISH, PORTUGUESE = "The new park is near the big river.", "O novo parque é perto de um rio grande."
_SENTENCE = {
    "A1": (ENGLISH, PORTUGUESE),
    "A2": (ENGLISH, PORTUGUESE),
    "B1": ("The new park is near the big river and the old school.", "O novo parque é perto do rio e da escola antiga."),
}
_VOCABULARY = [
    {"word": "park", "pt": "parque", "example": "I walk in the park."},
    {"word": "near", "pt": "perto de", "example": "My house is near the school."},
    {"word": "river", "pt": "rio", "example": "The river is long."},
]
_WHERE = ("Where is the park?", "What is near the park?", "Where can you walk?", "Where is the new place?")


def facts_answer() -> dict:
    """Resposta da IA ao pedido dos textos: os mesmos doze fatos nos três níveis."""
    fact = {"quote": "The city opened a new park", **{level: english for level, (english, _) in _SENTENCE.items()}}
    return {
        "title": {level: "A new park in the city" for level in _SENTENCE},
        "paragraphs": [[dict(fact) for _ in range(4)] for _ in range(3)],
    }


def text(level: str) -> dict:
    """Texto pronto de um nível, já com a tradução."""
    english, portuguese = _SENTENCE[level]
    return {
        "title": "A new park in the city",
        "title_pt": "Um novo parque na cidade",
        "paragraphs": [[{"en": english, "pt": portuguese} for _ in range(4)] for _ in range(3)],
    }


def study_answer() -> dict:
    """Resposta da IA ao pedido de vocabulário e perguntas."""
    questions = [
        {
            "question": question,
            "right": "Near the river",
            "wrong": ["Near the sea", "Near the airport"],
            "explanation_pt": "O texto diz que o parque fica perto do rio.",
        }
        for question in _WHERE
    ]
    return {"vocabulary": copy.deepcopy(_VOCABULARY), "questions": questions}


def adaptation() -> dict:
    """Notícia adaptada, no formato em que vai para o site."""
    questions = [
        {
            "question": question,
            "options": ["Near the river", "Near the sea", "Near the airport"],
            "answer": 0,
            "explanation_pt": "O texto diz que o parque fica perto do rio.",
        }
        for question in _WHERE[:3]
    ]
    levels = {
        level: {**text(level), "vocabulary": copy.deepcopy(_VOCABULARY), "questions": copy.deepcopy(questions)}
        for level in _SENTENCE
    }
    return {"category": "Society", "levels": levels}
