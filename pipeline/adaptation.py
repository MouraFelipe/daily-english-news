"""Adaptação: conversa com a IA e só aceita o que passar na conferência.

A IA é um modelo aberto que roda na mesma máquina do programa (llama.cpp no GitHub Actions) e atende no
formato da API da OpenAI. Por isso não há chave nem custo, e qualquer servidor compatível serve, como o Ollama.

A IA faz uma coisa por vez, porque um modelo compacto erra menos assim:
texto em inglês -> prova de cada frase na fonte -> tradução -> vocabulário e perguntas -> conferência do gabarito.
Só o B1 sai da notícia. O A2 e o A1 simplificam o B1 já conferido, que é curto e explica o que é difícil.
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
    check_english,
    check_level,
    check_questions,
    check_translation,
    choose_vocabulary,
    clean_text,
    is_quoted,
    level_text,
    lines_of,
    sentence_problem,
    sentences_of,
    shuffled_questions,
)
from .ingestion import USER_AGENT, Article
from .prompts import (
    EDITOR,
    EXPLANATION,
    TRANSLATOR,
    answers_prompt,
    article_source,
    category_prompt,
    check_prompt,
    fix_prompt,
    study_prompt,
    text_prompt,
    text_source,
    translation_prompt,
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
    return _object(title=_TEXT, paragraphs=_array(_array(_TEXT, *sentences), *paragraphs))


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


def _check_schema(amount: int) -> dict:
    return _object(checks=_array(_object(evidence=_TEXT, problem=_TEXT), amount, amount))


def _fix_schema(amount: int) -> dict:
    return _object(rewritten=_array(_TEXT, amount, amount))


def _translation_schema(amount: int) -> dict:
    return _object(title_pt=_TEXT, sentences_pt=_array(_TEXT, amount, amount))


def _answers_schema(amount: int) -> dict:
    return _object(answers=_array({"type": "string", "enum": ["A", "B", "C", "D"]}, amount, amount))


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

    def _category(self, source: str) -> str:
        def check(raw: dict) -> tuple[dict, list[str]]:
            return raw, [] if raw["category"] in CATEGORIES else ["choose one of the categories"]

        return self._ask_until_good("categoria", EDITOR, category_prompt(source), CATEGORY_SCHEMA, check)["category"]

    def _text(self, name: str, source: str, simplify: bool = False) -> dict:
        def check(raw: dict) -> tuple[dict, list[str]]:
            level = clean_text(raw)
            problems = check_english(name, level)
            return (level, problems) if problems else self._proofread(name, source, level)

        prompt = text_prompt(source, name, simplify)
        return self._ask_until_good(f"{name} texto", EDITOR, prompt, TEXT_SCHEMAS[name], check)

    def _proofread(self, name: str, source: str, level: dict) -> tuple[dict, list[str]]:
        """Reescreve uma vez as frases com problema e corta as que continuarem assim. Se sobrar pouco, refaz o texto."""
        wrong = self._wrong_lines(name, source, lines_of(level))
        if not wrong:
            return level, []
        answer = self._ask(EDITOR, fix_prompt(source, name, wrong), _fix_schema(len(wrong)))["rewritten"]
        fixed = {old: new.strip() for old, new in zip(wrong, answer, strict=True)}
        still_wrong = self._wrong_lines(name, source, [new for new in fixed.values() if new])
        fixed = {old: "" if new in still_wrong else new for old, new in fixed.items()}
        for old, new in fixed.items():
            self._log(f"  {name} texto: {old} [{wrong[old]}] -> {new or 'cortada'}")
        level = clean_text(
            {
                "title": fixed.get(level["title"], level["title"]),
                "paragraphs": [[fixed.get(item["en"], item["en"]) for item in items] for items in level["paragraphs"]],
            }
        )
        problems = check_english(name, level)
        return level, problems + [f'"{old}": {problem}' for old, problem in wrong.items()] if problems else []

    def _wrong_lines(self, name: str, source: str, lines: list[str]) -> dict[str, str]:
        """Frase -> problema. Para cada frase, a IA tem que copiar o trecho da fonte que serve de prova."""
        if not lines:
            return {}
        checks = self._ask(EDITOR, check_prompt(source, name, lines), _check_schema(len(lines)))["checks"]
        wrong = {}
        for line, found in zip(lines, checks, strict=True):
            evidence, problem = found["evidence"].strip(), sentence_problem(line, source) or found["problem"].strip()
            if not problem and evidence != EXPLANATION and not is_quoted(evidence, source):
                problem = "the source does not say this"
            if problem:
                wrong[line] = problem
        return wrong

    def _translated(self, name: str, level: dict, context: str) -> dict:
        lines = lines_of(level)

        def check(raw: dict) -> tuple[dict, list[str]]:
            portuguese = dict(zip(lines, [raw["title_pt"], *raw["sentences_pt"]], strict=True))
            paragraphs = [[{"en": x["en"], "pt": portuguese[x["en"]]} for x in items] for items in level["paragraphs"]]
            translated = clean_text({**level, "title_pt": raw["title_pt"], "paragraphs": paragraphs})
            return translated, check_translation(translated)

        prompt = translation_prompt(context, lines[0], lines[1:])
        return self._ask_until_good(f"{name} tradução", TRANSLATOR, prompt, _translation_schema(len(lines) - 1), check)

    def _study_material(self, name: str, level: dict, seed: str) -> dict:
        text = level_text(level)
        source = text_source(level["title"], text)

        def check(raw: dict) -> tuple[dict, list[str]]:
            vocabulary = choose_vocabulary(raw["vocabulary"], text)
            questions = self._confirmed(check_questions(shuffled_questions(raw["questions"], seed)), source)
            problems = []
            if len(vocabulary) < MIN_VOCABULARY:
                problems.append('every vocabulary "word" must be in the text exactly as written')
            if len(questions) < QUESTIONS_PER_LEVEL:
                problems.append("some questions are not clear or have more than one correct answer in the text")
            return {"vocabulary": vocabulary, "questions": questions[:QUESTIONS_PER_LEVEL]}, problems

        prompt = study_prompt(source, level_text(level, "pt"), name)
        return self._ask_until_good(f"{name} estudo", EDITOR, prompt, STUDY_SCHEMA, check)

    def _confirmed(self, questions: list[dict], source: str) -> list[dict]:
        """A IA responde às próprias perguntas lendo só o texto; se errar o gabarito, a pergunta não é clara e sai."""
        if not questions:
            return []
        letters = self._ask(EDITOR, answers_prompt(source, questions), _answers_schema(len(questions)))["answers"]
        return [question for question, letter in zip(questions, letters) if "ABC"[question["answer"]] == letter]

    def adapt(self, article: Article) -> dict:
        source = article_source(article)
        category = self._category(source)
        texts = {"B1": self._text("B1", source)}
        context = text_source(texts["B1"]["title"], level_text(texts["B1"]))
        for name in ("A2", "A1"):
            texts[name] = self._text(name, context, simplify=True)
        levels = {}
        for name in LEVELS:
            level = self._translated(name, texts[name], "" if name == "B1" else context)
            level.update(self._study_material(name, level, f"{article.link} {name}"))
            problems = check_level(name, level)
            if problems:
                raise AdaptationError("; ".join(problems))
            levels[name] = level
        return {"category": category, "levels": levels, "adapted_by": self.model}
