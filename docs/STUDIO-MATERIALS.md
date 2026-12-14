# Materiais, texturas e superfícies (SG-84)

```sh
J=fixtures/studio-grade/material/ronda-night-materials.json
python tools/mossrail_studio_material.py --job "$J" --zip > /tmp/ronda-materiais.zip
python tests/acceptance_studio_material.py
```

O mesmo PNG do ImageGen fornece duas texturas autorais e o decalque
desgastado. O recorte original fica pinado e os canais da prévia viram
96×96. Uma faixa simétrica documentada corrige a emenda periódica sem
modificar os pixels internos da textura reamostrada. Um trim atlas
compacta as regiões com borda extrudada; o decalque usa transparência
e prova que os pixels fora da cobertura não mudaram.

O fluxo aceita albedo sRGB e interpreta canais de dados em espaço
linear. Um perfil ICC existente é convertido para sRGB; o PNG
ImageGen sem etiqueta é explicitamente tratado como sRGB. Para a
prévia de material, rugosidade/base metálica são autorais e a altura,
normal e oclusão são derivados heurísticos da luminância. Não são
medidas físicas de superfície. Roughness e metallic variam conforme o
desgaste; largura em metros define repetições e texels por metro. A
esfera responde ao modelo GGX com luz quente/fria e à versão estilizada;
é um render CPU de referência, sem reivindicar integração no renderer
final de gameplay.

A distribuição usa PNG no desktop, WebP sem perdas quando preserva os
bytes RGBA decodificados para web e tenta WebP com perdas só para albedo
Android. As duas texturas do teste excederam o orçamento de detalhes,
portanto o empacotador salvou versões exatas. Metadados e mapas de dados
são preservados, não reclassificados como cor. Essa é compressão de
distribuição, não GPU BC/ASTC.
