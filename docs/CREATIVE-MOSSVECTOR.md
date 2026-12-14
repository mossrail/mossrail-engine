# MossVector técnico

`python tools/mossrail_creative_vector.py --input fixtures/studio-grade/mossvector/technical-plan.json --zip > vetor.zip` devolve SVG, PNG antialias e recibo geométrico. Use `--svg-input` para ler o subconjunto emitido e `--edit` com um JSON de operações `{path, subpath, segment, control, at:[x,y]}` para editar nós/handles. Âncoras compartilhadas mantêm continuidade; o documento original não é alterado.

Curvas Bézier são subdivididas até uma tolerância local. Winding não-zero/par-ímpar é avaliado sobre faces resultantes da intersecção; GEOS fornece operações booleanas, offsets e tesselação restrita. A soma das áreas dos triângulos é conferida contra a área original. O raster tem supersampling 4× e gradientes de duas cores; texto técnico usa tangente do caminho e fonte local padrão. O intercâmbio SVG aceita apenas paths, gradientes locais e textPath local desses contratos; não aceita scripts, referências remotas, SVG arbitrário, todos os comandos arcos ou shaping tipográfico completo.

O teste `python tests/acceptance_creative_vector.py` verifica um buraco de winding, um polígono auto-intersectante, área booleana, offset, controle Bézier, sete glifos em caminho e reimportação com a mesma prévia. Esses vetores são ferramentas técnicas de produção, não substitutos da arte inicial gerada.
