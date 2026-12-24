import { headlineFont, setHeadline, setHeadlines } from "./headline.js";
import { Player } from "./player.js";

const LEVELS = { A1: "iniciante", A2: "básico", B1: "intermediário" };
const SPEEDS = [0.7, 0.85, 1];
const FIRST_SPEED = { A1: 0.7, A2: 0.85, B1: 1 };
const RECENT_EDITIONS = 12; // quantas edições antigas a primeira página mostra de início

const main = document.getElementById("main");
const dateLine = document.getElementById("date");
let leave = () => {}; // o que precisa parar ao sair da página atual (a leitura em voz alta)

// --- preferências deste aparelho ---

const memory = {
  read(key, fallback) {
    try {
      return JSON.parse(localStorage.getItem(`english-news:${key}`)) ?? fallback;
    } catch {
      return fallback;
    }
  },
  write(key, value) {
    try {
      localStorage.setItem(`english-news:${key}`, JSON.stringify(value));
    } catch {
      // sem armazenamento (aba anônima, por exemplo) o site só não lembra as escolhas
    }
  },
};

const settings = {
  level: memory.read("level", "A2"),
  speed: memory.read("speed", null),
  translation: memory.read("translation", false),
};
if (!LEVELS[settings.level]) settings.level = "A2";

// As perguntas fazem parte do endereço das respostas: se a edição for refeita, o quiz começa de novo.
const answersKey = (date, article) =>
  ["answers", date, article.id, settings.level, ...article.levels[settings.level].questions.map((item) => item.question)].join(":");

// --- montagem da página ---

// Cria elementos sempre com texto puro: nada do que vem da IA ou das fontes é lido como HTML.
function h(tag, attributes = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value === false || value === null || value === undefined) continue;
    if (name.startsWith("on")) element.addEventListener(name.slice(2), value);
    else if (name === "data") Object.assign(element.dataset, value);
    else element.setAttribute(name, value === true ? "" : value);
  }
  element.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
  return element;
}

const ICONS = {
  play: "M6 4v16l14-8z",
  pause: "M6 4h4v16H6zM14 4h4v16h-4z",
  sound: "M4 9v6h4l5 5V4L8 9zM16 8.2v7.6a4.3 4.3 0 0 0 0-7.6zM16 3.6v2.3a6.6 6.6 0 0 1 0 12.2v2.3a8.8 8.8 0 0 0 0-16.8z",
};
const MARKS = { right: "M4 13.5l5.2 5L20.5 5", wrong: "M5.5 5.5l13 13M18.5 5.5l-13 13" };

function svg(path, className) {
  const image = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  image.setAttribute("viewBox", "0 0 24 24");
  image.setAttribute("class", className);
  image.setAttribute("aria-hidden", "true");
  const shape = document.createElementNS("http://www.w3.org/2000/svg", "path");
  shape.setAttribute("d", path);
  image.append(shape);
  return image;
}

const day = (iso) => new Date(`${iso}T12:00:00`);
const englishDate = (iso) =>
  day(iso).toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric", year: "numeric" });
const portugueseDate = (iso) => day(iso).toLocaleDateString("pt-BR", { day: "numeric", month: "long", year: "numeric" });

const headline = (tag, text, scale = 1, attributes = {}) =>
  h(tag, { ...attributes, class: "headline", lang: "en", data: { text, level: settings.level, scale } }, text);
const origin = (article) => h("p", { class: "origin", lang: "en" }, `${article.category} story from ${article.source.name}`);
const sentencesOf = (level) => level.paragraphs.flat();

function levelPicker({ compact = false } = {}) {
  const choose = (event) => {
    settings.level = event.target.value;
    memory.write("level", settings.level);
    render({ animate: true, keepFocus: event.target.value });
  };
  return h(
    "fieldset",
    { class: compact ? "levels compact" : "levels" },
    h("legend", { class: compact && "hidden-label" }, "Escolha seu nível"),
    h(
      "div",
      {},
      Object.entries(LEVELS).map(([level, description]) =>
        h(
          "label",
          { data: { level } },
          h("input", { type: "radio", name: "level", value: level, checked: level === settings.level, onchange: choose }),
          h("b", {}, level),
          h("span", { class: compact && "hidden-label" }, description),
        ),
      ),
    ),
  );
}

// --- primeira página ---

