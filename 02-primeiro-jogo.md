# 02 · Primeiro jogo

Com a engine compilada, rode a partir da raiz:

~~~sh
./build/engine --new /tmp/meu-jogo-mossrail --template platformer
./build/engine --validate /tmp/meu-jogo-mossrail --input /tmp/meu-jogo-mossrail/input.json
./build/engine --project /tmp/meu-jogo-mossrail --input /tmp/meu-jogo-mossrail/input.json --frames 120 --capture 1 --scale 1 --out /tmp/meu-jogo-render
~~~

Abra o `project.json` criado, edite uma parte pequena do mapa e valide de novo. Salve o próximo render em outra pasta para comparar. Outros templates: `topdown-rpg` e `roguelike`.

[03 · Workbench →](03-workbench.md)
