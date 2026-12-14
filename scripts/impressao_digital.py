"""Impressão digital (perceptual hash) das imagens de cartas.

O mesmo cálculo é feito no app (JavaScript), sobre a imagem da câmera.
Se mudar algo aqui, mude igual no app e aumente VERSAO_FORMATO.

Para cada carta guardamos dois hashes de 64 bits:
  - carta inteira (moldura, borda, cores gerais)
  - região da arte (o que mais diferencia uma carta da outra)
"""
import numpy as np
from PIL import Image

VERSAO_FORMATO = 1

# Região da arte numa carta de moldura comum (proporções da carta)
ARTE = (0.08, 0.11, 0.92, 0.56)  # x0, y0, x1, y1


def _matriz_dct(n: int) -> np.ndarray:
    """Matriz da DCT-II ortonormal n×n."""
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * i + 1) * k / (2 * n)) * np.sqrt(2 / n)
    m[0, :] = np.sqrt(1 / n)
    return m


_D = _matriz_dct(32)


def _cinza(img: Image.Image) -> Image.Image:
    # Mesmos pesos usados no app: 0,299 R + 0,587 G + 0,114 B
    return img.convert("RGB").convert("L")


def phash(img: Image.Image) -> int:
    """pHash de 64 bits: reduz a 32×32 em cinza, DCT, compara as 8×8 frequências
    mais baixas com a mediana delas (sem contar a componente contínua)."""
    a = np.asarray(_cinza(img).resize((32, 32), Image.BOX), dtype=np.float64)
    d = _D @ a @ _D.T
    baixas = d[:8, :8].flatten()
    mediana = np.median(baixas[1:])
    bits = baixas > mediana
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def recorte(img: Image.Image, caixa) -> Image.Image:
    w, h = img.size
    x0, y0, x1, y1 = caixa
    return img.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)))


def digitais(img: Image.Image) -> tuple[int, int]:
    """(hash da carta inteira, hash da arte)."""
    return phash(img), phash(recorte(img, ARTE))
