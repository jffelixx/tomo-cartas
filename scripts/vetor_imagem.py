"""Vetor de aparência da carta (formato 2), usado pelo scanner do Tomo.

Tudo é calculado "à mão" (sem OpenCV nem filtros do Pillow) para que o app,
em JavaScript, faça exatamente a mesma conta. Se mudar algo aqui, mude igual
no app (index.html, função vetorCarta) e aumente VERSAO_VETOR.

O vetor junta:
  - cores da arte (16×12, espaço Lab, normalizado)        576 valores
  - tons de cinza da arte (16×12, normalizado)            192 valores
  - cores da carta inteira (9×12, Lab, normalizado) × 0,7  324 valores
Depois é comprimido por PCA para 96 números (int8).
"""
from functools import lru_cache

import numpy as np

VERSAO_VETOR = 2
LARG, ALT = 146, 204                 # tamanho da imagem "small" do Scryfall
ARTE_PX = (11, 22, 134, 114)         # região da arte nesse tamanho: x0, y0, x1, y1
PESO_CARTA = 0.7
DIMS = 96


def reduzir(px: np.ndarray, tw: int, th: int) -> np.ndarray:
    """Redução por média de áreas (cada pixel novo = média ponderada dos que ele cobre)."""
    sh, sw = px.shape[:2]
    wy, wx = _pesos(sh, th), _pesos(sw, tw)
    if px.ndim == 2:
        return wy @ px @ wx.T
    return np.stack([wy @ px[:, :, c] @ wx.T for c in range(px.shape[2])], axis=2)


@lru_cache(maxsize=64)
def _pesos(n_src: int, n_dst: int) -> np.ndarray:
    if True:
        m = np.zeros((n_dst, n_src), dtype=np.float64)
        esc = n_src / n_dst
        for d in range(n_dst):
            a, b = d * esc, (d + 1) * esc
            for s in range(int(np.floor(a)), min(n_src, int(np.ceil(b)))):
                m[d, s] = max(0.0, min(b, s + 1) - max(a, s))
            m[d] /= m[d].sum()
        return m


def lab(rgb: np.ndarray) -> np.ndarray:
    """RGB (0–1, sRGB) → Lab (D65)."""
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    x = (0.412453 * r + 0.357580 * g + 0.180423 * b) / 0.950456
    y = 0.212671 * r + 0.715160 * g + 0.072169 * b
    z = (0.019334 * r + 0.119193 * g + 0.950227 * b) / 1.088754
    f = lambda t: np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16 / 116)
    fx, fy, fz = f(x), f(y), f(z)
    L = np.where(y > 0.008856, 116 * fy - 16, 903.3 * y)
    return np.stack([L, 500 * (fx - fy), 200 * (fy - fz)], axis=-1)


def _norm_lab(rgb_pequeno: np.ndarray) -> np.ndarray:
    v = lab(rgb_pequeno).reshape(-1, 3)
    v = (v - v.mean(0)) / (v.std(0) + 1e-6)
    v = v.flatten()
    return v / np.linalg.norm(v)


def _norm_cinza(g: np.ndarray) -> np.ndarray:
    v = g.flatten()
    v = (v - v.mean()) / (v.std() + 1e-6)
    return v / np.linalg.norm(v)


def vetor_de_pixels(px: np.ndarray) -> np.ndarray:
    """px: matriz ALT×LARG×3 com valores 0–255 (a carta já no tamanho 146×204)."""
    px = px.astype(np.float64) / 255
    x0, y0, x1, y1 = ARTE_PX
    arte = px[y0:y1, x0:x1]
    cinza = 0.299 * arte[..., 0] + 0.587 * arte[..., 1] + 0.114 * arte[..., 2]
    return np.concatenate([
        _norm_lab(reduzir(arte, 16, 12)),
        _norm_cinza(reduzir(cinza, 16, 12)),
        PESO_CARTA * _norm_lab(reduzir(px, 9, 12)),
    ]).astype(np.float32)


def vetor(img) -> np.ndarray:
    """img: imagem do Pillow. Reduz para 146×204 e calcula o vetor."""
    from PIL import Image
    im = img.convert("RGB")
    if im.size != (LARG, ALT):
        im = Image.fromarray(reduzir(np.asarray(im, dtype=np.float64), LARG, ALT).round().clip(0, 255).astype(np.uint8))
    return vetor_de_pixels(np.asarray(im))