function storyCard(edition, article, position) {
  const level = article.levels[settings.level];
  const answers = memory.read(answersKey(edition.date, article), []);
  const correct = level.questions.filter((question, index) => answers[index] === question.answer).length;
  const done = answers.filter((answer) => answer !== null && answer !== undefined).length === level.questions.length;
  const title = headline("a", level.title, position ? 0.84 : 1, { href: `#${edition.date}-${article.id}` });
  const sentences = sentencesOf(level).map((sentence) => sentence.en);
  return h(
    "article",
    { class: position ? "story" : "story lead" },
    h("h2", {}, title),
    origin(article),
    h("p", { class: "excerpt", lang: "en" }, sentences.slice(0, 2).join(" ")),
    !position && h("p", { class: "excerpt more", lang: "en" }, sentences.slice(2, 6).join(" ")), // só na tela larga
    h("span", { class: "link" }, done ? `Você acertou ${correct} de ${level.questions.length}` : "Ler e ouvir"),
  );
}

function archive(editions, current) {
  const others = editions.filter((entry) => entry.date !== current);
  if (!others.length) return null;
  const items = (entries) =>
    entries.map((entry) =>
      h(
        "li",
        { lang: "en" },
        h("a", { href: `#${entry.date}` }, englishDate(entry.date)),
        h("p", {}, entry.articles.map((article) => article.title).join(". ")),
      ),
    );
  const list = h("ul", {}, items(others.slice(0, RECENT_EDITIONS)));
  const showAll = (event) => {
    list.append(...items(others.slice(RECENT_EDITIONS)));
    list.children[RECENT_EDITIONS].querySelector("a").focus();
    event.target.remove();
  };
  return h(
    "nav",
    { class: "archive", "aria-labelledby": "archive-title" },
    h("h2", { id: "archive-title" }, "Outras edições"),
    list,
    others.length > RECENT_EDITIONS &&
      h("button", { class: "link", type: "button", onclick: showAll }, `Ver todas as ${others.length}`),
  );
}

function frontPage(edition, editions) {
  const newest = editions[0].date === edition.date;
  return [
    h(
      "div",
      { class: "front-intro" },
      h(
        "p",
        {},
        newest
          ? "Notícias reais no seu nível de inglês, com uma edição nova por dia. Tudo em azul é português."
          : [`Edição de ${portugueseDate(edition.date)}. `, h("a", { class: "link", href: "#" }, "Ver a mais nova")],
      ),
      levelPicker(),
    ),
    h("div", { class: "stories" }, edition.articles.map((article, index) => storyCard(edition, article, index))),
    archive(editions, edition.date),
  ];
}

// --- leitura ---

// Marca cada palavra só na primeira vez que ela aparece na notícia; `waiting` guarda as que ainda faltam.
function markVocabulary(text, vocabulary, waiting, onWord) {
  const words = vocabulary.map((entry) => entry.word).sort((a, b) => b.length - a.length);
  if (!words.length) return [text];
  const escaped = words.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pattern = new RegExp(`(?<![\\p{L}\\p{N}])(${escaped.join("|")})(?![\\p{L}\\p{N}])`, "giu");
  return text.split(pattern).map((part, index) => {
    if (index % 2 === 0) return part;
    const entry = vocabulary.find((item) => item.word.toLowerCase() === part.toLowerCase());
    if (!waiting.delete(entry)) return part;
    return h("button", { class: "word", type: "button", onclick: (event) => onWord(event, entry) }, part);
  });
}

function sayButton(label, onclick) {
  return h("button", { class: "say", type: "button", "aria-label": label, onclick }, svg(ICONS.sound, "icon"));
}

function readingText(level, player) {
  let position = 0;
  const elements = [];
  const waiting = new Set(level.vocabulary);
  const paragraphs = level.paragraphs.map((paragraph) =>
    h(
      "p",
      {},
      paragraph.flatMap((sentence) => {
        const index = position++;
        const meaning = h("b", { hidden: true });
        const gloss = h(
          "span",
          { class: "gloss", lang: "pt-BR", hidden: !settings.translation },
          Player.supported && sayButton("Ouvir esta frase", () => player.say(sentence.en, index)),
          h("span", {}, meaning, sentence.pt),
        );
        const showWord = (event, entry) => {
          event.stopPropagation();
          const text = `${entry.word}: ${entry.pt}`;
          const repeated = !gloss.hidden && !meaning.hidden && meaning.textContent === text;
          meaning.textContent = text;
          meaning.hidden = repeated;
          gloss.hidden = repeated && !settings.translation;
        };
        const toggle = () => {
          gloss.hidden = !gloss.hidden;
          meaning.hidden = true;
          memory.write("knows-translation", true);
        };
        const english = h(
          "span",
          { class: "en", lang: "en", onclick: toggle },
          markVocabulary(sentence.en, level.vocabulary, waiting, showWord),
        );
        const element = h("span", { class: "sentence" }, english, gloss);
        elements.push(element);
        return [element, " "];
      }),
    ),
  );
  return { element: h("div", { class: "text", data: { level: settings.level } }, paragraphs), sentences: elements };
}

