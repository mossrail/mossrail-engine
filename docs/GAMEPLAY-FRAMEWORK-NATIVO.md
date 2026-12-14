# Gameplay Framework nativo (§25)

O runner headless conecta o controle e o pawn reais de uma cena Mossrail a
regras, habilidades e progressão de um jogador local. A execução padrão
não muda. Compare o JSON de duas execuções da mesma build, projeto, perfil,
entrada e número de quadros.

```sh
build/engine gameplay-framework run PERFIL.json --project PROJETO \
  --input INPUT.json --frames 200
```

`--input` é opcional. O perfil v1 contém `version`, `id`, `controller`,
`rules`, `effects`, `progression` e `commands`. Use
`controller: {"id":"keyboard","pawn":"player"}` com o ID do pawn do seu
projeto. O controle usa o mesmo formato de entrada dos projetos nativos.
O perfil agenda ações tipadas em `{frame,action:{type,...}}`; não executa
scripts. Limites: 3.000 ticks, 256 comandos e tabelas de configuração
limitadas. A saída JSON vai para stdout; nenhum projeto é regravado.

- **Partida:** escolha objetivos, meta nativa ou sobrevivência. Pontuação,
  relógio, objetivos e transições observam os eventos reais da cena. Em
  sobrevivência, o cronômetro determina a vitória. Nos outros modos,
  expirar sem alcançar a meta causa derrota.
- **Habilidades e efeitos:** ações com custo, tags e cooldown podem aplicar
  modificadores temporários. O estado carrega vida, atributos e status.
  O runner resolve efeitos antes da entrada: movimento efetivo zero bloqueia
  direções e salto naquele tick, sem impedir a física da cena.
- **Progressão:** ganho por eventos, XP, níveis, pontos, pré-requisitos de
  habilidades, perks, facção, equipe, relações e reputação. Habilidades,
  perks e eventos do tick anterior também podem habilitar uma habilidade.
  Isso não simula comportamento social autônomo.
- **Checkpoint e respawn:** o snapshot em memória restaura a cena física no
  marco (ou no spawn, se não houver marco). O relógio e a progressão da
  partida continuam. Vida e atributos voltam à base, sem status ou cooldown
  antigos. Recompensas `once` não são pagas novamente após rewind:
  cada coleta física tem ID de posição, mesmo quando o tipo de item se repete.
  Ações em um tick iniciado no estado down não são executadas.
- **Auditoria:** em `events`, compare os eventos nativos, a posição do pawn
  e, em um respawn, `pre_restore_pivot` e `pivot`. Meça o efeito sobre
  deslocamento real, não só o campo `movement_blocked`.

O escopo é local: uma cena e um pawn, sem rede, troca dinâmica de jogadores,
gravação de saves em disco ou persistência entre processos. Interface do
editor, gameplay Web e executáveis distribuídos não são alterados.
