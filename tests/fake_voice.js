// Voz de mentira para os testes: cada fala fica registrada em window.spoken e termina depois de window.speechTime ms.
window.spoken = [];
window.speechTime ??= 30;
window.voices ??= [
  { name: "Luciana", lang: "pt-BR" },
  { name: "Google US English", lang: "en-US" },
];
let current = null;
let timer = null;
window.SpeechSynthesisUtterance = class {
  constructor(text) {
    this.text = text;
  }
};
Object.defineProperty(window, "speechSynthesis", {
  value: {
    getVoices: () => window.voices,
    get speaking() {
      return current !== null;
    },
    pending: false,
    speak(utterance) {
      current = utterance;
      window.spoken.push({ text: utterance.text, rate: utterance.rate, lang: utterance.lang });
      timer = setTimeout(() => {
        current = null;
        utterance.onend();
      }, window.speechTime);
    },
    cancel() {
      clearTimeout(timer);
      const cut = current;
      current = null;
      if (cut) setTimeout(() => cut.onerror({ error: "canceled" }));
    },
  },
});
