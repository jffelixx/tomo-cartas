// Tomo: guarda o app no aparelho para abrir rápido e funcionar sem internet.
// Arquivos do próprio Tomo: busca sempre a versão nova na internet; sem conexão, usa a cópia guardada.
// Bibliotecas e fontes (CDN): usa a cópia guardada e atualiza em segundo plano.
// Nunca guarda: Supabase (contas e nuvem), Scryfall (preços), câmbio e a base de cartas (essa já fica no IndexedDB).
const CACHE = 'tomo-v0.45';
const ESSENCIAIS = ['./', 'index.html', 'privacidade.html', 'manifest.json', 'icones/icone-192.png', 'icones/icone-512.png', 'icones/apple-touch-icon.png', 'icones/icone.svg', 'fontes/cinzel-latin-700-normal.woff2', 'fontes/marcellus-latin-400-normal.woff2', 'fontes/inter-latin-400-normal.woff2', 'fontes/inter-latin-600-normal.woff2', 'fontes/inter-latin-700-normal.woff2'];
const EXTERNOS = ['cdn.jsdelivr.net', 'fonts.googleapis.com', 'fonts.gstatic.com', 'tessdata.projectnaptha.com'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ESSENCIAIS)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === location.origin) {
    e.respondWith(
      fetch(req).then(r => {
        if (r.ok) { const copia = r.clone(); caches.open(CACHE).then(c => c.put(req, copia)); }
        return r;
      }).catch(async () => (await caches.match(req, {ignoreSearch: true})) || (req.mode === 'navigate' ? caches.match('index.html') : Response.error()))
    );
    return;
  }
  if (EXTERNOS.includes(url.hostname) && !url.pathname.includes('/gh/jffelixx/')) {
    e.respondWith(caches.open(CACHE).then(async c => {
      const guardada = await c.match(req);
      const nova = fetch(req).then(r => { if (r.ok || r.type === 'opaque') c.put(req, r.clone()); return r; }).catch(() => guardada);
      return guardada || nova;
    }));
  }
});
