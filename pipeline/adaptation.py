"""Adaptação: conversa com a IA e só aceita o que passar na conferência.

A IA é um modelo aberto que roda na mesma máquina do programa (llama.cpp no GitHub Actions) e atende no
formato da API da OpenAI. Por isso não há chave nem custo, e qualquer servidor compatível serve, como o Ollama.

Cada nível vira pedidos pequenos, porque um modelo compacto erra menos assim:
texto com a tradução -> comparação com a notícia -> vocabulário e perguntas -> conferência do gabarito.
Primeiro saem os textos dos três níveis e só depois o estudo: assim o servidor lê a notícia uma vez só.
"""
from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from .checks import (
    LEVELS,
    MIN_VOCABULARY,
    QUESTIONS_PER_LEVEL,
    check_level,
    check_questions,
    check_text,
    choose_vocabulary,
    level_text,
    sentences_of,
    shuffled_questions,
)
from .ingestion import USER_AGENT, Article
from .prompts import (
    TEACHER,
    WRITER,
    answers_prompt,
    build_story,
    category_prompt,
    fidelity_prompt,
    study_prompt,
    text_prompt,
)

CATEGORIES = (
    "World", "Science", "Space", "Health", "Technology", "Environment",
    "Culture", "Society", "Economy", "Education", "Sports",
)
ATTEMPTS = 3  # vezes que cada pedido pode ser feito antes de a notícia ser descartada

DEFAULT_URL = "http://127.0.0.1:8080/v1/chat/completions"
DEFAULT_MODEL = "Gemma 4 12B"
TIMEOUT_SECONDS = 900  # sem placa de vídeo, uma resposta longa leva alguns minutos


class AdaptationError(Exception):
    """Esta notícia não pôde ser adaptada; vale tentar a próxima."""


class AiUnavailable(Exception):
    """A IA não responde; não adianta tentar outra notícia."""


# --- formato das respostas ------------------------------------------------------------------------
# O servidor obriga a IA a seguir estes esquemas, então a resposta não vem com o formato errado.


def _object(**properties) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _array(items: dict, least: int, most: int) -> dict:
    return {"type": "array", "items": items, "minItems": least, "maxItems": most}


_TEXT = {"type": "string"}


def _text_schema(paragraphs: tuple[int, int], sentences: tuple[int, int]) -> dict:
    sentence = _object(en=_TEXT, pt=_TEXT)
    return _object(title=_TEXT, title_pt=_TEXT, paragraphs=_array(_array(sentence, *sentences), *paragraphs))


CATEGORY_SCHEMA = _object(category={"type": "string", "enum": list(CATEGORIES)})
TEXT_SCHEMAS = {
    "A1": _text_schema(paragraphs=(2, 3), sentences=(3, 5)),
    "A2": _text_schema(paragraphs=(3, 3), sentences=(3, 4)),
    "B1": _text_schema(paragraphs=(3, 4), sentences=(3, 4)),
}
# pede um pouco mais do que o site usa: se uma palavra ou pergunta sair ruim, não é preciso refazer tudo
STUDY_SCHEMA = _object(
    vocabulary=_array(_object(word=_TEXT, pt=_TEXT, example=_TEXT), 7, 7),
    questions=_array(
        _object(question=_TEXT, right=_TEXT, wrong=_array(_TEXT, 2, 2), explanation_pt=_TEXT),
        QUESTIONS_PER_LEVEL + 1,
        QUESTIONS_PER_LEVEL + 1,
    ),
)


def _wrong_sentences_schema(amount: int) -> dict:
    return _object(wrong_sentences=_array({"type": "integer", "enum": list(range(1, amount + 1))}, 0, 5))


def _answers_schema(amount: int) -> dict:
    return _object(answers=_array({"type": "string", "enum": ["A", "B", "C"]}, amount, amount))


# --- conversa -------------------------------------------------------------------------------------


def _post(url: str, key: str, payload: dict) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.load(response)


