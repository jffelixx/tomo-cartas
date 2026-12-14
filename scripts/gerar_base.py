"""Gera a base de impressões digitais de todas as cartas do Scryfall.

Saída em dados/:
  base.bin  — um registro de 32 bytes por impressão:
              16 bytes do id do Scryfall (UUID) + 8 bytes hash da carta + 8 bytes hash da arte
  meta.json — data, quantidade de cartas, versão do formato

É incremental: cartas que já estão na base não são baixadas de novo.
"""
import io
import json
import struct
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import ijson
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from impressao_digital import VERSAO_FORMATO, digitais  # noqa: E402

PASTA = Path(__file__).resolve().parent.parent / "dados"
BASE = PASTA / "base.bin"
META = PASTA / "meta.json"
REG = struct.Struct(">16sQQ")  # id, hash carta, hash arte

CABECALHOS = {"User-Agent": "TomoColecao/1.0 (github.com/jffelixx/tomo-cartas)", "Accept": "application/json"}
LAYOUTS_FORA = {"art_series", "token", "double_faced_token", "emblem"}
TRABALHADORES = 16


def ler_base_atual() -> dict[str, tuple[int, int]]:
    if not BASE.exists() or not META.exists():
        return {}
    try:
        if json.loads(META.read_text()).get("formato") != VERSAO_FORMATO:
            print("Formato mudou: recalculando tudo.")
            return {}
    except Exception:
        return {}
    dados = BASE.read_bytes()
    atual = {}
    for i in range(0, len(dados) - REG.size + 1, REG.size):
        b, h1, h2 = REG.unpack_from(dados, i)
        atual[str(uuid.UUID(bytes=b))] = (h1, h2)
    return atual


def url_imagem(c: dict) -> str | None:
    if c.get("image_status") in ("missing", "placeholder"):
        return None
    if c.get("image_uris"):
        return c["image_uris"].get("small")
    faces = c.get("card_faces") or []
    if faces and faces[0].get("image_uris"):
        return faces[0]["image_uris"].get("small")
    return None


def _achar_link(obj) -> str | None:
    """Procura, em qualquer campo, um link para o arquivo .json (ou .json.gz)."""
    if isinstance(obj, str):
        base = obj.split("?")[0].lower()
        return obj if obj.startswith("http") and (base.endswith(".json") or base.endswith(".json.gz") or base.endswith(".gz")) else None
    if isinstance(obj, dict):
        for k in ("download_uri", "download_url", "uri"):
            if k in obj:
                achado = _achar_link(obj[k])
                if achado:
                    return achado
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            achado = _achar_link(v)
            if achado:
                return achado
    return None


def cartas_do_scryfall():
    lista = requests.get("https://api.scryfall.com/bulk-data", headers=CABECALHOS, timeout=60).json()
    itens = lista.get("data", lista if isinstance(lista, list) else [])
    alvo = next((b for b in itens if b.get("type") == "default_cards"), None)
    uri = _achar_link(alvo) if alvo else None
    if not uri:
        print("Não encontrei o link do arquivo default_cards. Resposta recebida:")
        print(json.dumps(alvo or lista, indent=2)[:3000])
        raise SystemExit(1)
    print("Baixando lista de cartas:", uri)
    with requests.get(uri, headers=CABECALHOS, stream=True, timeout=600) as r:
        r.raise_for_status()
        r.raw.decode_content = True
        fonte = r.raw
        nome = uri.split("?")[0].lower()
        if nome.endswith(".gz"):
            import gzip
            fonte = gzip.GzipFile(fileobj=r.raw)
            nome = nome[:-3]
        if nome.endswith(".jsonl"):
            # JSON Lines: uma carta por linha
            cartas = (json.loads(linha) for linha in io.TextIOWrapper(fonte, encoding="utf-8") if linha.strip())
        else:
            cartas = ijson.items(fonte, "item")
        for c in cartas:
            if c.get("digital") or c.get("layout") in LAYOUTS_FORA or "paper" not in (c.get("games") or []):
                continue
            url = url_imagem(c)
            if url:
                yield c["id"], url


def calcular(sessao: requests.Session, cid: str, url: str):
    for tentativa in range(3):
        try:
            r = sessao.get(url, timeout=30)
            if r.status_code == 200:
                return cid, digitais(Image.open(io.BytesIO(r.content)))
        except Exception:
            pass
        time.sleep(1 + tentativa * 2)
    return cid, None


def main():
    PASTA.mkdir(exist_ok=True)
    atual = ler_base_atual()
    print(f"Base atual: {len(atual)} cartas")
    cartas = list(cartas_do_scryfall())
    ids_validos = {cid for cid, _ in cartas}
    novas = [(cid, url) for cid, url in cartas if cid not in atual]
    print(f"Cartas no Scryfall: {len(cartas)} · novas para calcular: {len(novas)}")

    base = {cid: h for cid, h in atual.items() if cid in ids_validos}
    sessao = requests.Session()
    sessao.headers.update({"User-Agent": CABECALHOS["User-Agent"]})
    falhas = 0
    with ThreadPoolExecutor(TRABALHADORES) as ex:
        futuros = [ex.submit(calcular, sessao, cid, url) for cid, url in novas]
        for n, f in enumerate(as_completed(futuros), 1):
            cid, h = f.result()
            if h:
                base[cid] = h
            else:
                falhas += 1
            if n % 2000 == 0:
                print(f"  {n}/{len(novas)} calculadas ({falhas} falhas)")

    with BASE.open("wb") as f:
        for cid in sorted(base):
            h1, h2 = base[cid]
            f.write(REG.pack(uuid.UUID(cid).bytes, h1, h2))
    META.write_text(json.dumps({
        "formato": VERSAO_FORMATO,
        "cartas": len(base),
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "registro_bytes": REG.size,
    }, indent=2))
    print(f"Pronto: {len(base)} cartas na base ({falhas} imagens falharam e serão tentadas na próxima execução).")


if __name__ == "__main__":
    main()
