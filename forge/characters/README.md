# Personagens do Forge

Arte dos analistas animados do Embrapa I/O Forge: Melissa, Matheus, Theo, Hannah e Amanda.

- `sheets/<persona>.png`: as pranchas originais, 1536×1024, numa grade 3×2. Linha 1: `idle`, `blinking`, `talking`. Linha 2: `thinking`, `celebrating`, `waving`. É a fonte de verdade de cada personagem (28/11/2026).
- `tools/`: gera os quadros que o Forge usa (`ui/public/characters/<persona>-<pose>.webp`), sem instalar nada no Mac. O Vision do macOS recorta, e o Docker alinha e converte:

  ```sh
  forge/characters/tools/build-characters.sh ~/Projects/embrapa.io/forge/ui/public/characters            # todas
  forge/characters/tools/build-characters.sh ~/Projects/embrapa.io/forge/ui/public/characters theo hannah # só essas
  ```

  Os quadros de busto saem em 320×320, e o de aceno (`waving`) em 320×400. Antes de commitar no Forge, confira `contact-sheet.png`:
  - as poses sobre fundo claro e escuro;
  - a sobreposição das máscaras;
  - o avatar como a interface mostra.
- `old/`: a arte e o recorte anteriores, de outubro de 2026, que saíram do `forge/ui/art`. Guardados só como histórico.
