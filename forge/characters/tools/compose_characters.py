"""Segunda etapa de build-characters.sh: corta a prancha 3×2 em poses e grava os quadros do avatar animado.

Entra a prancha, a máscara e os rostos que o detect-subjects.swift gravou; sai, em <ui/public/characters do Forge>/:
  <persona>-{idle,blinking,talking,thinking,celebrating}.webp  busto, 320×320
  <persona>-waving.webp                                        meio corpo, 320×400 (4:5)

Ordem das poses na prancha (conferida nas cinco de 28/11/2026): linha 1 = idle, blinking, talking; linha 2 = thinking,
celebrating, waving.

Contrato com ui/src/forge/Character.vue:
- As cinco poses do busto têm o MESMO enquadramento: mesma escala (a do idle) e a posição de cada uma alinhada à do idle
  pelo contorno da cabeça (cabelo e orelhas, acima da linha dos olhos), por busca de deslocamento na máscara. Assim a troca
  idle ↔ blinking ↔ talking não «pula», e o thinking e o celebrating (com a mão no queixo ou o polegar) caem no mesmo lugar.
  O detector de rosto sozinho variava até 13 px entre poses iguais (olhos fechados mudam a caixa do rosto).
- Busto: rosto com ~45% da altura do quadro (como o crop.swift de out/2026), e a arte encostada na borda de baixo, porque o
  círculo da interface reduz a arte a 88% presa embaixo; se o cabelo não couber em cima, o quadro abre.
- Aceno: a célula da prancha só tem até o peito, então o quadro 4:5 é o menor que contém a mão e a cabeça, com a arte
  terminando na borda de baixo (a interface dissolve os 22% de baixo).
- Bordas: a cor dos pixels semitransparentes vem de dentro do personagem (sangria), nunca do fundo, para não sobrar halo
  branco do xadrez pintado nem o brilho colorido que as pranchas com alfa trazem embaixo do recorte.

Uso (dentro do contêiner, ver build-characters.sh):
  python compose_characters.py <prancha.png> <máscara.png> <rostos.json> <persona> <pasta de saída>
"""

import json
import sys

import numpy as np
from PIL import Image

