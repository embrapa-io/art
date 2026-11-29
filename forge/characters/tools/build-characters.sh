#!/usr/bin/env bash
# Gera os quadros dos avatares animados das analistas (ui/public/characters/<persona>-<pose>.webp) a partir das pranchas
# 3×2 de poses feitas pelo Camilo (linha 1: idle, blinking, talking; linha 2: thinking, celebrating, waving).
#
# Duas etapas, sem instalar nada no Mac:
#   1. detect-subjects.swift (Vision do macOS): máscara do personagem e rosto de cada célula. Prancha com o xadrez
#      pintado (sem canal alfa) tem o fundo tirado pelo Vision; prancha com alfa de verdade usa o próprio alfa.
#   2. compose_characters.py (Docker, python:3.12-slim com Pillow e NumPy fixados): alinha as poses, recorta, limpa as
#      bordas e grava os .webp; contact_sheet.py monta a prancha de conferência (fundo claro e escuro, sobreposição
#      idle × blinking × talking e o avatar como a interface o mostra).
#
# Uso (de qualquer pasta), com as pranchas de art/forge/characters/sheets/<persona>.png:
#   forge/characters/tools/build-characters.sh <ui/public/characters do Forge> [persona ...]
#   forge/characters/tools/build-characters.sh ~/Projects/embrapa.io/forge/ui/public/characters              # todas
#   forge/characters/tools/build-characters.sh ~/Projects/embrapa.io/forge/ui/public/characters theo hannah  # só essas
# Quadros maiores (vídeos): BUST=640 forge/characters/tools/build-characters.sh <pasta> (padrão 320, o da interface).
# A conferência vai para art/forge/characters/contact-sheet.png; abra e olhe antes de commitar os quadros no Forge.
set -euo pipefail

ART="$(cd "$(dirname "$0")" && pwd)"
SHEETS="$(cd "$ART/../sheets" && pwd)"
OUT="${1:?uso: build-characters.sh <ui/public/characters do Forge> [persona ...]}"
OUT="$(cd "$OUT" && pwd)"
shift
IMAGE="python:3.12-slim"
PIP="pillow==11.3.0 numpy==2.3.3"

if [ $# -eq 0 ]; then
  set -- $(cd "$SHEETS" && ls *.png | sed 's/\.png$//' | tr 'A-Z' 'a-z')
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

PERSONAS=()
for persona in "$@"; do
  [[ "$persona" =~ ^[a-z]+$ ]] || { echo "persona inválida: $persona (só letras minúsculas)" >&2; exit 1; }
  title="$(printf '%s' "$persona" | awk '{ print toupper(substr($0, 1, 1)) substr($0, 2) }')"
  sheet="$SHEETS/$title.png"
  [ -f "$sheet" ] || sheet="$SHEETS/$persona.png"
  [ -f "$sheet" ] || { echo "prancha não encontrada: $SHEETS/$title.png" >&2; exit 1; }
  cp "$sheet" "$WORK/$persona.png"
  swift "$ART/detect-subjects.swift" "$WORK/$persona.png" "$persona" "$WORK"
  PERSONAS+=("$persona")
done

docker run --rm -e BUST="${BUST:-320}" -v "$ART:/art:ro" -v "$WORK:/work" -v "$OUT:/out" -v "$ART/..:/characters" "$IMAGE" sh -euc "
  pip install -q --root-user-action=ignore --disable-pip-version-check $PIP
  for p in ${PERSONAS[*]}; do
    python /art/compose_characters.py /work/\$p.png /work/\$p-mask.png /work/\$p-faces.json \$p /out
  done
  python /art/contact_sheet.py /out /characters/contact-sheet.png ${PERSONAS[*]}
"
echo "Conferência: $(cd "$ART/.." && pwd)/contact-sheet.png"
