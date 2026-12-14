# Direção de luz e composição (SG-88)

```sh
J=fixtures/studio-grade/light/arch-lighting.json
python tools/mossrail_studio_light.py --job "$J" --zip >/tmp/arch-lighting.zip
python tests/acceptance_studio_light.py
```

O plano fixa um assunto no mundo, autores de câmera e presets de clima
com horário, luz principal/preenchimento, cor, exposição e contraste.
Cada vista chama duas passagens nativas deferred em Mesa/EGL e compara
a cobertura antes de mesclar HDR. O Kelvin é uma aproximação RGB,
não uma simulação espectral. A névoa homogênea é integrada no raio
com corte no buffer de profundidade opaco. A saída é mapeada para sRGB.

O teste produz quatro quadros do mesmo blockout modular em duas
câmeras e dois horários. O foco e o perímetro da silhueta são
avaliados no raster; objetos mais distantes são distinguidos pelo
buffer nativo de profundidade. A continuidade entre câmeras mede
o mesmo ponto do mundo projetado em cada tela (não presume
identidade de pixels). O par de clima com câmera fixa distingue
uma mudança de preset da continuidade do enquadramento. Esses
limites do fixture não são regras universais de luz ou estilo,
e as capturas Mesa software não são uma prova de monitor físico.