function dock(player, text, titleTranslation) {
  const speed = () => settings.speed ?? FIRST_SPEED[settings.level];
  const speedLabel = () => `${String(speed()).replace(".", ",")}×`;
  player.rate = speed();

  const play = h("button", { class: "action", type: "button", onclick: () => player.toggle() });
  const drawPlay = (playing) => play.replaceChildren(svg(playing ? ICONS.pause : ICONS.play, "icon"), playing ? "Pausar" : "Ouvir");
  drawPlay(false);

  const speedButton = h(
    "button",
    {
      class: "plain speed",
      type: "button",
      "aria-label": `Velocidade ${speedLabel()}. Mudar`,
      onclick: () => {
        settings.speed = SPEEDS[(SPEEDS.indexOf(speed()) + 1) % SPEEDS.length];
        memory.write("speed", settings.speed);
        player.setRate(settings.speed);
        speedButton.textContent = speedLabel();
        speedButton.setAttribute("aria-label", `Velocidade ${speedLabel()}. Mudar`);
      },
    },
    speedLabel(),
  );

  const translate = h(
    "button",
    {
      class: "plain translate",
      type: "button",
      "aria-pressed": String(settings.translation),
      onclick: () => {
        settings.translation = !settings.translation;
        memory.write("translation", settings.translation);
        translate.setAttribute("aria-pressed", String(settings.translation));
        titleTranslation.hidden = !settings.translation;
        for (const gloss of text.querySelectorAll(".gloss")) gloss.hidden = !settings.translation;
      },
    },
    "Tradução",
  );

  const element = h("div", { class: "dock" }, Player.supported && play, Player.supported && speedButton, translate);
  return { element, drawPlay };
}

function vocabularyList(level, player) {
  return h(
    "section",
    { class: "vocabulary" },
    h("h2", { class: "block-title" }, "Vocabulário"),
    h(
      "dl",
      {},
      level.vocabulary.map((entry) =>
        h(
          "div",
          {},
          h(
            "dt",
            { lang: "en" },
            h("span", { class: "word" }, entry.word),
            Player.supported && sayButton(`Ouvir ${entry.word}`, () => player.say(entry.word)),
          ),
          h("dd", { class: "pt" }, entry.pt),
          h("dd", { class: "en", lang: "en" }, entry.example),
        ),
      ),
    ),
  );
}

