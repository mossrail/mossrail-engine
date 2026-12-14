# Cursor de depuração reversível de replay

A [cápsula](REPLAY-CAPSULE.md) fixa a engine Linux, a revisão do jogo,
os inputs e a telemetria-base. O cursor usa esses mesmos arquivos e
executa a simulação nativa real para inspecionar quadros anteriores
ou posteriores. Não aplica a física ao contrário: ao retroceder
para outro quadro, retoma o último checkpoint anterior verificado
ou volta ao início. Ao revisitar um quadro disponível, usa sua cópia
privada já validada.

A simulação nunca grava no projeto original nem modifica a cápsula.
A engine e o projeto selado são copiados e conferidos antes da
execução. Só indique um binário local já conhecido. O plano só escolhe
o movimento dentro do replay, não comandos, paths ou rede.

```sh
python3 tools/mossrail_replay_time_travel.py --project /tmp/ronda-capsule \
  --capsule /tmp/ronda-replay.json --plan /tmp/cursor.json
```

Exemplo de `cursor.json`:

```json
{
  "schema": "mossrail.replay-cursor/v1",
  "operations": [
    {"op": "seek", "tick": 100},
    {"op": "step", "ticks": -1},
    {"op": "inspect"},
    {"op": "play", "direction": "forward", "count": 2, "stride": 1},
    {"op": "play", "direction": "backward", "count": 2, "stride": 5}
  ]
}
```

Os quadros começam em zero. Antes da primeira operação o cursor está
em −1. `seek` vai a um quadro absoluto; `step` aceita somente ±1;
`inspect` emite a telemetria e o snapshot ECS completos do quadro atual.
`play` aceita avanço/retorno e de 1 a 60 visitas. `stride:1` reporta
quadro a quadro; passos maiores pulam inspeções, mas a simulação
ainda verifica os quadros intermediários do intervalo executado.
Não é um player audiovisual com velocidade de parede.

## Como observar a restauração

Cada visita informa quadro, deslocamento, evento de input ativo, teclas
mantidas, eventos nativos e hashes. Em `native-restore`, o quadro
indicado como origem do checkpoint foi salvo depois da simulação;
o campo `checkpoint_next_tick` indica a entrada que o C++ aplicará
ao reaproveitar esse estado. O segmento rebasa as mudanças posteriores
de tecla sem soltar ou reapertar artificialmente a tecla mantida.
Toda telemetria recomposta é comparada com o baseline em conteúdo
exato e ordem, sem tolerância. Se alcançar o último quadro, verifica
também o hash exato do ECS da cápsula. `cached` significa que aquela
visita reaproveitou um quadro já executado e verificado na sessão.

O retorno é 0 se passou, 1 se a execução divergir, 2 se o plano, arquivo,
limites ou engine não permitirem a operação. Em divergência, a saída
não contém visitas parcialmente aceitas; informa o primeiro quadro
e o caminho do campo diferente. São até 96 visitas, 18.000 quadros
reexecutados, 64 MiB de snapshots/checkpoints privados retidos e
16 MiB de relatório. Não há áudio, GPU ou rede neste modo headless.

```sh
python3 tests/test_mossrail_replay_time_travel.py build/engine
```

O teste sela a Ronda Neon, cria uma cápsula de 200 quadros, faz 16
visitas com saltos, rebobinagem, passos e inspeção repetida, verifica
a borda de interação com o guardião e compara identidades de ECS e
checkpoints. Um baseline adulterado em fixture dispara divergência
no quadro 80; planos fora do sentido permitido e links são recusados.
Não equivale a depuração reversa de instruções C++ nem restauração de
estado em jogos de rede ou integração com o editor ao vivo.
