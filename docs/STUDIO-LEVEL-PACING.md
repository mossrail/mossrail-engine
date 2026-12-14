# Level design e ritmo (SG-92)

```sh
python tools/mossrail_studio_pacing.py --job fixtures/studio-grade/pacing/ronda-pacing.json --zip >/tmp/ronda-pacing.zip
python tests/acceptance_studio_pacing.py
```

O pacote inclui um blockout separado de dois módulos auditado com
alcance, distribuição de encontros, portal, posições de interesse e
linhas de visada. O replay nativo da Ronda Neon mede duas rotas do jogo,
uma direta e outra com desvio a oeste e retorno. A saída, o diálogo e
as poses são alimentados pela telemetria real. As zonas de ritmo são
anotações autorais, não novos inimigos ou recompensas instaladas no mapa.

A rota direta chegou no quadro 178 e a alternativa no 198. A alternativa
entrou na zona de segredo e voltou à chegada, preservando a sequência
principal. A câmera continha o marco do guardião antes da zona de
tutorial. O relatório distingue estar no enquadramento de o jogador
notar o marco; mede também intervalo até descanso, tempo nas zonas e
curva autoral de intensidade. As duas sessões são scripts na engine,
não entrevistas ou avaliação humana.
