// Leitura em voz alta com a voz do próprio aparelho. Fala uma frase por vez: assim dá para
// acompanhar no texto, e pausar funciona igual no Android, no iPhone e no computador.

const synth = window.speechSynthesis;
synth?.getVoices(); // o navegador só começa a carregar a lista de vozes depois do primeiro pedido

// vozes de brincadeira do macOS e do iOS, que também se anunciam como inglês
const NOVELTY =
  /albert|bad news|bahh|bells|boing|bubbles|cellos|good news|jester|organ|superstar|trinoids|whisper|wobble|zarvox|fred|junior|kathy|ralph|eddy|flo|grandma|grandpa|reed|rocko|sandy|shelley/i;

function rating(voice) {
  let points = 0;
  if (/^en[-_]us/i.test(voice.lang)) points += 2;
  if (/natural|neural|premium|enhanced/i.test(voice.name)) points += 5;
  if (/google|samantha|ava|aria|jenny/i.test(voice.name)) points += 3;
  if (NOVELTY.test(voice.name)) points -= 10;
  return points;
}

export function bestVoice(voices) {
  return voices.filter((voice) => /^en([-_]|$)/i.test(voice.lang)).sort((a, b) => rating(b) - rating(a))[0] ?? null;
}

export class Player {
  static supported = Boolean(synth && window.SpeechSynthesisUtterance);

  // onChange({ playing, index }) avisa qual frase está sendo lida; onError() quando não há voz
  constructor({ onChange, onError }) {
    this.onChange = onChange;
    this.onError = onError;
    this.sentences = [];
    this.index = 0;
    this.playing = false;
    this.rate = 1;
    this.turn = 0; // muda a cada comando; avisos de falas antigas são ignorados
  }

  load(sentences) {
    this.stop();
    this.sentences = sentences;
  }

  setRate(rate) {
    this.rate = rate;
    if (this.playing) this.#speak(this.index);
  }

  toggle() {
    if (this.playing) this.pause();
    else this.#speak(this.index);
  }

  pause() {
    this.turn++;
    synth?.cancel();
    this.playing = false;
    this.onChange({ playing: false, index: this.index });
  }

  stop() {
    this.turn++;
    synth?.cancel();
    this.playing = false;
    this.index = 0;
    this.onChange({ playing: false, index: -1 });
  }

  // fala um trecho solto (uma frase ou uma palavra) sem mexer no ponto da leitura
  say(text, index = -1) {
    if (this.playing) this.pause();
    this.#utter(text, () => this.onChange({ playing: false, index: -1 }));
    this.onChange({ playing: false, index });
  }

  #speak(index) {
    this.index = index;
    this.playing = true;
    this.onChange({ playing: true, index });
    this.#utter(this.sentences[index], () => {
      if (index + 1 < this.sentences.length) this.#speak(index + 1);
      else this.stop();
    });
  }

  #utter(text, onEnd) {
    const turn = ++this.turn;
    const voices = synth.getVoices();
    const voice = bestVoice(voices);
    if (!voice && voices.length) {
      // sem voz em inglês o aparelho leria com sotaque de outra língua, o que atrapalha quem estuda
      queueMicrotask(() => {
        this.stop();
        this.onError();
      });
      return;
    }
    const utterance = new SpeechSynthesisUtterance(text);
    if (voice) utterance.voice = voice;
    utterance.lang = voice?.lang ?? "en-US";
    utterance.rate = this.rate;
    utterance.onend = () => turn === this.turn && onEnd();
    utterance.onerror = () => {
      if (turn !== this.turn) return;
      this.stop();
      this.onError();
    };
    this.current = utterance; // sem esta referência o Chrome pode descartar a fala antes do fim
    if (synth.speaking || synth.pending) {
      synth.cancel();
      setTimeout(() => turn === this.turn && synth.speak(utterance), 60); // o Chrome perde a fala colada em um cancel()
    } else {
      synth.speak(utterance); // direto no toque: o iPhone só libera a voz assim
    }
  }
}
