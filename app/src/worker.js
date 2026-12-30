// Servidor do Tomo no Cloudflare: entrega os arquivos do site e faz de intermediário
// para o Commander Spellbook (o navegador do celular bloqueia a consulta direta).
const CSB = 'https://backend.commanderspellbook.com/find-my-combos?limit=200';

async function consultarCombos(commanders, main) {
  const r = await fetch(CSB, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', Accept: 'application/json', 'User-Agent': 'Tomo/1.0 (+https://tomo.jffelixx.workers.dev)'},
    body: JSON.stringify({commanders, main}),
  });
  return new Response(await r.text(), {status: r.status, headers: {'Content-Type': r.headers.get('Content-Type') || 'application/json', 'Cache-Control': 'no-store'}});
}
const erro = (status, msg) => new Response(JSON.stringify({erro: msg}), {status, headers: {'Content-Type': 'application/json'}});
const limpar = lista => (Array.isArray(lista) ? lista : []).slice(0, 250)
  .map(x => ({card: String(x?.card || '').slice(0, 150), quantity: Math.max(1, Math.min(99, parseInt(x?.quantity) || 1))}))
  .filter(x => x.card);

export default {
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname === '/api/combos') {
      try {
        // Teste rápido pelo navegador: /api/combos?teste=1
        if (req.method === 'GET' && u.searchParams.get('teste')) return await consultarCombos([], [{card: "Thassa's Oracle", quantity: 1}, {card: 'Demonic Consultation', quantity: 1}]);
        if (req.method !== 'POST') return erro(405, 'use POST');
        let corpo; try { corpo = await req.json(); } catch (e) { return erro(400, 'JSON inválido'); }
        return await consultarCombos(limpar(corpo.commanders), limpar(corpo.main));
      } catch (e) { return erro(502, 'Commander Spellbook indisponível: ' + (e.message || e)); }
    }
    return env.ASSETS.fetch(req);
  },
};
