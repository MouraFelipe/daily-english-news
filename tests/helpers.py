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
_SENTENCES = {"A1": 7, "A2": 11, "B1": 16}
_VOCABULARY = [
    {"word": "park", "pt": "parque", "example": "I walk in the park."},
    {"word": "near", "pt": "perto de", "example": "My house is near the school."},
    {"word": "river", "pt": "rio", "example": "The river is long."},
]
_WHERE = ("Where is the park?", "What is near the park?", "Where can you walk?", "Where is the new place?")


def text_answer(level: str) -> dict:
    """Resposta da IA ao pedido do texto de um nível: só em inglês."""
    return {"title": "A new park in the city", "paragraphs": [[ENGLISH] * _SENTENCES[level]]}


def translated_text(level: str) -> dict:
    """O mesmo texto depois da tradução."""
    sentences = [{"en": ENGLISH, "pt": PORTUGUESE} for _ in range(_SENTENCES[level])]
    return {"title": "A new park in the city", "title_pt": "Um novo parque na cidade", "paragraphs": [sentences]}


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
        level: {**translated_text(level), "vocabulary": copy.deepcopy(_VOCABULARY), "questions": copy.deepcopy(questions)}
        for level in _SENTENCES
    }
    return {"category": "Society", "levels": levels}
