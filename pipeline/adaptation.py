"""Adaptação: conversa com a IA e só aceita o que passar na conferência.

A IA é um modelo aberto que roda na mesma máquina do programa (llama.cpp no GitHub Actions) e atende no
formato da API da OpenAI. Por isso não há chave nem custo, e qualquer servidor compatível serve, como o Ollama.

A IA faz uma coisa por vez, porque um modelo compacto erra menos assim:
fatos da notícia nos três níveis -> conferência de cada frase -> tradução -> vocabulário e perguntas -> gabarito.
Cada frase nasce ao lado do trecho da notícia que ela conta, o que deixa pouco espaço para inventar.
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
    level_text,
    lines_of,
    sentence_problem,
    sentences_of,
    shuffled_questions,
    without_number,
)
from .ingestion import USER_AGENT, Article
from .prompts import (
    EDITOR,
    HEADLINE_GUIDE,
    LEVEL_GUIDE,
    TRANSLATOR,
    answers_prompt,
    article_source,
    category_prompt,
    check_prompt,
    facts_prompt,
    fix_prompt,
    study_prompt,
    text_source,
    translation_prompt,
)

CATEGORIES = (
    "World", "Science", "Space", "Health", "Technology", "Environment",
    "Culture", "Society", "Economy", "Education", "Sports",
)
ATTEMPTS = 3  # vezes que cada pedido pode ser feito antes de a notícia ser descartada

DEFAULT_URL = "http://127.0.0.1:8080/v1/chat/completions"
DEFAULT_MODEL = "Gemma 4 26B"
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
_SHORT_TEXT = {"type": "string", "maxLength": 300}
_ONE_PER_LEVEL = {name: _TEXT for name in reversed(LEVELS)}  # do mais completo ao mais simples, como a IA escreve
LONG_STORY = 400  # em palavras; abaixo disso, a notícia pode não ter doze fatos para contar

CATEGORY_SCHEMA = _object(category={"type": "string", "enum": list(CATEGORIES)})
CHECK_SCHEMA = _object(evidence=_SHORT_TEXT, difference=_SHORT_TEXT, wrong={"type": "boolean"})
FIX_SCHEMA = _object(sentence=_SHORT_TEXT)
# pede um pouco mais do que o site usa: se uma palavra ou pergunta sair ruim, não é preciso refazer tudo
STUDY_SCHEMA = _object(
    vocabulary=_array(_object(word=_TEXT, pt=_TEXT, example=_TEXT), 7, 7),
    questions=_array(
        _object(question=_TEXT, right=_TEXT, wrong=_array(_TEXT, 2, 2), explanation_pt=_TEXT),
        QUESTIONS_PER_LEVEL + 1,
        QUESTIONS_PER_LEVEL + 1,
    ),
)


def _facts_schema(least: int) -> dict:
    fact = _object(quote=_TEXT, **_ONE_PER_LEVEL)
    return _object(title=_object(**_ONE_PER_LEVEL), paragraphs=_array(_array(fact, least, 4), 3, 3))


def _translation_schema(amount: int) -> dict:
    return _object(title_pt=_TEXT, sentences_pt=_array(_TEXT, amount, amount))


def _answers_schema(amount: int) -> dict:
    return _object(answers=_array({"type": "string", "enum": ["A", "B", "C", "D"]}, amount, amount))


def _level_of(raw: dict, name: str) -> dict:
    """O texto de um nível, tirado da tabela de fatos que a IA devolve."""
    return {"title": raw["title"][name], "paragraphs": [[fact[name] for fact in facts] for facts in raw["paragraphs"]]}


def _problems_of(levels: dict[str, dict]) -> list[str]:
    return [f"{name}: {problem}" for name, level in levels.items() for problem in check_english(name, level)]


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
            refused = "\n\nA previous answer was refused. Avoid these problems:\n- "
            note = refused + "\n- ".join(problems) if problems else ""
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

    def _texts(self, article: Article, source: str) -> dict[str, dict]:
        """Os três níveis em inglês. A IA conta os mesmos fatos em todos, e depois cada frase é conferida sozinha."""

        def check(raw: dict) -> tuple[dict, list[str]]:
            levels = {name: clean_text(_level_of(raw, name)) for name in LEVELS}
            problems = _problems_of(levels)
            if problems:  # não gasta tempo com as frases de um texto que já vai ser refeito
                return levels, problems
            lost = []
            for name in LEVELS:
                paragraphs = self._proofread(source, name, raw["paragraphs"])
                title = self._right(source, name, article.title, raw["title"][name], headline=True)
                levels[name] = clean_text({"title": title, "paragraphs": paragraphs})
                if not paragraphs[0][0]:
                    lost.append(f"{name}: the first fact is the main news, so its sentence must be right")
            return levels, lost + _problems_of(levels)

        schema = _facts_schema(least=4 if article.words >= LONG_STORY else 3)
        return self._ask_until_good("textos", EDITOR, facts_prompt(source), schema, check)

    def _proofread(self, source: str, name: str, paragraphs: list[list[dict]]) -> list[list[str]]:
        """As frases de um nível, na ordem de leitura. Fica vazia a que não teve conserto."""
        done, before = [], ""
        for facts in paragraphs:
            sentences = []
            for fact in facts:
                sentence = self._right(source, name, fact["quote"], fact[name], before)
                sentences.append(sentence)
                before = sentence or before
            done.append(sentences)
        return done

    def _right(self, source: str, name: str, quote: str, sentence: str, before="", headline=False) -> str:
        """A frase, se estiver certa. A errada é escrita de novo, com o motivo, e sai se não tiver conserto."""
        for attempt in range(ATTEMPTS):
            mistake = sentence and self._mistake(source, sentence, before, headline)
            if not mistake:
                return sentence
            fixed = ""
            if attempt < ATTEMPTS - 1:
                guide = HEADLINE_GUIDE if headline else LEVEL_GUIDE[name]
                prompt = fix_prompt(source, name, guide, quote, before, sentence, mistake)
                fixed = self._ask(EDITOR, prompt, FIX_SCHEMA, attempt)["sentence"].strip()
            self._log(f"  {name}: {sentence} [{mistake}] -> {fixed or '(cortada)'}")
            sentence = fixed
        return ""

    def _mistake(self, source: str, sentence: str, before: str, headline: bool) -> str:
        """O que há de errado em uma frase, pelas regras ou pela comparação com a notícia. Vazio se ela está certa.

        A IA copia antes o trecho que trata do assunto e diz o que a frase tem de diferente. Só com o veredito, ela
        deixa passar mais erros.
        """
        broken_rule = sentence_problem(sentence, source, opening=not before and not headline)
        if broken_rule:
            return broken_rule
        answer = self._ask(EDITOR, check_prompt(source, sentence, before), CHECK_SCHEMA)
        if not answer["wrong"]:
            return ""
        reason = answer["difference"].strip()
        return reason if reason.lower().strip(".") not in ("", "nothing") else "it is false or it is not natural English"

    def _translated(self, name: str, level: dict, context: str) -> dict:
        lines = lines_of(level)

        def check(raw: dict) -> tuple[dict, list[str]]:
            portuguese = dict(zip(lines, map(without_number, [raw["title_pt"], *raw["sentences_pt"]]), strict=True))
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
        """A IA responde às próprias perguntas lendo só o texto. Se ela errar, a pergunta não é clara e sai."""
        if not questions:
            return []
        letters = self._ask(EDITOR, answers_prompt(source, questions), _answers_schema(len(questions)))["answers"]
        return [question for question, letter in zip(questions, letters) if "ABC"[question["answer"]] == letter]

    def adapt(self, article: Article) -> dict:
        source = article_source(article)
        category = self._category(source)
        texts = self._texts(article, source)
        context = text_source(texts["B1"]["title"], level_text(texts["B1"]))
        levels = {}
        for name in LEVELS:
            level = self._translated(name, texts[name], "" if name == "B1" else context)
            level.update(self._study_material(name, level, f"{article.link} {name}"))
            problems = check_level(name, level)
            if problems:
                raise AdaptationError("; ".join(problems))
            levels[name] = level
        return {"category": category, "levels": levels, "adapted_by": self.model}
