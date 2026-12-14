# Operação local de serviços

`python tests/acceptance_studio_online.py` sobe um processo dedicado em socket Unix herdado. Derruba o processo sem encerramento gracioso, confirma a indisponibilidade e a reconexão, reverte um release e testa recuperação em diretório separado. Não abre porta, não usa credenciais de loja e não publica jogo.

O processo `tools/mossrail_studio_online.py --serve-fd N --state-dir DIR --auth-file FILE` usa JSON por linha com `token`, `op`, `args`. O supervisor fornece o socket já conectado e o arquivo privado de hashes de tokens; cada entrada declara `token_sha256`, `player` (ID pseudônimo) e `role`. Use credenciais aleatórias e armazenamento privado. O worker não registra tokens em observabilidade, tickets ou ponta de backup. Backups incluem consentimento, IDs pseudônimos e estado de suporte: trate-os como privados e verifique o SHA antes de restaurar.

Jogadores consultam sessão, escolhem consentimento de telemetria e abrem/consultam seus próprios tickets. Revogar consentimento interrompe eventos novos; não reconstitui contagens agregadas anteriores. Suporte fecha tickets de categoria, sem conteúdo livre, moderador pode restringir sessão e operações monitora agregados, incidentes, rollout, backup e restauração. O rollout progressivo usa bucket estável por jogador/release; a reversão não altera permissões nem tickets. Adaptadores `steam-draft` e `itch-draft` apenas validam um manifesto local de artefatos; não reproduzem APIs oficiais, não fazem upload e não validam aprovação de loja.

Autorização, isolamento, perda e recuperação foram exercitados localmente. Não é certificação de privacidade, implantação de internet, autenticação federada, infraestrutura de TLS externa ou validação de hardware distribuído.
