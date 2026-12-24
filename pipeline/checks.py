"""Conferência: o que um texto precisa cumprir para ir para o site."""
from __future__ import annotations

import random
import re
import unicodedata
from difflib import SequenceMatcher

LEVELS = ("A1", "A2", "B1")
WORD_LIMITS = {"A1": (45, 120), "A2": (75, 180), "B1": (120, 270)}  # mínimo e máximo aceitos em cada nível
LONGEST_AVERAGE = {"A1": 10, "A2": 15, "B1": 23}  # média de palavras por frase; acima disso o texto está difícil
QUESTIONS_PER_LEVEL = 3
MIN_VOCABULARY, MAX_VOCABULARY = 3, 5


def _plain(value) -> str:
    return re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""


def _contains(text: str, word: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE) is not None


_NUMBER_WORDS = {
    word: number
    for number, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen twenty".split()
    )
} | {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}


def _digits(text: str) -> set[str]:
    return {number.replace(",", "") for number in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def _known_numbers(source: str) -> set[str]:
    """Números da notícia, também os escritos por extenso ("three decades" permite 3 e 30)."""
    known = _digits(source)
    for word, unit in re.findall(r"\b([a-z]+|\d+)(?:[ -](decades|dozen|hundred|thousand))?\b", source.lower()):
        value = int(word) if word.isdigit() else _NUMBER_WORDS.get(word)
        if value is not None:
            known.add(str(value))
            known.add(str(value * {"decades": 10, "dozen": 12, "hundred": 100, "thousand": 1000}.get(unit, 1)))
    return known


_PORTUGUESE = set("de da dos das em na nos nas que é um uma para por com não ao foi são também pelo pela sua seu os".split())
_ENGLISH = set("the of and is are to in that it with was were by this they be has have from their".split())


def _portuguese_score(text: str) -> int:
    """Positivo quando há mais palavrinhas típicas do português, negativo quando há mais do inglês."""
    words = re.findall(r"[a-zà-ú]+", text.lower())
    return sum(word in _PORTUGUESE for word in words) - sum(word in _ENGLISH for word in words)


# frases que não contam nada, como "This is a difficult thing." e "The work is very hard."
_EMPTY = re.compile(
    r"(this|that|it|the (work|task|job|problem|situation|story)) is (an? )?((very|really|also|so) )*"
    r"(difficult|hard|important|big|great|good|bad|serious|complex|special|interesting)"
    r"( (thing|problem|situation|task|challenge|change|idea|issue|work|job|story))?( for (them|people|everyone))?[.!]",
    re.IGNORECASE,
)


def _breaks(text: str) -> int:
    """Quantas vezes uma frase termina e outra começa."""
    return len(re.findall(r"[.!?]\s+[A-ZÀ-Ú]", text))


def _translation_problem(english: str, portuguese: str) -> str:
    """O que há de errado na tradução de uma frase; vazio quando ela parece boa."""
    if not portuguese or portuguese == english:
        return "has no Portuguese translation"
    length, translated = len(english.split()), len(portuguese.split())
    if translated > 2 * length + 3 or length > 2 * translated + 3 or _breaks(portuguese) > _breaks(english):
        return "has a translation that does not match it"
    if _portuguese_score(portuguese) < 0:
        return "has a translation that is not in Portuguese"
    return ""


def sentences_of(level: dict) -> list[dict]:
    return [sentence for paragraph in level["paragraphs"] for sentence in paragraph]


def level_text(level: dict) -> str:
    return " ".join(sentence["en"] for sentence in sentences_of(level))


def check_text(name: str, raw: dict, source: str = "") -> tuple[dict, list[str]]:
    """Limpa o texto de um nível e lista o que está errado nele."""
    problems = []
    level = {"title": _plain(raw["title"]), "title_pt": _plain(raw["title_pt"]), "paragraphs": []}
    if not level["title"] or not level["title_pt"]:
        problems.append("title or title_pt is missing")
    for paragraph in raw["paragraphs"]:
        sentences = [{"en": _plain(sentence["en"]), "pt": _plain(sentence["pt"])} for sentence in paragraph]
        sentences = [sentence for sentence in sentences if sentence["en"] and not _EMPTY.fullmatch(sentence["en"])]
        if sentences:
            level["paragraphs"].append(sentences)

    sentences, text = sentences_of(level), level_text(level)
    count, (low, high) = len(text.split()), WORD_LIMITS[name]
    if not low <= count <= high:
        problems.append(f"the text has {count} words, it must have between {low} and {high}")
    elif count / len(sentences) > LONGEST_AVERAGE[name]:
        problems.append(f"the sentences are too long for {name}, use at most {LONGEST_AVERAGE[name]} words on average")
    for sentence in sentences:
        problem = _translation_problem(sentence["en"], sentence["pt"])
        if problem:
            problems.append(f'"{sentence["en"]}" {problem}')
    if _portuguese_score(text) > 0:
        problems.append('every "en" must be in English')
    invented = sorted(_digits(f"{level['title']} {text}") - _known_numbers(source)) if source else []
    if invented:
        problems.append(f"these numbers are not in the article: {', '.join(invented)}")
    return level, problems


def check_vocabulary(raw: list[dict], text: str) -> list[dict]:
    """Só as palavras completas e que aparecem no texto do jeito que foram escritas, na ordem do texto."""
    found: dict[str, dict] = {}
    for item in raw:
        entry = {key: _plain(item[key]) for key in ("word", "pt", "example")}
        if all(entry.values()) and _contains(text, entry["word"]):
            found.setdefault(entry["word"].lower(), entry)
    position = {word: re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE).start() for word in found}
    return [found[word] for word in sorted(found, key=position.get)]