POSES = ["idle", "blinking", "talking", "thinking", "celebrating", "waving"]
# BUST (env) muda o tamanho: 320 para a interface do Forge; 640 para os vídeos (o busto em destaque no 4K).
BUST = int(__import__("os").environ.get("BUST", "320"))
WAVING = (BUST, BUST * 5 // 4)
FACE_FRACTION = 0.45  # altura do rosto ÷ altura do quadro do busto
SEARCH = 28  # deslocamento máximo, em pixels da prancha, procurado no alinhamento das poses


def load(sheet_path, mask_path, real_alpha):
    rgb = np.asarray(Image.open(sheet_path).convert("RGB")).astype(np.float32)
    mask = np.asarray(Image.open(mask_path).convert("L")).astype(np.float32) / 255
    if real_alpha:
        # Pranchas com alfa: o personagem vem com ~252 (nunca 255) e o fundo com um véu de 1 a ~30; esticar e cortar.
        alpha = np.clip((mask - 24 / 255) / ((250 - 24) / 255), 0, 1)
    else:
        # Máscara do Vision: borda macia; um leve aperto tira o resto do xadrez sem comer o cabelo.
        alpha = np.clip((mask - 0.12) / 0.80, 0, 1)
    return rgb, alpha


def bleed(rgb, alpha):
    """Cor das bordas semitransparentes tirada só de pixels firmes do personagem (sem fundo misturado)."""
    solid = (alpha >= 0.97).astype(np.float32)
    out = rgb.copy()
    todo = alpha < 0.97
    for radius in (2, 4, 8, 16):
        num = np.stack([_blur(rgb[..., c] * solid, radius) for c in range(3)], axis=-1)
        den = _blur(solid, radius)[..., None]
        ok = todo & (den[..., 0] > 1e-3)
        out[ok] = num[ok] / den[ok]
        todo &= ~ok
    return out


def _blur(channel, radius):
    """Desfoque quase gaussiano (três passadas de caixa, por somas acumuladas), em ponto flutuante."""
    out = channel.astype(np.float32)
    for _ in range(3):
        for axis in (0, 1):
            out = _box(out, radius, axis)
    return out


def _box(array, radius, axis):
    padded = np.pad(array, [(radius + 1, radius) if a == axis else (0, 0) for a in range(2)], mode="edge")
    total = np.cumsum(padded, axis=axis, dtype=np.float64)
    n = array.shape[axis]
    upper = np.take(total, np.arange(2 * radius + 1, 2 * radius + 1 + n), axis=axis)
    lower = np.take(total, np.arange(0, n), axis=axis)
    return ((upper - lower) / (2 * radius + 1)).astype(np.float32)


def cells(array, rows=2, cols=3):
    h, w = array.shape[:2]
    ch, cw = h // rows, w // cols
    return [array[(i // cols) * ch:(i // cols + 1) * ch, (i % cols) * cw:(i % cols + 1) * cw] for i in range(rows * cols)]


def shift_to(reference, moving, rows):
    """(dx, dy) que leva `moving` a coincidir com `reference` nas linhas `rows` (contorno da cabeça)."""
    ref = reference[rows]
    best, best_err = (0, 0), None
    pad = SEARCH
    padded = np.pad(moving, pad)
    h, w = moving.shape
    for dy in range(-SEARCH, SEARCH + 1):
        for dx in range(-SEARCH, SEARCH + 1):
            window = padded[pad + dy:pad + dy + h, pad + dx:pad + dx + w][rows]
            err = float(np.abs(window - ref).mean())
            if best_err is None or err < best_err:
                best, best_err = (dx, dy), err
    return best, best_err


def bbox(alpha, threshold=0.5):
    ys, xs = np.nonzero(alpha >= threshold)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def frame(rgb, alpha, box, size):
    """Recorta a caixa (x0, y0, x1, y1), com transparência fora da célula, e reduz em alfa pré-multiplicado."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    h, w = alpha.shape
    rgba = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.float32)
    sx0, sy0, sx1, sy1 = max(x0, 0), max(y0, 0), min(x1, w), min(y1, h)
    rgba[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0, :3] = rgb[sy0:sy1, sx0:sx1] * alpha[sy0:sy1, sx0:sx1, None]
    rgba[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0, 3] = alpha[sy0:sy1, sx0:sx1] * 255
    premultiplied = Image.frombytes("RGBa", (rgba.shape[1], rgba.shape[0]), np.clip(rgba, 0, 255).round().astype(np.uint8).tobytes())
    return premultiplied.resize(size, Image.LANCZOS).convert("RGBA")


def main(sheet_path, mask_path, faces_path, persona, out_dir):
    info = json.load(open(faces_path))
    faces = info["faces"]
    rgb, alpha = load(sheet_path, mask_path, info["real_alpha"])
    rgb = bleed(rgb, alpha)
    rgb_cells, alpha_cells = cells(rgb), cells(alpha)
    cell_h, cell_w = alpha_cells[0].shape
    # Pé do personagem em cada célula: a última linha com o corpo de verdade. A faixa de fundo entre as linhas da
    # prancha (xadrez pintado que o Vision às vezes leva junto) é apagada, e o quadro termina ali.
    feet = []
    for a in alpha_cells:
        coverage = (a >= 0.5).sum(axis=1)
        last = int(np.nonzero(coverage >= 0.25 * coverage.max())[0].max()) + 1
        a[last:] = 0
        feet.append(last)
    report = []

    # Busto: alinhamento de cada pose ao idle pelo contorno da cabeça (acima da linha dos olhos do idle).
    idle = faces[0]
    eyes = int(idle["cy"] - 0.12 * idle["h"])
    rows = slice(0, max(eyes, 1))
    shifts = [(0, 0)]
    for i in range(1, 5):
        (dx, dy), err = shift_to(alpha_cells[0], alpha_cells[i], rows)
        # moving[y + dy, x + dx] coincide com idle[y, x]: o conteúdo da pose está (dx, dy) adiante do idle.
        shifts.append((dx, dy))
        report.append(f"{POSES[i]}: desloca {dx:+d},{dy:+d} px (erro {err:.3f})")
        if abs(dx) == SEARCH or abs(dy) == SEARCH:
            raise SystemExit(f"{persona}/{POSES[i]}: alinhamento no limite da busca; confira a prancha")

    size = idle["h"] / FACE_FRACTION
    hair_top = bbox(alpha_cells[0])[1]
    bottom = min(feet[i] - shifts[i][1] for i in range(5)) - 1
    if bottom - size > hair_top - 0.03 * size:  # o cabelo não cabe em cima: abre o quadro
        size = (bottom - hair_top) / 0.97
    box = (idle["cx"] - size / 2, bottom - size, idle["cx"] + size / 2, bottom)
    face_at = (idle["cy"] - box[1]) / size
    report.insert(0, f"busto: quadro {size:.0f} px da prancha, rosto {idle['h'] / size:.0%} da altura, centro a {face_at:.0%} do topo")
    for i in range(5):
        dx, dy = shifts[i]
        moved = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
        frame(rgb_cells[i], alpha_cells[i], moved, (BUST, BUST)).save(
            f"{out_dir}/{persona}-{POSES[i]}.webp", quality=86, method=6)

    # Aceno: menor quadro 4:5 que contém a mão e a cabeça, com a arte terminando na borda de baixo.
    x0, y0, x1, _ = bbox(alpha_cells[5])
    width = max((x1 - x0) * 1.06, (feet[5] - y0) * 1.06 * 0.8)
    height = width / 0.8
    cx = (x0 + x1) / 2
    wave_box = (cx - width / 2, feet[5] - 1 - height, cx + width / 2, feet[5] - 1)
    frame(rgb_cells[5], alpha_cells[5], wave_box, WAVING).save(f"{out_dir}/{persona}-waving.webp", quality=86, method=6)
    report.append(f"waving: quadro {width:.0f}×{height:.0f}, rosto {faces[5]['h'] / height:.0%} da altura")
    print(f"{persona}: " + "; ".join(report))


if __name__ == "__main__":
    if len(sys.argv) != 6:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
