// Monta a manchete como nos tipos de madeira dos jornais antigos: divide o título em linhas e
// ajusta a largura das letras até cada linha preencher a coluna. Título curto, que é o do nível
// mais fácil, sai com letras maiores.

const STRETCH = [50, 150]; // limites de font-stretch, em %
const RESIZE = [0.84, 1.22]; // quando esticar não basta, a linha pode ter um corpo um pouco diferente
const TARGET = { A1: 0.19, A2: 0.135, B1: 0.115 }; // corpo ideal da letra, em proporção da coluna
const LARGEST = { A1: 132, A2: 100, B1: 84 };
const MAX_LINES = 5;
const MAX_WORDS = 14;

let probe;
let elasticity;

// largura do texto com corpo de 1px
function widthOf(text, stretch = 100) {
  if (!probe) {
    const box = document.createElement("div");
    box.className = "headline-probe";
    box.setAttribute("aria-hidden", "true");
    probe = document.createElement("span");
    box.append(probe);
    document.body.append(box);
  }
  probe.style.fontStretch = `${stretch}%`;
  probe.textContent = text;
  return probe.getBoundingClientRect().width / 100;
}

// quanto a letra consegue encolher e alargar em relação à largura normal
function limits() {
  if (!elasticity) {
    const sample = "Real news stories in simple English";
    const normal = widthOf(sample);
    elasticity = STRETCH.map((stretch) => widthOf(sample, stretch) / normal);
  }
  return elasticity;
}

function compose(words, width, target) {
  const [narrow, wide] = limits();
  const clamp = (value, low, high) => Math.min(Math.max(value, low), high);
  const known = new Map();
  const natural = (from, to) => {
    const key = from * 100 + to;
    if (!known.has(key)) known.set(key, widthOf(words.slice(from, to).join(" ")));
    return known.get(key);
  };

  let best = null;
  const gaps = words.length - 1;
  for (let mask = 0; mask < 1 << gaps; mask++) {
    const lines = [];
    let start = 0;
    for (let gap = 0; gap < gaps; gap++) {
      if (mask & (1 << gap)) {
        lines.push([start, gap + 1]);
        start = gap + 1;
      }
    }
    lines.push([start, words.length]);
    if (lines.length > MAX_LINES) continue;

    const widths = lines.map(([from, to]) => natural(from, to));
    const smallest = width / (wide * RESIZE[1] * Math.min(...widths));
    const largest = width / (narrow * RESIZE[0] * Math.max(...widths));
    if (smallest > largest) continue; // não há corpo de letra que faça todas as linhas caberem
    const size = clamp(target, smallest, largest);
    const needs = widths.map((line) => width / (size * line)); // quanto cada linha precisa crescer ou encolher
    const resizes = needs.map((need) => need / clamp(need, narrow, wide)); // a parte que esticar não resolve
    const mean = (values) => values.reduce((sum, value) => sum + Math.log(value) ** 2, 0) / values.length;
    const cost = 1.5 * Math.abs(Math.log(size / target)) + 2 * mean(needs) + 8 * mean(resizes);
    if (!best || cost < best.cost) {
      best = { cost, size, lines: lines.map(([from, to], index) => ({ from, to, resize: resizes[index] })) };
    }
  }
  return best;
}

function stretchToFill(text, size, width) {
  let [low, high] = STRETCH;
  for (let step = 0; step < 9; step++) {
    const middle = (low + high) / 2;
    if (widthOf(text, middle) * size > width) high = middle;
    else low = middle;
  }
  return low;
}

export function setHeadline(element, { animate = false } = {}) {
  const { text, level, scale = 1 } = element.dataset;
  const width = element.clientWidth;
  const words = text.split(" ");
  if (!width || words.length > MAX_WORDS) return;

  const target = Math.min(width * TARGET[level], LARGEST[level]) * scale;
  const composed = compose(words, width, target);
  if (!composed) return; // fica o texto comum, com quebra de linha normal

  element.style.fontSize = `${composed.size}px`;
  const lines = composed.lines.map(({ from, to, resize }) => {
    const line = document.createElement("span");
    line.className = "line";
    line.textContent = words.slice(from, to).join(" ");
    const stretch = stretchToFill(line.textContent, composed.size * resize, width);
    // os números estreitam menos que as letras: se a linha ainda sobrar, diminui o corpo dela
    const filled = (widthOf(line.textContent, stretch) * composed.size * resize) / width;
    line.style.fontSize = `${filled > 1 ? (0.995 * resize) / filled : resize}em`;
    line.style.fontStretch = `${animate ? STRETCH[0] : stretch}%`;
    if (animate) requestAnimationFrame(() => requestAnimationFrame(() => (line.style.fontStretch = `${stretch}%`)));
    return line;
  });
  // o espaço entre as linhas mantém o título inteiro para leitores de tela e para copiar
  element.replaceChildren(...lines.flatMap((line, index) => (index ? [" ", line] : [line])));
  element.classList.add("set");
}

export function setHeadlines(root, options) {
  for (const element of root.querySelectorAll(".headline")) setHeadline(element, options);
}

export const headlineFont = () => document.fonts.load('800 100px "Roboto Serif Headline"');
