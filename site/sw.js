// Guarda o jornal no aparelho para abrir sem internet. Com internet, vale sempre a versão mais nova.

const PREFIX = "english-news-";
const CACHE = `${PREFIX}1`;
const WAIT = 4000; // quanto a internet pode demorar, em ms, antes de valer a cópia guardada
const SHELL = [
  "./",
  "style.css",
  "app.js",
  "headline.js",
  "player.js",
  "manifest.webmanifest",
  "fonts/roboto-serif-headline.woff2",
  "fonts/roboto-serif-text.woff2",
  "fonts/andika-400.woff2",
  "fonts/andika-700.woff2",
  "icons/icon.svg",
  "icons/icon-192.png",
];

async function install() {
  const cache = await caches.open(CACHE);
  await cache.addAll([...SHELL, "editions/index.json"]);
  const { editions } = await (await cache.match("editions/index.json")).json();
  await cache.addAll(editions.slice(0, 2).map((entry) => `editions/${entry.date}.json`)); // a de hoje e a de amanhã
  await self.skipWaiting();
}

// Outros projetos do mesmo endereço (usuario.github.io) têm as cópias deles: só apaga as deste site.
async function activate() {
  const names = await caches.keys();
  await Promise.all(names.filter((name) => name.startsWith(PREFIX) && name !== CACHE).map((name) => caches.delete(name)));
  await self.clients.claim();
}

async function download(request, cache) {
  const response = await fetch(request);
  if (response.ok) await cache.put(request, response.clone());
  return response;
}

async function answer(event) {
  const cache = await caches.open(CACHE);
  const saved = await cache.match(event.request, { ignoreSearch: true });
  const network = download(event.request, cache);
  if (!saved) return network;
  event.waitUntil(network.catch(() => {})); // a cópia nova chega mesmo que a antiga já tenha sido usada
  const late = new Promise((resolve) => setTimeout(resolve, WAIT, saved));
  const response = await Promise.race([network, late]).catch(() => saved);
  return response.ok ? response : saved;
}

self.addEventListener("install", (event) => event.waitUntil(install()));
self.addEventListener("activate", (event) => event.waitUntil(activate()));
self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method === "GET" && new URL(request.url).origin === location.origin) event.respondWith(answer(event));
});
