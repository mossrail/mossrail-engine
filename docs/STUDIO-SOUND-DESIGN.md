# Desenho de som procedural (SG-99)

```sh
python tools/mossrail_studio_sfx.py --job fixtures/studio-grade/sound/ronda-surface-bank.json --zip >/tmp/ronda-sfx.zip
python tests/acceptance_studio_sfx.py
```

O banco usa ruído branco e rosa, oscilador triangular, envelope e
varredura de frequência da síntese C++, depois filtros de barramento.
Inclui Foley de passos importado de um WAV já autorado para Lume
(não é gravação ao vivo), ambiência de rio e duas variações por superfície.
As faixas de superfície são declaradas neste replay; um sistema de
colisão não foi alterado. A mixagem por posição gera paneamento oposto
para o trecho de pedra e o de grade.

Os onze eventos de jogo selecionados disparam suas faixas exatamente na
amostra correspondente; a chegada no quadro 178 começa na amostra
142400. Os ruídos variam com a semente e o oscilador triangular é estável.
O pacote tem WAV, FFT por janela e espectrograma compacto em bandas,
sem clipping no fixture. É comprovação numérica e não parecer de
qualidade sonora ou uso de hardware.
