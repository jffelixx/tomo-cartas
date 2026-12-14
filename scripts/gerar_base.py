"""Gera as bases de reconhecimento de imagem do Tomo a partir do Scryfall.

Saída em dados/:
  base2.bin — um registro de 112 bytes por impressão:
              16 bytes do id do Scryfall (UUID) + 96 bytes do vetor de aparência (int8, após PCA)
  pca2.bin  — float32 big-endian: média (1092) + matriz de projeção (96 × 1092) + escala (1)
  meta.json — data, quantidade de cartas, formato

O vetor de aparência está em scripts/vetor_imagem.py (o app faz a mesma conta).
Recalcula tudo a cada execução (leva poucos minutos no GitHub Actions).
"""
import io
import json
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import ijson
import numpy as np
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from vetor_imagem import DIMS, VERSAO_VETOR, vetor  # noqa: E402

PASTA = Path(__file__).resolve().parent.parent / "dados"
CABECALHOS = {"User-Agent": "TomoColecao/1.0 (github.com/jffelixx/tomo-cartas)", "Accept": "application/json"}
LAYOUTS_FORA = {"art_series", "token", "double_faced_token", "emblem"}
# Tipos de coleção que não são cartas de jogo comuns (lembranças, minijogos etc.)
TIPOS_FORA = {"memorabilia", "minigame", "token", "vanguard", "alchemy", "treasure_chest"}
COLECOES_FORA = {"unk"}          # "Unknown Event": cartas de teste de eventos
DESVIO_MINIMO = 0.06             # imagens quase uniformes (ex.: todas pretas) confundem o reconhecimento
TRABALHADORES = 24
AMOSTRA_PCA = 25000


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
    """Procura, em qualquer campo, um link para o arquivo de cartas (.json, .jsonl, .gz)."""
    if isinstance(obj, str):
        base = obj.split("?")[0].lower()
        return obj if obj.startswith("http") and base.endswith((".json", ".jsonl", ".gz")) else None
    if isinstance(obj, dict):
        for k in ("download_uri", "download_url", "uri"):
            if k in obj and (achado := _achar_link(obj[k])):
                return achado
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            if achado := _achar_link(v):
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
        fonte, nome = r.raw, uri.split("?")[0].lower()
        if nome.endswith(".gz"):
            import gzip
            fonte, nome = gzip.GzipFile(fileobj=r.raw), nome[:-3]
        if nome.endswith(".jsonl"):
            cartas = (json.loads(linha) for linha in io.TextIOWrapper(fonte, encoding="utf-8") if linha.strip())
        else:
            cartas = ijson.items(fonte, "item")
        for c in cartas:
            if (c.get("digital") or c.get("layout") in LAYOUTS_FORA or "paper" not in (c.get("games") or [])
                    or c.get("set_type") in TIPOS_FORA or c.get("set") in COLECOES_FORA
                    or "playtest" in (c.get("promo_types") or [])):
                continue
            url = url_imagem(c)
            if url:
                yield c["id"], url, c.get("name", ""), c.get("set", ""), c.get("collector_number", "")


def calcular(sessao: requests.Session, cid: str, url: str):
    for tentativa in range(3):
        try:
            r = sessao.get(url, timeout=30)
            if r.status_code == 200:
                im = Image.open(io.BytesIO(r.content)).convert("RGB")
                cinza = np.asarray(im.convert("L"), dtype=np.float32) / 255
                h, w = cinza.shape
                if cinza[int(h * .11):int(h * .56), int(w * .08):int(w * .92)].std() < DESVIO_MINIMO:
                    return cid, "uniforme"
                return cid, vetor(im)
        except Exception:
            pass
        time.sleep(1 + tentativa * 2)
    return cid, None


def main():
    PASTA.mkdir(exist_ok=True)
    cartas = list(cartas_do_scryfall())
    info = {cid: (nome, colecao, numero) for cid, _, nome, colecao, numero in cartas}
    print(f"Cartas no Scryfall: {len(cartas)}")
    sessao = requests.Session()
    sessao.headers.update({"User-Agent": CABECALHOS["User-Agent"]})
    ids, vetores, falhas, uniformes = [], [], 0, 0
    with ThreadPoolExecutor(TRABALHADORES) as ex:
        for n, (cid, v) in enumerate(ex.map(lambda x: calcular(sessao, x[0], x[1]), cartas), 1):
            if v is None:
                falhas += 1
            elif isinstance(v, str):
                uniformes += 1
            else:
                ids.append(cid)
                vetores.append(v)
            if n % 5000 == 0:
                print(f"  {n}/{len(cartas)} calculadas ({falhas} falhas)", flush=True)

    X = np.stack(vetores).astype(np.float32)
    media = X.mean(0)
    amostra = np.random.RandomState(0).choice(len(X), min(AMOSTRA_PCA, len(X)), replace=False)
    _, _, vt = np.linalg.svd(X[amostra] - media, full_matrices=False)
    P = vt[:DIMS].astype(np.float32)
    Z = (X - media) @ P.T
    Z /= np.linalg.norm(Z, axis=1, keepdims=True)
    escala = np.float32(127 / np.abs(Z).max())
    Zq = np.round(Z * escala).clip(-127, 127).astype(np.int8)

    ordem = np.argsort(ids)
    with (PASTA / "base2.bin").open("wb") as f:
        for i in ordem:
            f.write(uuid.UUID(ids[i]).bytes)
            f.write(Zq[i].tobytes())
    with (PASTA / "pca2.bin").open("wb") as f:
        f.write(media.astype(">f4").tobytes())
        f.write(P.astype(">f4").tobytes())
        f.write(np.array([escala], dtype=">f4").tobytes())
    # Índice com nome, coleção e número de cada registro (mesma ordem de base2.bin),
    # para o app decidir sem consultar a internet
    nomes, colecoes, linhas = {}, {}, []
    for i in ordem:
        nome, colecao, numero = info[ids[i]]
        linhas.append([nomes.setdefault(nome, len(nomes)), colecoes.setdefault(colecao, len(colecoes)), numero])
    (PASTA / "indice2.json").write_text(json.dumps({"nomes": list(nomes), "colecoes": list(colecoes), "cartas": linhas},
                                                   ensure_ascii=False, separators=(",", ":")))
    for velho in ("base.bin",):
        (PASTA / velho).unlink(missing_ok=True)
    (PASTA / "meta.json").write_text(json.dumps({
        "formato": VERSAO_VETOR,
        "cartas": len(ids),
        "dims": DIMS,
        "tamanho_vetor": int(X.shape[1]),
        "registro_bytes": 16 + DIMS,
        "gerado_em": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, indent=2))
    print(f"Pronto: {len(ids)} cartas ({falhas} imagens falharam, {uniformes} imagens quase uniformes descartadas).")


if __name__ == "__main__":
    main()
