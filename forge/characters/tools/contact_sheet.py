"""Prancha de conferência dos avatares (build-characters.sh): uma linha por persona, para olhar antes de usar.

Em cada linha: as seis poses sobre fundo claro; as seis sobre fundo escuro (halo branco ou xadrez aparece aqui); duas
sobreposições de alinhamento (máscara do idle no vermelho, das outras no verde e no azul: branco = coincide, franja
colorida = a troca vai «pular»); o cabelo ampliado 3× no escuro; e o avatar como o Character.vue o mostra no círculo
(arte a 88%, presa embaixo).

Uso: python contact_sheet.py <pasta dos .webp> <saída.png> <persona> [persona ...]
"""

import sys

from PIL import Image, ImageDraw, ImageFont

POSES = ["idle", "blinking", "talking", "thinking", "celebrating", "waving"]
TILE = 150
ROW = 200
LIGHT, DARK = (244, 244, 245), (24, 24, 27)
# Fundo do círculo de cada persona, como em Character.vue (BACKGROUND); persona sem cor usa cinza.
CIRCLE = {
    "melissa": ((239, 231, 255), (196, 176, 251)),
    "matheus": ((224, 240, 251), (159, 208, 240)),
    "theo": ((255, 243, 230), (254, 215, 170)),
    "hannah": ((253, 242, 248), (251, 207, 232)),
    "amanda": ((240, 247, 240), (197, 223, 198)),
}


def tile(img, background, height=None):
    height = height or (ROW - 20 if img.height > img.width else TILE)
    w = round(img.width * height / img.height)
    canvas = Image.new("RGB", (TILE, ROW - 20), background)
    small = img.resize((w, height), Image.LANCZOS)
    canvas.paste(small, ((TILE - w) // 2, ROW - 20 - height), small)
    return canvas


def overlay(images):
    channels = [im.getchannel("A") for im in images]
    return Image.merge("RGB", channels).resize((TILE, TILE), Image.LANCZOS)


def zoom(img):
    crop = img.crop((40, 10, 140, 110)).resize((TILE, TILE), Image.NEAREST)
    canvas = Image.new("RGB", crop.size, DARK)
    canvas.paste(crop, (0, 0), crop)
    return canvas


def circle(img, persona):
    top, bottom = CIRCLE.get(persona, ((230, 230, 230), (200, 200, 200)))
    size = TILE
    gradient = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(gradient)
    for y in range(size):
        t = y / (size - 1)
        draw.line([(0, y), (size, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    art = img.resize((round(size * 0.88),) * 2, Image.LANCZOS)
    gradient.paste(art, ((size - art.width) // 2, size - art.height), art)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGB", (size, size), LIGHT)
    out.paste(gradient, (0, 0), mask)
    return out


def main(folder, output, *personas):
    columns = 6 + 6 + 2 + 1 + 1
    sheet = Image.new("RGB", (columns * (TILE + 6) + 6, len(personas) * ROW + 30), (200, 200, 205))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=13)
    labels = ["claro: " + " · ".join(POSES), "escuro: " + " · ".join(POSES), "idle x blinking x talking", "idle x thinking x celeb.",
              "cabelo 3x", "no avatar"]
    starts = [0, 6, 12, 13, 14, 15]
    for label, col in zip(labels, starts):
        draw.text((6 + col * (TILE + 6), 8), label, fill=(20, 20, 20), font=font)
    for r, persona in enumerate(personas):
        frames = {p: Image.open(f"{folder}/{persona}-{p}.webp").convert("RGBA") for p in POSES}
        tiles = [tile(frames[p], LIGHT) for p in POSES] + [tile(frames[p], DARK) for p in POSES]
        tiles += [overlay([frames["idle"], frames["blinking"], frames["talking"]]),
                  overlay([frames["idle"], frames["thinking"], frames["celebrating"]]),
                  zoom(frames["idle"]), circle(frames["idle"], persona)]
        y = 30 + r * ROW
        for c, t in enumerate(tiles):
            sheet.paste(t, (6 + c * (TILE + 6), y))
        draw.text((8, y + ROW - 18), persona, fill=(20, 20, 20), font=font)
    sheet.save(output)
    print(f"conferência: {output}")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
