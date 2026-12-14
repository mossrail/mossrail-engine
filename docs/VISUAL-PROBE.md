# Inspeção visual de um tick nativo

```sh
build/engine --project demos/portable/ronda-neon \
  --input demos/portable/ronda-neon/input.json --frames 200 \
  --out /tmp/mossrail-probe --visual-frame 30
python3 tests/visual_probe.py build/engine
```

A CLI acrescenta `visual.json` ao replay nativo. O argumento é um tick
pós-simulação, base zero, e deve ser menor que `--frames`. Ele não muda a
janela do GIF nem solicita um PNG extra. O diagnóstico precisa de rasterização
e não pode ser combinado com `--headless 1`.

- `camera_offset` e `resolution`: câmera e dimensões, em pixels nativos antes de aplicar `--scale`.
- A lista `entities` contém o jogador e os NPCs em ordem de projeto.
- `world_pivot` e `screen_pivot`: pivô de mundo e projeção no espaço da câmera.
- `drawn_pixels_in_canvas`: pixels distintos da silhueta opaca dentro da janela.
- `topmost_sprite_pixels`: pixels ainda em primeiro plano após desenhar os outros sprites de entidades.
- `covered_by_other_sprites`: diferença entre os dois totais, sem contar a mesma coordenada duas vezes.
- `clipped_pixels`: pixels da silhueta cortados pela janela.
- `filtered_by_fog_of_war`: NPC que a visibilidade do roguelike retirou antes do desenho.
- `topmost_rect`: `[x0,y0,x1,y1]`, com as bordas direita e inferior exclusivas, ou `null` se nenhum pixel ficou em primeiro plano.

A fonte é a cobertura real do rasterizador, não a caixa de colisão. Trata-se da
camada de sprites de entidades: não conta partículas, texto de HUD ou diálogos
que sejam desenhados por cima no fim do quadro. Não inclui tiles, plataformas,
sprites de fundo, hitboxes 3D, a árvore de UI ou comparações entre dispositivos.
O formato tem `version:1` e limita a saída ao jogador e aos 64 NPCs aceitos pelo projeto.
