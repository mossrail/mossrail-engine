# Encontros ficcionais (SG-91)

```sh
python tools/mossrail_studio_encounter.py --job fixtures/studio-grade/encounter/thorn-warden.json
python tests/acceptance_studio_encounter.py
```

O encontro tem arena posicional, chefe com duas fases temporais,
três padrões e um inimigo de suporte que cura. O preflight deixa
explícitas as posições e a dificuldade ajusta dano e windup.
O primeiro replay observa o cast; a defesa do segundo só é agendada
depois do aviso registrado. O segundo replay confirma quando a
defesa realmente protegeu e quando houve dano. Recuperação,
recarga e outros estados vêm da própria arena.

O teste pareia 16 replays em duas dificuldades e duas sementes.
Mede dano de vida/escudo, janelas observadas, custo de defesa,
counters registrados e dominância somente entre cenários com
controle idêntico. Encontrou counterplay para os três padrões
nos perfis testados; não conclui que todo encontro futuro é justo.
O teste é do jogo ficcional e não de tempo de reação humano.
