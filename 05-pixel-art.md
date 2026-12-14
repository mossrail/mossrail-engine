# 05 · Pipeline de pixel art

1. Registre o ativo original, sua origem, permissão e SHA-256.
2. Gere a arte inicial numa ferramenta de imagem. Rótulos e UI de uma prancha conceitual não são frames do jogo.
3. Reconstrua e verifique grade nativa. Use nearest-neighbor apenas para visualizar em escala inteira.
4. Separe sprites, pivôs, durações e eventos. Preserve alpha e regiões já aprovadas.
5. Compare na cena real, com fundos e posições diferentes. Faça patches por máscara, nunca sobre o original.

Exercício independente (numa venv com NumPy, SciPy, Pillow e cryptography):

```sh
python3 tests/acceptance_art_spritesheet.py --evidence /tmp/mossrail-spritesheet.json
python3 tests/acceptance_art_region_patch.py --evidence /tmp/mossrail-patch.json
```

Leia [grade](../MOSS-ART-GRID.md), [cor e paleta](../MOSS-ART-COLOR.md), [sprites e transições](../MOSS-ART-TEMPORAL.md) e [procedência](../MOSS-ART-GOVERNANCE.md).