function quiz(edition, article, level) {
  const key = answersKey(edition.date, article);
  const answers = memory.read(key, []);
  const section = h("section", { class: "quiz" });
  const result = h("div", { class: "result", role: "status", hidden: true });

  const changeLevel = (target) => () => {
    settings.level = target;
    memory.write("level", target);
    render({ animate: true, top: true });
  };

  function drawResult() {
    const total = level.questions.length;
    const answered = level.questions.filter((_, index) => answers[index] !== undefined && answers[index] !== null).length;
    result.hidden = answered < total;
    if (result.hidden) return;
    const correct = level.questions.filter((question, index) => answers[index] === question.answer).length;
    const levels = Object.keys(LEVELS);
    const harder = levels[levels.indexOf(settings.level) + 1];
    const easier = levels[levels.indexOf(settings.level) - 1];
    let suggestion = null;
    if (correct === total && harder) {
      suggestion = ["Leia a mesma notícia um nível acima.", `Ler no ${harder}`, harder];
    } else if (correct <= 1 && easier) {
      suggestion = ["Comece pela versão mais fácil e depois volte para esta.", `Ler no ${easier}`, easier];
    }
    result.replaceChildren(
      h("strong", {}, `Você acertou ${correct} de ${total}.`),
      ...(suggestion ? [h("p", {}, suggestion[0])] : []),
      h(
        "div",
        { class: "choices" },
        suggestion && h("button", { class: "action", type: "button", onclick: changeLevel(suggestion[2]) }, suggestion[1]),
        h(
          "button",
          {
            class: "link",
            type: "button",
            onclick: () => {
              memory.write(key, []);
              section.replaceWith(quiz(edition, article, level));
            },
          },
          "Responder de novo",
        ),
      ),
    );
  }

  const questions = level.questions.map((question, index) => {
    const explanation = h("p", { class: "explanation", role: "status" });
    const options = question.options.map((option, choice) =>
      h("button", { class: "option", type: "button", onclick: () => answer(choice, true) }, h("span", { class: "circle" }), option),
    );
    const field = h(
      "fieldset",
      { class: "question" },
      h("legend", { lang: "en" }, question.question),
      h("div", { class: "options", lang: "en" }, options),
      explanation,
    );
    function answer(choice, now) {
      answers[index] = choice;
      if (now) {
        memory.write(key, answers);
        field.classList.add("just-answered");
      }
      options.forEach((option, position) => {
        const state = position === question.answer ? "right" : position === choice ? "wrong" : null;
        option.disabled = true;
        if (!state) return;
        option.classList.add(state);
        option.firstChild.append(svg(MARKS[state], "mark"));
        option.append(h("span", { class: "hidden-label", lang: "pt-BR" }, state === "right" ? "resposta certa" : "sua resposta, errada"));
      });
      explanation.textContent = question.explanation_pt;
      if (now) drawResult();
    }
    if (answers[index] !== undefined && answers[index] !== null) answer(answers[index], false);
    return field;
  });

  section.append(h("h2", { class: "block-title" }, "Entendeu o texto?"), ...questions, result);
  drawResult();
  return section;
}

function credit(article) {
  const { source } = article;
  const link = (href, text, language) => h("a", { href, lang: language, rel: "noopener" }, text);
  return h(
    "aside",
    { class: "credit" },
    h(
      "p",
      {},
      "Notícia original: ",
      link(source.url, source.title, "en"),
      `. ${source.author ? `Por ${source.author}, ` : ""}${source.name}, ${portugueseDate(source.published)}. Licença: `,
      link(source.license_url, source.license),
      ".",
    ),
    h("p", {}, `Adaptada e traduzida por inteligência artificial (${article.adapted_by}). Pode haver erros: na dúvida, vale o original.`),
  );
}

function articlePage(edition, article) {
  const level = article.levels[settings.level];
  const voiceError = h("p", { class: "voice-error", role: "status" });
  let text;
  let controls;
  const player = new Player({
    onChange: ({ playing, index }) => {
      controls?.drawPlay(playing);
      text?.sentences.forEach((element, position) => element.classList.toggle("speaking", position === index));
      const current = playing && text?.sentences[index];
      if (current) keepInView(current);
    },
    onError: () => {
      voiceError.textContent =
        "Este aparelho não tem uma voz em inglês. Instale uma nas configurações de conversão de texto em voz e tente de novo.";
    },
  });
  leave = () => player.stop();

  text = readingText(level, player);
  player.load(sentencesOf(level).map((sentence) => sentence.en));
  const titleTranslation = h("p", { class: "pt", hidden: !settings.translation }, level.title_pt);
  controls = dock(player, text.element, titleTranslation);

  const next = edition.articles[edition.articles.indexOf(article) + 1];
  return h(
    "article",
    { class: "reading" },
    h(
      "div",
      { class: "reading-bar" },
      h("a", { class: "link", href: edition.newest ? "#" : `#${edition.date}` }, "Voltar"),
      levelPicker({ compact: true }),
    ),
    headline("h1", level.title, 1, { tabindex: -1 }),
    titleTranslation,
    origin(article),
    !memory.read("knows-translation", false) && h("p", { class: "hint" }, "Toque em uma frase para ver a tradução."),
    h(
      "div",
      { class: "columns" },
      h("div", {}, text.element, controls.element, voiceError),
      vocabularyList(level, player),
      quiz(edition, article, level),
    ),
    next
      ? h(
          "p",
          { class: "next" },
          h("span", { class: "pt" }, "Próxima notícia"),
          h("br"),
          h("a", { href: `#${edition.date}-${next.id}`, lang: "en" }, next.levels[settings.level].title),
        )
      : h("p", { class: "next" }, h("a", { class: "link", href: edition.newest ? "#" : `#${edition.date}` }, "Voltar para a primeira página")),
    credit(article),
  );
}

