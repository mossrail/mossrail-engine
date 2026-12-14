# Colisores autorais no gameplay 2D
Um projeto Mossrail `platformer` ou `topdown-rpg` pode usar o mesmo
grafo v1 produzido pelo editor e editável via CLI/RPC/MCP. Configure no
manifesto do projeto:

```json
"collision_scene": "scenes/arena.json",
"player_collision": {"layer": 1, "mask": 4294967295}
```

`collision_scene` é um arquivo JSON de até 8 MiB dentro do diretório
do projeto. Caminhos absolutos, `..` e arquivos apontados por links
para fora do projeto são rejeitados. `player_collision` é opcional:
o padrão é camada 1, máscara com todos os bits. Ativação do contato
exige `collider.layer & player.mask` e `collider.mask & player.layer`.
Isso filtra os colisores autorais, não desativa a colisão legada com
terreno, plataformas móveis ou NPCs. Uma plataforma móvel usa sua
camada legada 1 e bloqueia ao tocar um colisor cuja máscara aceita essa
camada, independentemente do filtro do jogador.

O carregador resolve o AABB do nó a partir da hierarquia base. Cada
colisor toma o ID desse nó (sem colidir com IDs de gameplay), entra como
corpo estático no ECS e aparece na telemetria e nos contatos de
gameplay. O mapa pode ter no máximo 128 desses corpos. O carregamento
rejeita caixas fora do mapa e contatos inválidos na posição inicial.
Visuais, chaves de animação, arquivos de arte e textos do grafo não
entram nesse pipeline. O envelope alinhado aos eixos é conservador
quando a caixa foi girada; não é uma forma orientada.

A caixa estática bloqueia deslocamento top-down e, em plataforma,
serve de parede/teto/chão em unidades de mundo (um pixel lógico;
sem converter para tiles). Não é obstáculo de FOV ou navegação, não
move junto com trilhas/prefabs, não substitui a física rígida e não
está disponível no modo por turnos. Não há hot reload: reabra ou
reempacote o projeto depois de editar. `--headless 1 --ecs 1` expõe
`RuntimeEntity(kind=static_collider)`, `RuntimeHandle2D`, `Aabb2D` e
`StaticCollider2D(layer,mask)`. Projetos sem o campo mantêm a trajetória
e a telemetria antigas.

```sh
make test
python3 tests/runtime_scene_colliders.py build/engine
# Gera uma cópia de teste para compilar e comparar Linux e Web:
python3 tests/runtime_scene_colliders.py --fixture-dir /tmp/mossrail-collider
```

Para editar e validar isoladamente sem executar toda a partida, veja
[prévia física do grafo](SCENE-PHYSICS-PREVIEW.md).
