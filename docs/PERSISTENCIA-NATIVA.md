# Mossrail: checkpoints nativos locais (Linux)

A opção é para a simulação 2D nativa em modo headless. Não modifica o
comportamento da CLI sem as flags, não instala serviço e não envia dados.

```sh
make
build/engine --project meu-jogo --headless 1 --frames 120 \
  --input entrada-inicial.json --out saida1 \
  --save-root ./saves-locais --save-slot campanha --autosave 30
build/engine --project meu-jogo --headless 1 --frames 120 \
  --input entrada-seguinte.json --out saida2 \
  --save-root ./saves-locais --save-slot campanha --resume 1
```

- As duas partes usam diretórios de saída diferentes. O primeiro processo
  cria um slot desocupado; tentar iniciar da mesma forma sobre um slot já
  existente dá erro, não apaga o progresso. Cada nome identifica um slot
  independente na pasta escolhida. Use pasta local privada, com sistema de
  arquivos que suporte locks e `fsync`.
- `--frames` é a duração desta execução e `--input` usa índices a partir de
  zero no trecho fornecido. Ao retomar uma captura de entrada, use no quadro
  zero o estado das teclas no primeiro quadro retomado. O estado anterior das
  teclas já vem do checkpoint. A telemetria de cada quadro e a captura ECS
  indicam o quadro absoluto; `--ecs-frame` continua selecionando um índice
  local à invocação.
- Salva sempre no último quadro. `--autosave N` também grava em múltiplos
  absolutos de N ticks, sem duplicar a última gravação. Atualiza
  `campanha.save.json` e guarda o checkpoint anterior em `campanha.bak.json`.
  A telemetria com slots inclui `start_frame` e `restored_from`
  (`new`, `primary` ou `backup`). Um backup recuperado pode perder os ticks
  posteriores à cópia anterior. Consulte `start_frame` antes de interpretar a
  continuação, especialmente quando a entrada vem de um replay fragmentado.
- Se a primeira cópia estiver faltando, truncada, exceder o limite de 2 MiB
  ou falhar na integridade, o leitor tenta o backup. Uma versão mais nova, um
  projeto incompatível ou um estado estruturalmente inválido com hash válido
  são rejeitados, sem abrir um backup mais antigo silenciosamente.
- Formato v1: JSON com `payload` e `sha256`. O hash cobre o payload JSON
  canônico serializado pela engine. O payload inclui formato, versão,
  assinatura do projeto de gameplay e estado. A assinatura cobre regras,
  gênero, semente, mapa físico, objetos, diálogos, colisores, filtros e loot.
  Mudar visual ou áudio sem mudar esses dados não exige um novo slot.
- Estado persistido: posição, corpo, contato, movimento, controlador e teclas
  anteriores do jogador, posições de plataformas, itens coletados, objetivo,
  interlocutor/tempo do diálogo, câmera, partículas, RNG e visibilidade do
  roguelike. Entidades estáticas são reconstruídas pelo projeto validado e os
  campos dinâmicos validados antes de resincronizar o ECS. O estado dos
  eventos do último tick não é reemitido na retomada.
- Na pasta aberta por descritor, nomes são restritos, arquivos de slot
  precisam ser regulares e links simbólicos não são seguidos. Arquivos
  temporários são exclusivos, gerados com permissão `0600`, sincronizados
  e então substituídos atomicamente, seguidos de `fsync` da pasta.
  O lock é cooperativo por nome do slot e permanece mantido durante a execução.
  Arquivos temporários deixados por terminação abrupta não são retomados.
  Nenhuma dessas medidas autoriza usar pasta gravável por terceiros; SHA-256
  detecta corrupção, não autentica o autor do arquivo.

Prova: `python3 tests/native_checkpoints.py build/engine` compara telemetria
quadro a quadro e captura ECS final com uma execução contínua nos três
templates. Exercita também retomada durante salto com partículas, autosave,
backup, concorrência por slot, arquivos corrompidos, esquema/versão/projeto
incompatíveis, nomes que escapariam da pasta e arquivos não regulares.
O teste injeta corrupção; não simula falha de energia real.

Este é um avanço do tópico 44, não sua conclusão. Faltam integração com
loops gráficos, Mixer, runtime Web/WASM e outros SOs, suporte a migrações de
versões quando houver um segundo formato, gravação em segundo plano e
incremental, preferências e perfis gerais, cloud, banco e multiplayer.
