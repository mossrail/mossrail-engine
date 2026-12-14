# Áreas 2D de uma cena de jogo

O jogo nativo contínuo 2D aceita os retângulos que o editor grava em
`editor_geometry.volumes` quando o projeto aponta `collision_scene` para
o JSON **exportado pelo editor**. O campo continua aceitando os colisores
estáticos já suportados. Colocar um volume num arquivo de autoria sem
vinculá-lo ao projeto não muda o jogo.

```json
{
  "version": 1,
  "nodes": [],
  "editor_geometry": {
    "version": 1,
    "splines": [],
    "volumes": [
      {
        "id": "entrada",
        "label": "Área da entrada",
        "min": [90, 110],
        "max": [120, 140]
      }
    ]
  }
}
```

No `project.json`, adicione `"collision_scene": "rota.scene.json"`. Valide e
rode no motor com `build/engine --validate PROJETO` e
`build/engine --project PROJETO --headless 1 --frames 200 --input ENTRADA.json`.
O codec portátil OFP3 transporta a mesma receita para o player compilado;
não é um formato público de intercâmbio nem requer migração dos HTMLs já
exportados.

## Contrato dos eventos

- O runtime testa interseção de área positiva do retângulo do **corpo do
  jogador** com cada volume no fim do movimento de cada tick. Bordas
  encostadas não contam; volume que não toca o corpo fica inativo.
- `active_volumes` traz os IDs ocupados no tick, em ordem de autoria.
  Entrada e saída geram eventos `volume_enter` e `volume_exit` com
  `volume` (ID da área) e `actor` (ID do jogador). Se o jogador iniciar
  dentro, o primeiro tick com sobreposição conta como entrada. Eventos
  simultâneos mantêm a ordem de autoria; ficar dentro não repete entradas.
- Esses volumes não criam colisores, bloqueios, entidades ECS ou
  alterações na física nem disparam lógica automaticamente. O relatório
  dos eventos pode ser lido por ferramentas locais ou pelo consumidor
  do replay. Splines continuam sendo guias.
- O desenhista de volumes não precisa restringi-los ao tamanho do mapa:
  o leitor preserva a faixa de coordenadas de autoria (±1.000.000).
  O editor limita para 32 volumes e 32 splines, com IDs únicos entre
  ambos; o parser nativo confere os mesmos limites.
- No resume headless, a ocupação é reconstruída a partir do corpo salvo,
  sem reiniciar as entradas. Slots fixam as definições relevantes da área
  (ID/geometria/ordem) na assinatura do projeto. Mudar apenas o rótulo
  não altera a semântica do save. Geometria só com guias não acrescenta
  eventos, campos de telemetria ou dados à assinatura do jogo.

Este recorte usa um único jogador nos templates **top-down RPG** e
**plataforma**. Não há NPCs como alvos, formas livres/3D, varredura
contínua entre ticks, triggers de campanha ou navegação ao longo de
splines desta extensão.

Prova:
`python3 tests/runtime_scene_volumes.py build/engine`. A suíte percorre
Ronda Neon por 200 quadros e confronta o evento e a lista ativa com a
trajetória de referência, valida a retomada por slot e verifica que
entradas/saídas não alteram movimento, colisões ou o ECS. Também exercita
contato de borda e rejeição de autoria inválida. Uma checagem separada
faz round-trip de todos os campos dos volumes e efeitos no codec OFP3:
`g++ -I. -isystem third_party -std=c++20 tests/runtime_scene_volume_codec.cpp -o /tmp/mr-volume-codec && /tmp/mr-volume-codec`.