function keepInView(element) {
  const box = element.getBoundingClientRect();
  if (box.top > 90 && box.bottom < window.innerHeight - 120) return;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  window.scrollBy({ top: box.top - window.innerHeight * 0.35, behavior: calm ? "auto" : "smooth" });
}

// --- navegação ---
// "#" é a edição mais nova, "#2026-12-21" uma edição e "#2026-12-21-titulo" uma notícia dela.

const loaded = new Map();
function load(file) {
  if (!loaded.has(file)) {
    const request = fetch(`editions/${file}.json`, { cache: "no-cache" }).then((response) => {
      if (!response.ok) throw new Error(`${file}: ${response.status}`);
      return response.json();
    });
    request.catch(() => loaded.delete(file));
    loaded.set(file, request);
  }
  return loaded.get(file);
}

// A edição de amanhã fica pronta na véspera e só aparece quando o dia chega neste aparelho.
function released(editions) {
  const now = new Date();
  const today = new Date(now - now.getTimezoneOffset() * 60 * 1000).toISOString().slice(0, 10);
  const until = editions.findIndex((entry) => entry.date <= today);
  if (until > 0) load(editions[0].date).catch(() => {}); // já guarda a próxima, para ela abrir de manhã sem internet
  return until > 0 ? editions.slice(until) : editions;
}

let shown = null; // endereço que está na tela
let renders = 0;
const scrollPositions = new Map();

async function render({ animate = false, top = false, keepFocus = null } = {}) {
  const turn = ++renders;
  const address = location.hash.slice(1);
  const moved = shown !== null && shown !== address;
  if (moved) scrollPositions.set(shown, window.scrollY);

  let content;
  let title = "English News";
  try {
    const [index] = await Promise.all([load("index"), headlineFont().catch(() => null)]);
    const editions = released(index.editions);
    const entry = editions.find((item) => item.date === address.slice(0, 10)) ?? editions[0];
    const file = entry && (await load(entry.date));
    if (turn !== renders) return; // a pessoa já foi para outra página
    leave();
    leave = () => {};
    if (!entry) {
      content = h("p", { class: "notice" }, "A primeira edição ainda não saiu. Volte amanhã de manhã.");
    } else {
      const edition = { ...file, newest: entry === editions[0] };
      const article = edition.articles.find((item) => `${edition.date}-${item.id}` === address);
      dateLine.textContent = englishDate(edition.date);
      content = article ? articlePage(edition, article) : frontPage(edition, editions);
      if (article) title = `${article.levels[settings.level].title} | English News`;
    }
  } catch (error) {
    if (turn !== renders) return;
    console.error(error);
    content = h(
      "div",
      { class: "notice" },
      h("p", {}, "Não deu para carregar as notícias. Confira a internet e tente de novo."),
      h("p", {}, h("button", { class: "action", type: "button", onclick: () => render() }, "Tentar de novo")),
    );
  }

  document.title = title;
  main.replaceChildren(...[content].flat().filter(Boolean));
  setHeadlines(main, { animate });
  shown = address;

  if (keepFocus) main.querySelector(`input[value="${keepFocus}"]`)?.focus({ preventScroll: true });
  else if (moved) (main.querySelector("h1") ?? main).focus({ preventScroll: true });
  if (moved) window.scrollTo(0, main.querySelector(".reading") ? 0 : (scrollPositions.get(address) ?? 0));
  else if (top) window.scrollTo(0, 0);
}

history.scrollRestoration = "manual";
window.addEventListener("hashchange", () => render());
window.addEventListener("pagehide", () => leave());

// jornal que ficou aberto desde ontem procura a edição nova quando volta para a tela
let checkedAt = Date.now();
document.addEventListener("visibilitychange", () => {
  if (document.hidden || Date.now() - checkedAt < 60 * 60 * 1000 || main.querySelector(".reading")) return;
  checkedAt = Date.now();
  loaded.delete("index");
  render();
});

let width = 0;
new ResizeObserver(() => {
  if (main.clientWidth === width) return;
  width = main.clientWidth;
  for (const element of main.querySelectorAll(".headline")) setHeadline(element);
}).observe(main);

render();

try {
  await navigator.serviceWorker?.register("sw.js");
} catch (error) {
  console.info("Sem leitura offline neste navegador:", error); // o resto do site funciona igual
}
