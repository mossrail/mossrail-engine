# Mixagem e acessibilidade sonora (SG-100)

```sh
python tools/mossrail_studio_mix.py --job fixtures/studio-grade/mix/ronda-voice-mix.json --zip >/tmp/ronda-mix.zip
python tests/acceptance_studio_mix.py
```

O misturador reúne fala, efeitos e música em buses com EQ e compressão,
prioridade de diálogo e ducking por sidechain. O contexto vem da
simulação nativa: a fala e a engrenagem começam juntas na amostra
15.200. Em fones, o leito musical isolado caiu cerca de 5,1 dB no
intervalo falado; a voz ficou cerca de 10,1 dB acima da soma
de música/efeitos pela métrica de energia. É aproximação de
audibilidade, não teste subjetivo de compreensão.

Os três arquivos de fones, celular e foco no diálogo aplicam ganhos e
posições diferentes. O perfil celular centraliza as fontes. Medição
offline FFmpeg de LUFS e true peak e a contagem PCM testam o orçamento
de pico/clipping, não a cadeia de um dispositivo real.
O WAV de voz é em inglês. As legendas de fala e os sons direcionais
têm trilhas WebVTT em inglês e PT-BR, com fala prioritária preservada
em uma faixa separada quando coincide com o efeito.
