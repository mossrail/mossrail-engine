# Câmeras de gameplay (§29)

Na cena 2D, `visual.camera:{x,y,width,height}` define o centro no mundo
e a janela em pixels. O render nativo usa origem centro menos metade da
janela. É enquadramento ortográfico da cena, não recorte de uma gravação.
O sequenciador cinemático usa trilhos de 2–16 chaves locais e transições.
A regressão de câmera compara PNGs no mesmo tempo, preservando a fonte.

## Câmeras virtuais 3D

```sh
python3 tools/mossrail_camera.py --engine build/engine --world MUNDO.json \
  --profile PERFIL.json --out NOVO_DIRETORIO
```

O perfil v1 inclui `cameras`, `input`, `layout` e `capture`. Cada
câmera virtual tem canal, ID, modo e projeção. Modos: primeira pessoa,
terceira pessoa, vista superior, isométrica e trilho cinemático.
Projeções: ortográfica e perspectiva. As câmeras por canal competem por
prioridade, em janelas de ticks. Configurações de zoom, suavização,
zona morta, limites, âncoras e tremor são dados, não scripts.
Trocas podem interpolar a vista; a projeção discreta deve ser lida
conforme o relatório de transição.

O render lê o mesmo estado da simulação para cada câmera. Uma consulta
de viewport não avança o relógio. A colisão limita o braço com caixas
sólidas expandidas pelo raio, sem atravessar a primeira obstrução.
Isso não resolve malha côncava ou rota ao redor de uma parede; se o alvo
estiver dentro de um obstáculo, pode não existir um olho separado nessa
direção. Tracking e framing usam posições e âncoras declaradas.

As janelas `{channel,x,y,w,h}` compõem um PNG 320×180, na ordem do
perfil, com nearest-neighbor. Divida a área em retângulos para tela
dividida; para picture-in-picture, acrescente a janela menor depois.
Saída inclui vistas individuais, compostas e `report.json` com poses
e hashes. O diretório de saída deve ser novo.

O teste exercita vistas da mesma cena, não dois jogadores ou partidas
independentes. Esse recorte não muda o editor, não cria novo VFX e não
instala a direção automaticamente em todo runtime do jogo.

A fixture reproduzível está em `fixtures/camera-director/`, com
`terrace.json` para o mundo e `profile.json` para a direção. A vista
principal troca entre seguir, primeira pessoa e trilho; a secundária
troca entre vista superior e isométrica. O teste compara as vistas com
o RGB decodificado diretamente do render nativo e verifica que pedir a
imagem não avança o jogo. Rode `make test-camera-director`.