def _obvious(entry: dict) -> bool:
    """"Discrimination" e "discriminação" quase não mudam: a palavra ensina pouco a um brasileiro."""
    word, meaning = (
        unicodedata.normalize("NFD", entry[key].lower()).encode("ascii", "ignore").decode() for key in ("word", "pt")
    )
    return SequenceMatcher(None, word, meaning).ratio() > 0.75


def choose_vocabulary(raw: list[dict], text: str) -> list[dict]:
    """Até cinco palavras do texto. As óbvias só entram se faltar palavra para o mínimo."""
    entries = check_vocabulary(raw, text)
    useful = [entry for entry in entries if not _obvious(entry)][:MAX_VOCABULARY]
    obvious = [entry for entry in entries if _obvious(entry)][: max(0, MIN_VOCABULARY - len(useful))]
    return [entry for entry in entries if entry in useful or entry in obvious]


def check_questions(raw: list[dict]) -> list[dict]:
    """Só as perguntas completas, com três respostas diferentes e uma certa."""
    questions = []
    for item in raw:
        question = {
            "question": _plain(item["question"]),
            "options": [_plain(option) for option in item["options"]],
            "answer": item["answer"],
            "explanation_pt": _plain(item["explanation_pt"]),
        }
        options, answer = question["options"], question["answer"]
        distinct = len(options) == 3 and all(options) and len({option.lower().rstrip(".") for option in options}) == 3
        valid_answer = isinstance(answer, int) and not isinstance(answer, bool) and 0 <= answer < 3
        if question["question"] and question["explanation_pt"] and distinct and valid_answer:
            questions.append(question)
    return questions


def check_level(name: str, level: dict) -> list[str]:
    """Confere um nível já no formato do site. Vale para a edição do dia e para as que já foram publicadas."""
    try:
        clean, problems = check_text(name, level)
        text = level_text(clean)
        clean["vocabulary"] = check_vocabulary(level["vocabulary"], text)
        clean["questions"] = check_questions(level["questions"])
    except (AttributeError, KeyError, TypeError, ZeroDivisionError) as error:
        return [f"{name}: wrong structure ({type(error).__name__}: {error})"]
    if not MIN_VOCABULARY <= len(clean["vocabulary"]) <= MAX_VOCABULARY:
        problems.append(f"there must be {MIN_VOCABULARY} to {MAX_VOCABULARY} vocabulary words from the text")
    if len(clean["questions"]) != QUESTIONS_PER_LEVEL:
        problems.append(f"there must be {QUESTIONS_PER_LEVEL} complete questions")
    if not problems and clean != level:
        problems.append("there are leftovers that the site should not receive")
    return [f"{name}: {problem}" for problem in problems]


def _option(text: str) -> str:
    """Tira o ponto final: quando só a alternativa certa vem com ponto, ele entrega a resposta."""
    text = _plain(text)
    return text[:-1] if text.endswith(".") and text.count(".") == 1 else text


def shuffled_questions(raw: list[dict], seed: str) -> list[dict]:
    """Troca "certa + duas erradas" por três alternativas embaralhadas, sempre do mesmo jeito para a mesma notícia."""
    generator = random.Random(seed)
    questions = []
    for item in raw:
        options = [_option(option) for option in (item["right"], *item["wrong"])]
        order = generator.sample(range(3), 3)
        questions.append(
            {
                "question": item["question"],
                "options": [options[position] for position in order],
                "answer": order.index(0),
                "explanation_pt": item["explanation_pt"],
            }
        )
    return questions
