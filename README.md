# Tomo · base de imagens das cartas

Base de "vetores de aparência" das imagens de todas as cartas de Magic: The Gathering, usada pelo scanner do app Tomo para reconhecer cartas pela câmera.

- `scripts/vetor_imagem.py` calcula o vetor de aparência de uma carta (cores e tons da arte e da carta inteira). O app faz exatamente a mesma conta em JavaScript.
- `scripts/gerar_base.py` baixa a lista de cartas e as imagens pequenas do [Scryfall](https://scryfall.com), calcula os vetores, comprime por PCA para 96 números e grava a base em `dados/`.
- O processo roda sozinho toda segunda-feira (aba **Actions**) e também pode ser iniciado à mão com **Run workflow**.

Arquivos em `dados/`:
- `base2.bin`: registros de 112 bytes — id do Scryfall (16 bytes, UUID) + vetor (96 bytes, int8).
- `pca2.bin`: float32 big-endian — média (1092) + projeção (96 × 1092) + escala (1).
- `meta.json`: data de geração, quantidade de cartas e formato.

Dados e imagens das cartas: Scryfall. Magic: The Gathering é marca da Wizards of the Coast; este projeto não é oficial nem afiliado.
