# 05 · Pipeline de pixel art

1. Registre origem, permissão e SHA-256 do original.
2. Gere a arte inicial numa ferramenta de imagem. Uma prancha com rótulos não é um spritesheet pronto.
3. Valide a grade nativa, extraia os quadros e revise pivôs, durações e eventos.
4. Compare o resultado dentro da cena e corrija por máscara, mantendo o original.

Na raiz do pacote, numa venv com NumPy, SciPy, Pillow e cryptography:

~~~sh
python3 tests/acceptance_art_spritesheet.py --evidence /tmp/mossrail-spritesheet.json
python3 tests/acceptance_art_region_patch.py --evidence /tmp/mossrail-patch.json
~~~

[Voltar aos tutoriais](README.md#tutoriais)
