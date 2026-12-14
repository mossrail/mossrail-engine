# 02 · Primeiro jogo de plataforma

Depois de compilar, rode na raiz:

```sh
./build/engine --new /tmp/meu-jogo-mossrail --template platformer
./build/engine --validate /tmp/meu-jogo-mossrail --input /tmp/meu-jogo-mossrail/input.json
./build/engine --project /tmp/meu-jogo-mossrail \
  --input /tmp/meu-jogo-mossrail/input.json --frames 120 \
  --capture 1 --scale 1 --out /tmp/meu-jogo-render
```

Escolha um diretório novo se já existir. Abra o `project.json` do template, edite uma pequena parte do mapa e repita a validação. Gere cada versão em uma saída diferente: assim você compara o resultado sem sobrescrever a prova anterior.

Quer um gênero diferente? Teste `topdown-rpg` ou `roguelike`. Consulte o [guia da CLI e esquemas](../../AI_AGENT_GUIDE.md) antes de trocar o formato de cena.

[03 · Workbench →](03-workbench.md)
