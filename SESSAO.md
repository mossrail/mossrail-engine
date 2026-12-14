# Oficina 3: sessão ao vivo, atlas animado e projeção multidimensional

## Rodar e registrar

`engine scene session --in CENA.json --out LOG_NOVO` executa o palco de Oficina com as mesmas funções do render por roteiro. Não é a campanha anterior. `workshop.world` é obrigatório; `workshop.input` é ignorado na sessão e obrigatório apenas no render por roteiro. Configure `ticks` de 1 a 3600. A sessão dura até o teto autorado; os checkpoints da Oficina 5 retomam uma sessão curta, não uma campanha inteira. Veja [MIGRACAO.md](MIGRACAO.md).

A primeira linha JSON informa protocolo, resolução, paleta indexada, taxas e limite. Envie linhas JSON, uma de cada vez:

```jsonl
{"action":"e","ticks":6,"audio":true}
{"action":"interact","frame":true}
{"action":"dialogue_next"}
{"action":"choice_1"}
{"end":true}
```

Uma resposta por comando inclui estado, eventos, próximo tick e, opcionalmente, quadro de índices e PCM mono 48 kHz s16le em base64. Ações inválidas não avançam a simulação. Encerrar grava o roteiro, trace e revisão do palco (se `--out` foi informado). Substituir `workshop.input` por esse roteiro reproduz quadros, decisões e PCM no motor de captura. O teste compara os bytes de imagem e som, além dos estados.

`python3 tools/oficina_player.py --scene CENA.json --record LOG_NOVO` abre um adaptador local no endereço 127.0.0.1 impresso. O navegador só transmite ações, mostra a paleta e toca som: decisões, movimento e áudio continuam no C++. Aceita teclas/direcionais, controles de toque, gamepad para mover/interagir e opções de diálogo. É uma ferramenta local, não exportação Web independente; não exponha o servidor à rede. Não houve teste de gamepad ou celular físico.

## Atmosfera editável

`tile_layers` aceita um símbolo com `{"frames":[[0,0],[16,0],[32,0],[48,0]]}`. Uma camada tem período e fase editáveis; os símbolos animados da mesma camada compartilham o tamanho do ciclo. Um decal também pode escolher `frames`, `period` e `phase`. A animação usa o tick de simulação, sem redimensionar os PNGs nem trocar a colisão.

## 4D e dimensões superiores: projeção, não runtime

`engine workshop nd-view --in MODELO.json --out NOVA_PASTA` aceita `version: 1`, `dimensions` de 2 a 8, `size`, `scale`, `axes` (dois eixos de imagem e um eixo de profundidade opcional, índices a partir de zero), `rotations` (lista de `{"plane":[0,3],"degrees":90}` em ordem), `vertices` com uma coordenada por dimensão e `edges` com `from`, `to`, `color`. Produz wireframe PNG nativo, ampliação 4× e posições originais transformadas e projetadas no JSON. Não implementa simulação física multidimensional, editor 3D completo, câmera estereoscópica, importação 3D ou exportação de jogos 4D. A maquete 3D anterior continua disponível. 
