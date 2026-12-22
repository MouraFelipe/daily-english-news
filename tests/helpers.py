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


def _level(sentences: int) -> dict:
    sentence = {"en": "The new park is near the big river in the city.", "pt": "O novo parque fica perto do rio grande."}
    return {
        "title": "A new park in the city",
        "title_pt": "Um novo parque na cidade",
        "paragraphs": [[dict(sentence) for _ in range(sentences)]],
        "vocabulary": [
            {"word": "park", "pt": "parque", "example": "I walk in the park."},
            {"word": "river", "pt": "rio", "example": "The river is long."},
            {"word": "near", "pt": "perto de", "example": "My house is near the school."},
        ],
        "questions": [
            {
                "question": f"Where is the park? ({number})",
                "options": ["Near the river", "Near the sea", "Near the airport"],
                "answer": 0,
                "explanation_pt": "O texto diz que o parque fica perto do rio.",
            }
            for number in range(3)
        ],
    }


_ADAPTATION = {"category": "Society", "levels": {"A1": _level(7), "A2": _level(11), "B1": _level(16)}}


def adaptation() -> dict:
    return copy.deepcopy(_ADAPTATION)
