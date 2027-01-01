"""Gera a base de decks pré-construídos (precons) do Tomo.

Fonte principal: MTGJSON (licença MIT) — AllDeckFiles.zip, recompilado toda semana.
Fonte reserva: taw/magic-preconstructed-decks-data (decks_v2.json), de onde o MTGJSON tira os precons.

Saída (pasta dados/precons/):
  indice.json  — lista enxuta de todos os decks, para a busca no app
  <id>.json    — a lista de cada deck: comandante, principal e sideboard
Cada carta é [quantidade, coleção, número, foil (0/1), nome, scryfall_id ou ""].
"""
import io, json, os, re, shutil, sys, unicodedata, urllib.request, zipfile

SAIDA = os.path.join(os.path.dirname(__file__), '..', 'dados', 'precons')
UA = {'User-Agent': 'Tomo/1.0 (+https://tomo.jffelixx.workers.dev)', 'Accept': 'application/json;q=0.9,*/*;q=0.8'}
# tipos que não são produtos físicos (ou não são decks)
IGNORAR = {'MTGO Redemption', 'Arena Starter Deck', 'Shandalar Enemy Deck', 'MTGO Theme Deck', 'Arena Theme Deck', 'Arena Deck',
           'Planechase Deck', 'Archenemy Deck', 'Bundle Land Pack', 'Shandalar Player Deck', 'Pioneer Challenger Deck Tokens'}

def baixar(url, tempo=300):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=tempo) as r:
        return r.read()

def slug(txt):
    t = unicodedata.normalize('NFKD', txt).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '-', t).strip('-')[:70]

def carta_mtgjson(c):
    return [int(c.get('count', 1)), (c.get('setCode') or '').lower(), str(c.get('number') or ''), 1 if c.get('isFoil') else 0,
            c.get('name', ''), (c.get('identifiers') or {}).get('scryfallId', '')]

def carta_taw(c):
    return [int(c.get('count', 1)), (c.get('set_code') or '').lower(), str(c.get('number') or ''), 1 if c.get('foil') else 0, c.get('name', ''), '']

def de_mtgjson():
    z = zipfile.ZipFile(io.BytesIO(baixar('https://mtgjson.com/api/v5/AllDeckFiles.zip', 900)))
    decks = []
    for nome in z.namelist():
        if not nome.endswith('.json'): continue
        try: d = json.loads(z.read(nome)).get('data') or {}
        except Exception: continue
        if not d.get('name'): continue
        decks.append({'n': d['name'], 't': d.get('type', ''), 's': (d.get('code') or '').lower(), 'd': d.get('releaseDate') or '',
                      'cmd': [carta_mtgjson(c) for c in d.get('commander') or []],
                      'main': [carta_mtgjson(c) for c in d.get('mainBoard') or []],
                      'side': [carta_mtgjson(c) for c in d.get('sideBoard') or []]})
    return decks

def de_taw():
    dados = json.loads(baixar('https://raw.githubusercontent.com/taw/magic-preconstructed-decks-data/master/decks_v2.json'))
    return [{'n': d['name'], 't': d.get('type', ''), 's': (d.get('set_code') or '').lower(), 'sn': d.get('set_name', ''), 'd': d.get('release_date') or '',
             'cmd': [carta_taw(c) for c in d.get('commander') or []], 'main': [carta_taw(c) for c in d.get('cards') or []],
             'side': [carta_taw(c) for c in d.get('sideboard') or []]} for d in dados]

def nomes_colecoes():
    try:
        sets = json.loads(baixar('https://api.scryfall.com/sets', 60))['data']
        return {s['code']: s['name'] for s in sets}
    except Exception: return {}

def main():
    fonte = os.environ.get('FONTE', 'mtgjson')
    decks = []
    if fonte == 'mtgjson':
        try: decks = de_mtgjson(); print(f'MTGJSON: {len(decks)} decks')
        except Exception as e: print('MTGJSON falhou:', e)
    if len(decks) < 500:
        decks = de_taw(); fonte = 'taw'; print(f'Reserva (taw): {len(decks)} decks')
    nomes = nomes_colecoes()
    decks = [d for d in decks if d['t'] not in IGNORAR and (d['main'] or d['cmd'])]
    if os.path.isdir(SAIDA): shutil.rmtree(SAIDA)
    os.makedirs(SAIDA)
    indice, usados = [], set()
    for d in sorted(decks, key=lambda x: (x['d'], x['n']), reverse=True):
        base = slug(f"{d['s']}-{d['n']}") or 'deck'; i = base; k = 2
        while i in usados: i = f'{base}-{k}'; k += 1
        usados.add(i)
        sn = d.get('sn') or nomes.get(d['s'], d['s'].upper())
        q = sum(c[0] for c in d['cmd'] + d['main'])
        with open(os.path.join(SAIDA, i + '.json'), 'w', encoding='utf-8') as f:
            json.dump({'id': i, 'n': d['n'], 't': d['t'], 's': d['s'], 'sn': sn, 'd': d['d'], 'cmd': d['cmd'], 'main': d['main'], 'side': d['side']}, f, ensure_ascii=False, separators=(',', ':'))
        indice.append({'id': i, 'n': d['n'], 't': d['t'], 's': d['s'], 'sn': sn, 'd': d['d'], 'c': [c[4] for c in d['cmd']], 'q': q})
    with open(os.path.join(SAIDA, 'indice.json'), 'w', encoding='utf-8') as f:
        json.dump({'fonte': fonte, 'gerado': __import__('datetime').date.today().isoformat(), 'decks': indice}, f, ensure_ascii=False, separators=(',', ':'))
    print(f'{len(indice)} decks salvos (fonte: {fonte})')

if __name__ == '__main__':
    main()
