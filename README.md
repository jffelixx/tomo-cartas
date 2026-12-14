# Tomo · base de imagens das cartas

Base de "impressões digitais" (perceptual hash) das imagens de todas as cartas de Magic: The Gathering, usada pelo scanner do app Tomo para reconhecer cartas pela câmera.

- `scripts/gerar_base.py` baixa a lista de cartas e as imagens pequenas do [Scryfall](https://scryfall.com), calcula as impressões digitais e grava `dados/base.bin`.
- O processo roda sozinho toda segunda-feira (aba **Actions**) e também pode ser iniciado à mão com **Run workflow**.
- É incremental: só calcula cartas novas.

Formato de `dados/base.bin`: registros de 32 bytes — id do Scryfall (16 bytes, UUID) + hash da carta inteira (8 bytes) + hash da arte (8 bytes).

Dados e imagens das cartas: Scryfall. Magic: The Gathering é marca da Wizards of the Coast; este projeto não é oficial nem afiliado.