def extract_json(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("resposta sem JSON")
    return json.loads(text[start : end + 1])


class Editor:
    """Pede cada parte da notícia à IA, confere e pede de novo o que não passou."""

    def __init__(self, url=DEFAULT_URL, model=DEFAULT_MODEL, key="", post=_post, sleep=time.sleep, log=print):
        self.url = url
        self.model = model
        self._key = key
        self._post = post
        self._sleep = sleep
        self._log = log

    @classmethod
    def from_environment(cls, environment=os.environ) -> Editor:
        """AI_URL, AI_MODEL e AI_KEY servem para usar outro servidor; sem elas, usa a IA da própria máquina."""
        values = {name: environment.get(f"AI_{name.upper()}", "").strip() for name in ("url", "model", "key")}
        return cls(**{name: value for name, value in values.items() if value})

    def _ask(self, system: str, prompt: str, schema: dict, attempt: int = 0, limit: int = 2000) -> dict:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            "temperature": 0.3 + 0.3 * attempt,  # se a primeira resposta não serviu, varia mais na próxima
            "seed": attempt + 1,
            "max_tokens": limit,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
            "chat_template_kwargs": {"enable_thinking": False},
        }
        for wait in (10, 30, None):
            try:
                choice = self._post(self.url, self._key, payload)["choices"][0]
                return extract_json(choice["message"]["content"] or "")
            except urllib.error.HTTPError as error:
                reason = f"erro {error.code}: {' '.join(error.read().decode('utf-8', 'replace').split())[:300]}"
                if error.code == 400:  # o servidor está bem, o problema é este pedido
                    raise AdaptationError(reason) from None
            except (OSError, http.client.HTTPException, KeyError, IndexError) as error:
                reason = f"{type(error).__name__}: {error}"
            if wait:
                self._log(f"  sem resposta ({reason}); nova tentativa em {wait}s")
                self._sleep(wait)
        raise AiUnavailable(reason)

    def _ask_until_good(self, label: str, system: str, prompt: str, schema: dict, check: Callable) -> dict:
        """`check` recebe a resposta e devolve (conteúdo limpo, problemas). Os problemas voltam no pedido seguinte."""
        problems: list[str] = []
        for attempt in range(ATTEMPTS):
            note = "\n\nA previous answer was refused. Avoid these problems:\n- " + "\n- ".join(problems) if problems else ""
            start = time.monotonic()
            try:
                content, problems = check(self._ask(system, prompt + note, schema, attempt))
            except (ValueError, LookupError, TypeError) as error:
                content, problems = {}, [f"the JSON was not complete ({type(error).__name__})"]
            self._log(f"  {label}: {'; '.join(problems) or 'ok'} ({time.monotonic() - start:.0f}s)")
            if not problems:
                return content
        raise AdaptationError(f"{label}: {'; '.join(problems)}")

    # --- partes da notícia ---

    def _category(self, story: str) -> str:
        def check(raw: dict) -> tuple[dict, list[str]]:
            return raw, [] if raw["category"] in CATEGORIES else ["choose one of the categories"]

        return self._ask_until_good("categoria", WRITER, category_prompt(story), CATEGORY_SCHEMA, check)["category"]

    def _text(self, name: str, story: str, source: str) -> dict:
        def check(raw: dict) -> tuple[dict, list[str]]:
            level, problems = check_text(name, raw, source)
            return (level, problems) if problems else self._only_faithful(name, story, level)

        return self._ask_until_good(f"{name} texto", WRITER, text_prompt(story, name), TEXT_SCHEMAS[name], check)

    def _only_faithful(self, name: str, story: str, level: dict) -> tuple[dict, list[str]]:
        """Compara com a notícia original e corta as frases que ela não sustenta. Se sobrar pouco, tem que refazer."""
        sentences = [sentence["en"] for sentence in sentences_of(level)]
        schema = _wrong_sentences_schema(len(sentences))
        numbers = self._ask(WRITER, fidelity_prompt(story, sentences), schema, limit=100)["wrong_sentences"]
        wrong = [sentences[number - 1] for number in sorted(set(numbers))]
        if not wrong:
            return level, []
        kept = [[sentence for sentence in paragraph if sentence["en"] not in wrong] for paragraph in level["paragraphs"]]
        shorter, problems = check_text(name, {**level, "paragraphs": kept})
        if problems:
            return level, [f'the article does not say this: "{sentence}"' for sentence in wrong]
        self._log(f"  {name} texto: cortei o que a notícia não diz: {' '.join(wrong)}")
        return shorter, []

    def _study_material(self, name: str, level: dict, seed: str) -> dict:
        text = level_text(level)

        def check(raw: dict) -> tuple[dict, list[str]]:
            vocabulary = choose_vocabulary(raw["vocabulary"], text)
            questions = self._confirmed(check_questions(shuffled_questions(raw["questions"], seed)), text)
            problems = []
            if len(vocabulary) < MIN_VOCABULARY:
                problems.append('every vocabulary "word" must be in the text exactly as written')
            if len(questions) < QUESTIONS_PER_LEVEL:
                problems.append("some questions are not clear or have more than one correct answer in the text")
            return {"vocabulary": vocabulary, "questions": questions[:QUESTIONS_PER_LEVEL]}, problems

        prompt = study_prompt(name, level["title"], text)
        return self._ask_until_good(f"{name} estudo", TEACHER, prompt, STUDY_SCHEMA, check)

    def _confirmed(self, questions: list[dict], text: str) -> list[dict]:
        """A IA responde às próprias perguntas lendo só o texto; se errar o gabarito, a pergunta não é clara e sai."""
        if not questions:
            return []
        letters = self._ask(TEACHER, answers_prompt(text, questions), _answers_schema(len(questions)), limit=100)["answers"]
        return [question for question, letter in zip(questions, letters) if "ABC"[question["answer"]] == letter]

    def adapt(self, article: Article) -> dict:
        story = build_story(article)
        source = f"{article.title} {article.text} {article.published}"
        category = self._category(story)
        levels = {name: self._text(name, story, source) for name in LEVELS}
        for name, level in levels.items():
            level.update(self._study_material(name, level, f"{article.link} {name}"))
            problems = check_level(name, level)
            if problems:
                raise AdaptationError("; ".join(problems))
        return {"category": category, "levels": levels, "adapted_by": self.model}
