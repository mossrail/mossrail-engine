# Continuação da implementação integral
- Especificação oficial integral: `MOSSRAIL_SPECIFICATION.md`. Matriz:
  `docs/REQUIREMENTS.json` + registro legível. Use o grupo histórico de
  `completion_target.ids`, não a contagem total de parciais. Após 15:
  **5/65 integralmente aceitos**. Total geral: 5 completos, 63 parciais, 7 pendentes.
- Checkpoint anterior: `../Mossrail_BYOA_04_Checkpoint_Fonte.tar.gz`;
  integra jogador, NPCs e plataformas ao ECS nativo. Checkpoint 05:
  `../Mossrail_BYOA_05_Checkpoint_Fonte.tar.gz`; acrescenta localização
  Web (tópico 40), sem alterar arte. Consulte a prova no diretório evidence.
- Trabalhe em uma revisão única por rodada, sem outra gravação simultânea.
  Não marque um tópico apenas porque uma parte passou. Vincule todas as
  cláusulas a comandos de teste, integração funcional e documentação.
- Checkpoint 06: `../Mossrail_BYOA_06_Checkpoint_Fonte.tar.gz`. Grafo v1
  com AABB estático, CLI/RPC/MCP, revisão, prévia rígida nativa, importação
  e exportação Web que preservam os colisores, edição de transformações
  e teste de desfazer exato. Sem arte ou layout novo.
- Checkpoint 07: `../Mossrail_BYOA_07_Checkpoint_Fonte.tar.gz`. O campo
  de projeto `collision_scene` pluga o grafo autoral no loop contínuo
  e ECS. O colisor estático ganhou inspetor real (criar/remover, offset,
  dimensões, máscara/camada, AABB global e undo). A referência gerada
  está em `../mossrail-editor-references/collider-inspector-07.png`, fora
  do arquivo fonte. Não foi usada como imagem atrás dos controles.
- Checkpoint 08: `../Mossrail_BYOA_08_Checkpoint_Fonte.tar.gz`. Fatias
  independentes em paralelo, conforme pedido do Eduardo de usar agentes
  para acelerar. Auditoria de cenas e captura de evidência; índice;
  combate/GOAP; runtime Web transacional de missões e inventário;
  localização nativa por CLI. A contagem integral não mudou.
- Checkpoint 09: `../Mossrail_BYOA_09_Checkpoint_Fonte.tar.gz`. Integração
  de quatro frentes paralelas e kit estrutural de projeto. Persistência
  nativa em slots retoma replay Linux headless com backup e estado ECS;
  grafo de gameplay offline tipado; A* e visibilidade de level design;
  checagem de PNGs originais da Clareira; migração e lock verificável do
  layout de Ronda Neon. Um cliente stdio independente verifica a mesma
  revisão, páginas, diff, mudança do PNG e rollback entre CLI/RPC/MCP.
  Recibo `docs/evidence/BYOA-09-GATE-RECEIPT.json` e resumo
  `docs/evidence/BYOA-PARALLEL-09.json`. Nenhum tópico integral aceito.
  O recibo liga provas ao binário Linux exato, preservado separadamente
  como `../Mossrail_BYOA_09_Engine_Receipt_Linux.gz`. O pacote de fonte
  não inclui executáveis; se recompilar com outro toolchain, recapture
  o recibo em vez de substituir hashes.
- Checkpoint 10: `../Mossrail_BYOA_10_Checkpoint_Fonte.tar.gz`. Tópico
  71 aceito no escopo de estrutura, ver `docs/evidence/BYOA-10-PROJECT-STRUCTURE.json`.
  Kit cria e migra a estrutura normativa, sela os arquivos e carrega
  o manifesto nativamente. Os tópicos adjacentes (lojas, distribuição,
  migração de saves) não foram aceitos por isso. Extensões Web opcionais
  consomem relatórios do WASM em gameplay real: grafo tipado e bridge de
  missões/inventário. O replay base não muda. Recibo/relatório da rodada
  em `docs/evidence/BYOA-10-GATE-RECEIPT.json` e `docs/evidence/BYOA-PARALLEL-10.json`.
- Prova portátil da 09: `docs/evidence/BYOA-09-PORTABLE-REGRESSION.json`,
  200 quadros exatos offline em Chromium. Não equivale a Android físico.
- Checkpoint 11: `../Mossrail_BYOA_11_Checkpoint_Fonte.tar.gz`. Grafo
  tipado opcional ligado a eventos nativos, com paridade de saída em Ronda
  Neon. Cápsula reproduz o replay de projeto selado e localiza divergências.
  Gate de missão encontra rotas e travamentos no modelo de QA; regressão
  Web reproduz falta de capacidade de inventário em um perfil adverso.
  Gate de folha verifica pivô e margem em oito poses preexistentes.
  Auditoria do aceite verifica escopo congelado e provas sem executá-las.
  A contagem 1/65 não mudou. Veja `docs/evidence/BYOA-PARALLEL-11.json`.
- Checkpoint 12: `../Mossrail_BYOA_12_Checkpoint_Fonte.tar.gz`.
  §70 aceito como estrutura de repositório, sem confundir com funções de
  SDK, plugins e distribuição. Sete documentos e vinte namespaces, mapa
  verificável de 111 fontes/entradas, extração íntegra, MCP canônico/legado
  equivalente e Ronda Neon nativa em 200 quadros. O binário de prova é o
  mesmo da 11, com identidade de fontes e plano de build conferidos.
  Veja `docs/evidence/BYOA-12-ENGINE-STRUCTURE.json`.
- Checkpoint 13: `../Mossrail_BYOA_13_Checkpoint_Fonte.tar.gz`. §66
  aceito no escopo de produção local. Plano versionado, dependências,
  relatórios de qualidade e rastreio de evidências/commits, com troca
  externa JSON/CSV e transições validadas. Consulte
  `docs/evidence/BYOA-13-PRODUCTION.json`.
- Checkpoint 14: `../Mossrail_BYOA_14_Checkpoint_Fonte.tar.gz`. §54
  aceito no escopo de qualidade visual. Gates integrados para PNG, cenas,
  editor Chromium, pré-voo EGL/GLES e paridade Linux/WASM em 15 capturas.
  Seis combinações válidas editor/viewport e sete mutações detectadas.
  O editor e os assets preexistentes não mudaram. Não é Android físico
  nem renderer GLSL da engine. Prova `docs/evidence/BYOA-14-VISUAL-QUALITY.json`.
- Checkpoint 15: `../Mossrail_BYOA_15_Checkpoint_Fonte.tar.gz`. §48
  aceito no escopo de editor local funcional: Cena, Prévia e Jogo WASM
  isolado; encaixes, painéis flutuantes, layouts e temas; paleta e terminal
  de comandos; multisseleção, drag/drop, histórico e recuperação.
  O teste integrado usou o HTML real, build Ronda Neon anterior e
  Chromium desktop/telefone emulado. Não houve novo desenho de arte,
  compilação em tempo real do jogo, shell de SO ou Android físico.
  Prova `docs/evidence/BYOA-15-EDITOR-INTERFACE.json`.
- Direção de Eduardo: concentre os agentes em um tópico próximo de fechar
  ou dois interdependentes e integre/prove o escopo antes de ir ao próximo.
  Próxima frente: edição de cenas (§49), por cláusula. Comece por snapping,
  alinhamento/distribuição, seleção de região e isolamento, e preencha as
  outras lacunas sem contar fatias como aceite. Preserve referência
  158069.png e use gerador de imagens para arte visual nova.
- Avise a cada novo tópico integralmente concluído, com nome e total,
  sem enviar avanços parciais. Entregue código e relatório completos no
  final. Sem publicar.
- No editor, alvo visual original: `158069.png`, Library
  `libfile_fde3_f-c2bd9f48822481919cd13cb1333d5169_d62b578f91c0819182c9c6505b07fdd6`.
  O conceito posterior com onça não o substitui. Novas referências e
  novos assets visuais saem do gerador de imagens; telas são interativas.
  Preserve licenças, não publique, não altere Trinca nem produção.
- Validação: `make test`, `make test-tools`, Chromium para fluxos de
  browser. Chromium local quando /usr/bin/chromium estiver quebrado:
  `/tmp/oficina-editor-chromium/chromium` (se presente). Rotule emulação.
- Comunicação: só avise tópico novo integralmente aceito ou responda
  a convite/pergunta direta. A entrega completa fica para o final.

## BYOA 16: edição de cenas (§49), fatia 2D

- Base integrada em `tools/scene-editor.html`: rode `python3 tools/embed_editor_workbench.py --check` antes de release. As extensões de cena são scripts no head para participar da validação no carregamento; o restante do workbench mantém ordem anterior.
- Novo: gizmos locais/globais e pivô, encaixe em grade/vértice/borda, arranjo e grupos, duplicação e prefab materializado, seleção por região/tipo e proteção de ramos, medidas/splines/volumes 2D, edição de terreno em tiles, visualização de colisores, prévias locais de luz/áudio/animação/partículas. Sem imagens ou arte nova.
- Gate principal: `CHROMIUM=/tmp/oficina-editor-chromium/chromium make test-editor-scene-authoring`. As saídas do editor são verificadas no resolvedor nativo nos casos que alteram a cena; isso não certifica efeitos exclusivos do editor como jogáveis.
- §49 mantém parcial e nenhum aviso de tópico fechado nesta etapa. Pivôs e colisores pertencem ao formato real; os efeitos e volumes são extensões de autoria/prévia. Próximo corte: definir contrato da cena jogável para instâncias referenciadas, volume e efeitos, com ida e volta através do CLI e do editor. Depois ampliar viewport espacial, terreno e colisores para além do plano 2D. Ver `docs/EDITOR-SCENE-AUTHORING.md`.

Pontos de partida técnicos: `core/scene_graph.cpp` resolve o grafo;
`parsers/project.cpp` já liga `collision_scene` aos corpos nativos;
`author/composition.cpp` processa luz 2D na ferramenta de estágios e
`author/stage.cpp` tem partículas de água determinísticas. São
pipelines distintos. Evite dizer que o navegador já pré-visualiza os
mesmos efeitos nativos até provar ambos com uma mesma receita e semente.
Para o escopo espacial, há `schemas/space3d.schema.json`,
`author/space3d.cpp`, testes de pose e um pipeline de maquetes 3D; não
são ainda um editor de cenas 3D.

## BYOA 17: cena jogável e autoria espacial

- No editor 2D, `Editar → Planejar instâncias ligadas` exporta um plano
  com revisões reais. `./mossrail prefab` valida, materializa e propõe
  re-pin após revisão. O link é um contrato de build com bytes fixados,
  não hot reload.
- A receita do editor de cena para luz, partículas e áudio é consumida
  por Linux e pelo mesmo núcleo C++ em WASM; o sensor de volume produz
  eventos sem criar sólido. O projeto usa `collision_scene`. Consulte
  `docs/RUNTIME-SCENE-EFFECTS.md` e `docs/RUNTIME-SCENE-VOLUMES.md`.
- O editor espacial é acessível em Ferramentas e abre documentos
  Space3D e Maquette nativos com orbit, posição/tamanho, rotação Y de
  malha e undo. Caixas da sessão 3D continuam AABB; as malhas do terreno
  alimentam maquetes, não têm colisão automática. Veja
  `docs/EDITOR-SCENE-SPACE.md`, `docs/TERRAIN3D.md`.
- Está mantida a regra: preservar a referência 158069, usar gerador para
  arte nova, não publicar e avisar somente após cada tópico aceito.

- Aceite §49: sete critérios funcionais. Paridade Linux/Chromium WebAssembly
  em 200 ticks com volumes, iluminação, áudio e partículas. As três linhas
  de prova são editor 2D integrado, editor espacial + CLI e runtime jogável.
  Contagem original congelada: 6/65. Sem hardware Android ou publicação.
- Próximo foco: §57 Replay e bugs. Começar pelos controles de inspeção com
  snapshot e stepping/seek, e captura de falha exportável sem vazar caminhos
  ou dados privados. Usar as cápsulas atuais e provar divergência/restauração.

## BYOA 18: replay e bugs aceito (§57)

- Gravador Web opt-in desde o quadro zero, controles reais, hashes RGBA/PCM,
  estado e seed; a mesma captura abre no novo inspetor acessível do editor.
  Inspetor aceita cápsulas verificadas, telemetria retomada e WASM. Mostra a
  primeira diferença e controla velocidade 0,25× a 4×.
- CLI `mossrail replay` integra cápsulas, comparação, cursor de checkpoint
  com retrocesso real, pacote mínimo, e recibos de exit/SIGABRT/timeout
  sem stdout/stderr/core/paths. Ver `docs/REPLAY-WORKFLOW.md`.
- Registro de prova em `docs/evidence/BYOA-18-REPLAY-BUGS.json`. Sem
  arte nova, publicação, teste em dispositivo físico ou depuração arbitrária.
  Total alvo: 7/65.
- Próximo candidato de fechamento: §8 documentação para agentes, com
  geração/versionamento de referências, exemplos executáveis e catálogo
  de contratos/diagnósticos. Manter um tópico por vez.

## BYOA 19: documentação de agentes (§8)

- `./mossrail docs index`: índice BYOA 19 com SHA-256 e guias no root,
  nos 20 namespaces canônicos e em nove diretórios operacionais.
- Referência Markdown e JSON gerada a partir da ajuda/discovery e do MCP
  negociado. Esquemas de interface versionados, diagnóstico, efeitos,
  limites computacionais e alternativas. Oito receitas foram executadas
  e cada saída foi comparada com seu oráculo pela CLI real.
- Gate: `make test-agent-docs`; aceite em
  `docs/evidence/BYOA-19-AGENT-DOCS.json`. Total fixo: 8/65.
  Testes e empacotamento locais, sem publicação.
- Próximo candidato: §9 eficiência de tokens, reaproveitando o índice
  semântico e aditando cache persistente, deltas paginados e métricas
  por tarefa. Manter um tópico por vez e validar antes de contar.

## BYOA 20: eficiência de tokens (§9)

- `mossrail context` integra consultas compactas, índices locais com cache
  explícito, resumo hierárquico e deltas fixados à revisão.
- `context gather` monta lotes enxutos de linhas de docs, descoberta
  seletiva e erros agrupados, com limite em bytes UTF-8 e sem logs brutos.
- Três tarefas deram respostas equivalentes com menos bytes. Não é
  contagem de tokens de provedor. Provas em `docs/evidence/BYOA-20-TOKEN-EFFICIENCY.json`
  e `docs/evidence/BYOA-20-EFFICIENCY-BENCH.json`; alvo 9/65.
- Próximo candidato: §7 compreensão semântica, aprofundar símbolos C++,
  relações com sistemas e documentos, atualizações incrementais e provas.

## BYOA 21: compreensão semântica (§7)

- `mossrail context semantic` une símbolos de C/C++, documentação Markdown,
  cenas, assets, rigs e ECS. Liga referências no recorte, registra arquivo e
  linha (ou ponteiro JSON) e distingue casos ambíguos.
- Revisões paginadas, baseline/diffs entre processos e observação automática
  limitada reaproveitam projeções das fontes inalteradas. Diagnósticos incluem
  ciclos, âncoras quebradas e incompatibilidades; não confundir “sem referência
  no recorte” com recurso seguro para exclusão.
- Cinco baterias em `make test-agent-semantic` e regressões de contexto e
  documentação. Evidência em `docs/evidence/BYOA-21-SEMANTIC-UNDERSTANDING.json`.
  Contagem alvo: 10/65. Editor e arte anteriores intactos.
- Próxima rodada: avaliar o tópico 13 (segurança e colaboração), reaproveitando
  diagnósticos de cena, pacote e análise semântica. Não presumir o aceite.

## BYOA 22 (primeira fatia): segurança e colaboração (§13)

- Sessões RPC/MCP podem receber política externa à raiz e ator host fixo.
  Operações destrutivas ficam bloqueadas nessa interface; verificação de
  recibos HMAC ainda é componente separado.
- Auditoria de documentos importados, revisão Git estática de commit
  pinado e três comandos nativos de leitura com isolamento e limites.
- Testes: `make test-agent-safety`; guia `docs/SEGURANCA-COLABORACAO.md`.
  Linha de continuidade: aprovação e concorrência reais no editor,
  ganhos de escopo no sandbox e branches sem permissões implícitas.
- §13 segue parcial. **10/65** permanecem aceitos, nenhum aviso novo.

## BYOA 23 (segunda fatia): segurança e colaboração (§13)

- A sessão gerenciada RPC/MCP agora consome aprovações de um host de
  confiança em diretório privado, sob o bloqueio seletivo e após validar a
  revisão e o candidato. Gasto único durável entre processos. O journal
  preserva a atribuição do ator e permite reversão com autorização separada.
- Revisão Git integra branch local solto opcional pinado ao commit. O
  editor real inspeciona recibos/plano sem executar dados importados.
- Provas: `make test-agent-safety`, regeneração da referência e testes do
  editor no Chromium emulado. Ver `docs/SEGURANCA-COLABORACAO.md`.
- §13 continua parcial e não gera aviso. **10/65**. Ainda faltam
  isolamento abrangente das operações, implementação completa de
  branches colaborativos, concorrência/editor além da inspeção e
  armazenamento controlado do conjunto de autorizações.

## BYOA 24 (terceira fatia): segurança e colaboração (§13)

- `--engine-sha256` permite ao operador exigir isolamento sem fallback
  para os subprocessos nativos das sessões RPC/MCP gerenciadas: grafo
  e prévia de física rígida. O cliente remoto não escolhe o pin.
- Caixa privada com 256 recibos de até 4 KiB, 8.192 nonces consumidos
  duráveis, publicação e manutenção serializadas. A limpeza simula por
  padrão, remove só recibos expirados e não apaga nonces. Validade
  rechecada sob bloqueio, antes de reservar um uso.
- Provas: `make test-agent-safety`, fluxo existente de cena e prévia,
  conferência da referência e do ledger. Ver
  `docs/evidence/BYOA-24-SAFETY-PARTIAL.json` e
  `../Mossrail_BYOA_24_Parcial_Fonte.tar.gz`.
- §13 segue parcial, **10/65**. Próximo: orquestração de edições
  simultâneas do editor, mantendo atribuição e revisão; em seguida,
  branches e merges controlados e entrega confiável de aprovações.

## BYOA 25 (quarta fatia): segurança e colaboração (§13)

- O editor offline já prepara entregas de transformação vinculadas ao
  caminho e SHA-256 exato da cena e lê respostas de simulação,
  aplicação ou conflito. Não grava diretamente, não envia dados
  pela rede e não autentica recibos recebidos.
- `tools/mossrail_collab_handoff.py` usa a mesma política, validação
  nativa e journal de RPC/MCP. Simulação é o padrão; somente o
  operador lança `--commit` revisado. O teste simultâneo confirmou
  uma gravação por revisão, recusa ao reusar a base e autoria por
  sessão. O teste do editor cobriu reancoragem manual após conflito.
- Provas: `make test-agent-safety` e `make test-editor-collab-handoff`,
  com Chromium em desktop e toque emulado. Evidência em
  `docs/evidence/BYOA-25-SAFETY-PARTIAL.json` e fonte em
  `../Mossrail_BYOA_25_Parcial_Fonte.tar.gz`.
- §13 continua parcial, **10/65**. Próximo: operações Git locais
  controladas por identidade e revisão para branches e integração
  sem sobrescrever conflitos; depois entrega de aprovações e rotação.

## BYOA 26 (quinta fatia): segurança e colaboração (§13)

- `mossrail collab branch-create` e `branch-advance` validam por
  padrão. Só um `--commit` explícito altera uma ref direta em um
  repositório bare local provisionado. O lock compatível com Git e
  comparação com a revisão esperada evitam sobrescritas entre escritores.
- Integração fast-forward exige uma cadeia de commits SHA-1 soltos
  verificados e com orçamento limitado. Um histórico divergente nunca
  é sobrescrito. O recibo identifica um rótulo local, não autoria autenticada.
- Verificação com Git local em fixtures (sem push), teste de concorrência,
  semântica de ancestralidade, regressões de política e matriz. Ver
  `docs/evidence/BYOA-26-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_26_Parcial_Fonte.tar.gz`.
- §13 segue parcial, **10/65**. Priorize entrega local confiável e
  revisão explícita de aprovações, depois rotação, colaboração ao vivo
  e resolução de divergência sem modificar o projeto até revisar.

## BYOA 27 (sexta fatia): segurança e colaboração (§13)

- `mossrail collab approval` mostra a operação destrutiva e seu efeito
  em modo de revisão. A emissão local exige confirmar o SHA-256 da
  revisão exata, revalidada no host, e caixa/chave privadas. Não aplica
  a alteração; RPC/MCP consomem a aprovação sob trava separadamente.
- O provisionador prepara diretório, caixa e chave de uma época nova
  sem tocar na antiga ou ativar sessões. A troca continua explícita.
  O editor real lê o relatório local, não autenticado, sem rede,
  autorização ou exposição de segredos.
- Guia: `docs/APROVACOES-OPERADOR.md`; testes:
  `make test-agent-safety` e `make test-editor-approval-review`.
  Veja `docs/evidence/BYOA-27-SAFETY-PARTIAL.json` e o arquivo fonte
  `../Mossrail_BYOA_27_Parcial_Fonte.tar.gz`.
- §13 segue parcial, **10/65**. Próximo: sessão de colaboração ao vivo
  com identidade vinculada, revisão e proteção de conflitos; depois
  integração Git divergente e avaliação integrada das fronteiras.

## BYOA 28 (sétima fatia): segurança e colaboração (§13)

- Servidor de colaboração local opt-in em IPv4 loopback. O operador fixa
  a cena, política, binário e pin nativo. Credenciais distintas mapeiam
  para atores; o arquivo privado guarda só hashes. O navegador não
  fornece ator/caminho e o host reaproveita a política e o journal.
- No editor real, **Ferramentas → Colaboração local ao vivo** permite
  ler uma cena e preparar uma posição. A observação posterior não
  altera a base de um rascunho. Um conflito não sobrescreve a cena;
  o operador relê antes de montar outra proposta.
- Limites: localhost, uma cena, transformação de posição, nenhuma
  aprovação por HTTP, colaboração remota ou troca silenciosa de base.
  Guia `docs/COLABORACAO-LOCAL-AO-VIVO.md`, gates
  `make test-agent-safety` e `make test-editor-collab-live`.
- Evidência `docs/evidence/BYOA-28-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_28_Parcial_Fonte.tar.gz`. §13 segue parcial,
  **10/65**. Próximo: integração local de históricos divergentes com
  plano e conflito explícitos; depois auditoria das fronteiras do §13.

## BYOA 29 (oitava fatia): segurança e colaboração (§13)

- `mossrail collab merge-plan` compara commits Git soltos por arquivo,
  com base comum explícita e ponta local pinada. O inspetor do editor
  lê apenas metadados e confere o digest. Conflitos e bloqueios ficam
  visíveis; nenhum plano autoriza gravação.
- `merge-verify` verifica candidato criado à parte com dois pais exatos,
  plano revalidado, uma escolha explícita por conflito e mudanças
  independentes preservadas nos caminhos selecionados. Não cria
  objetos e não promove refs; a árvore inteira não é certificada.
- Provas: `make test-agent-safety`, `make test-editor-collab-merge`,
  referência gerada e matriz congelada. Guia
  `docs/INTEGRACAO-GIT-LOCAL.md` e auditoria
  `docs/AUDITORIA-SEGURANCA-13.md`. Evidência
  `docs/evidence/BYOA-29-SAFETY-PARTIAL.json` e arquivo fonte
  `../Mossrail_BYOA_29_Parcial_Fonte.tar.gz`.
- §13 segue parcial, **10/65**. Próximo: revisão integral e escrita CAS
  com atribuição/recuperação, e limites agregados do host. Não trocar
  esses critérios por uma lista de comparações bem-sucedidas.

## BYOA 30 (nona fatia): segurança e colaboração (§13)

- `collab merge-verify --whole-tree` exige revisar todo caminho que
  mudou em qualquer ponta, comprova o resultado exato da árvore
  suportada, verifica todos os blobs resultantes e continua somente leitura.
- `collab merge-promote` mostra relatório local sem gravação. A confirmação
  pelo digest exato refaz a prova sob a trava e promove apenas a ref
  esperada, sem construir objetos, sem push ou reflog. Recibo de terminal
  não autentica a identidade nem substitui journal durável.
- Guia `docs/MERGE-ARVORE-INTEIRA.md`, evidência
  `docs/evidence/BYOA-30-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_30_Parcial_Fonte.tar.gz`. O §13 segue parcial e
  o livro de aceite permanece em **10/65**.
- Próximo: persistência e recuperação de promoção com atribuição
  verificável do host e decisão expressa; fronteira de execução e limites
  agregados em seguida. Preservar o protocolo de trajeto local e prévia.

## BYOA 31 (décima fatia): segurança e colaboração (§13)

- O perfil opcional da promoção Git recebe a autoridade privada do host
  e um journal externo. A revisão vincula ambos ao repositório e à ref;
  uma intenção imutável é sincronizada sob trava antes da troca da
  ponta. O resultado do CAS é outro registro. Sem alteração no modo
  legado; nenhum acesso remoto ou alteração no visual do editor.
- `collab merge-reconcile` inspeciona intenção existente em leitura.
  `--record` registra uma observação original/candidata sob trava,
  sem gravar refs. Ponta desconhecida requer investigação, e não retry.
  A prova injeta falhas antes e depois da publicação, sem simular perda
  real de energia. O ator é rótulo da configuração local, não identidade
  independente ou assinatura.
- Guia `docs/MERGE-JOURNAL-LOCAL.md`, evidência
  `docs/evidence/BYOA-31-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_31_Parcial_Fonte.tar.gz`. O §13 segue parcial,
  **10/65**. Próximo: executor/credenciais separados e limites agregados
  em lançamentos reais; depois completar identidade, rollback e a
  verificação das fronteiras de importadores, sem ampliar sua autoridade.

## BYOA 32 (décima primeira fatia): segurança e colaboração (§13)

- `--isolated-budget` habilita orçamento de RPC/MCP gerenciado com
  política, ator, projeto, engine explícita e pin; não usa executor
  legado se a engine não for válida. Contabiliza 128 quadros, 16 MiB
  por direção e 32 tentativas nativas por sessão (incluindo slots ocupados).
- Duas vagas cooperativas por diretório privado vinculado à identidade
  do workspace. Travas são preexistentes, não herdadas pelo executor. Uma
  vaga é mantida durante a chamada, inclusive em erro, e liberada ao sair.
  O limite não é cgroup e não se aplica ao host/caminhos legados.
- Guia `docs/ORCAMENTO-EXECUTOR-LOCAL.md`, evidência
  `docs/evidence/BYOA-32-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_32_Parcial_Fonte.tar.gz`. O §13 segue parcial,
  **10/65**. Próximo: isolamento agregado do broker/worker com suporte real
  de OS e mapa de fronteiras de importação, mais identidade e rollback Git.

## BYOA 33 (décima segunda fatia): segurança e colaboração (§13)

- `context import-surfaces` cataloga as fronteiras sem abrir o projeto.
  A auditoria por tipo em `context gather` dá SHA-256 e metadados
  limitados de texto, JSON, contêiner PNG ou HTML, sem eco ou execução.
  O contrato de texto legado permanece intacto.
- No Game View, a conferência registra o hash dos bytes originais, nunca
  interpreta o HTML recebido e só entrega o WASM compatível ao player
  isolado. Um novo upload interrompe o jogo anterior antes da validação.
  Sem arte nova ou alteração da aparência alvo.
- Guia `docs/FRONTEIRAS-IMPORTACAO.md`, evidência
  `docs/evidence/BYOA-33-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_33_Parcial_Fonte.tar.gz`. O §13 segue parcial, **10/65**.
  Próximos critérios: testes dos consumidores apenas mapeados, limites
  agregados com suporte do SO, e autoria/rollback Git.

## BYOA 34 (décima terceira fatia): segurança e colaboração (§13)

- `collab merge-rollback` usa a transação gerenciada já concluída e
  o grant do host com permissão de rollback desde a promoção. Valida
  a ponta atual exata, o único pai do corretivo e a igualdade da árvore
  anterior (inclusive os blobs suportados), sem montar commits.
- Revisão não gravadora e aprovação por digest separado. Sob trava
  verifica de novo, grava intenção própria e só então avança a ref
  por CAS. Preserva o merge no histórico e desfechos anteriores.
  Dois corretivos concorrentes produziram um único CAS. A conciliação
  registra a observação de pendência sem mudar refs.
- Guia `docs/ROLLBACK-GIT-LOCAL.md`, evidência
  `docs/evidence/BYOA-34-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_34_Parcial_Fonte.tar.gz`. §13 segue parcial,
  **10/65**. Próximo: atribuição com aprovação verificável separada,
  separação de privilégios e limites agregados do executor; preservar
  as fronteiras importadas e testar consumidores restantes.


## BYOA 35 (décima quarta fatia): segurança e colaboração (§13)

- Grant host Git v2 com chave pública Ed25519. Promoção e correção
  gerenciadas exigem digest exato e recibo próprio fechado ao ator/grant,
  à operação e ao prazo. O modo legado v1 não recebe recibo nem muda.
- Sob as travas, a verificação antecede e sucede a sincronização da
  intenção. A conciliação verifica a prova histórica sem mover refs.
  Atribui a aprovação à chave, não prova autoria da gravação.
- Guia `docs/APROVACAO-GIT-ASSINADA.md`, evidência
  `docs/evidence/BYOA-35-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_35_Parcial_Fonte.tar.gz`. §13 segue parcial,
  **10/65**. Próximos critérios: separação de privilégios, limites do host
  e testes nos consumidores importados restantes.


## BYOA 36 (décima quinta fatia): segurança e colaboração (§13)

- Legado nativo: seleção implícita e referências de projeto exigem
  arquivos regulares sem links. Diretório com JSON presente porém
  inadequado não cai silenciosamente em TOML. A entrada direta continua
  sendo escolha explícita do operador. O ID do kit não é ID de sessão.
- Testes integrados de entrada de projeto, PNG, glTF, grafo nativo,
  contexto, packager e editor real. O efeito válido foi preservado;
  os campos de dados não introduzem comandos nem novos destinos.
- Guia `docs/FRONTEIRAS-IMPORTACAO.md`, evidência
  `docs/evidence/BYOA-36-SAFETY-PARTIAL.json` e fonte
  `../Mossrail_BYOA_36_Parcial_Fonte.tar.gz`. §13 segue parcial,
  **10/65**. Continuação: trilhas restantes, fronteira de host e
  limites agregados verificáveis.


## BYOA 37: métricas (§73), 11/65 aceitos

- `./mossrail metrics report --events FILE` resume os eventos explícitos
  por tarefa e no conjunto. Tempos, tokens, chamadas, sucessos, correções,
  intervenções, regressões, requisitos, notas visuais, bugs, recursos e
  custos são separados com unidades e distinção de ausência.
- Coletor local mede build nativo, bytes do executável, duração,
  memória de pico e quadros headless no Linux. O replay de Ronda Neon
  atingiu o objetivo e o experimento separado confirmou 240 quadros.
  Vazão headless não é FPS renderizado.
- Aceite literal e evidências em `docs/evidence/BYOA-37-METRICS.json`;
  guia `docs/METRICAS-DE-PRODUCAO.md`, fonte
  `../Mossrail_BYOA_37_Fonte.tar.gz`. §13 continua parcial e pode ser
  retomado separadamente. O conjunto de 65 IDs não mudou.


## BYOA 38: Game Design (§62), 12/65 aceitos

- Ficha estruturada de design com mecânicas, regras, objetivos,
  progressão, dificuldade, curvas e metas testáveis via
  `./mossrail design analyze`. Simulação de economia, combate e
  recompensas com probabilidades, distribuições e duração simulada.
- Proposta para Ronda Neon passou em 15 restrições (três dificuldades);
  o replay nativo separado confirmou diálogo e saída em 200 quadros.
  A proposta econômica e de combate não foi instalada no jogo real.
  Arquivos de implementação e testes vinculados a objetivos por hash.
- Guia `docs/GAME-DESIGN.md`, aceite `docs/evidence/BYOA-38-GAME-DESIGN.json`
  e fonte `../Mossrail_BYOA_38_Fonte.tar.gz`. Conjunto original de 65 IDs
  preservado; §13 permanece parcial, sem trabalho novo neste ciclo.


## BYOA 39: Direção artística (§63), 13/65 aceitos

- `./mossrail art-direction render` aplica perfis 2D em render nativo
  com auditoria de PNG, paleta por papel, proporções, câmera, tempo
  de animação, partículas reaproveitando sprite, luz e pós.
- Na Clareira, baseline 480×270 idêntico byte por byte, preset de luz
  separado, três instâncias diagnósticas renderizadas e comparação
  pixel a pixel. Rejeição explícita não publica pasta; fontes e
  artes existentes não mudaram.
- Guia `docs/DIRECAO-ARTISTICA.md`, aceite
  `docs/evidence/BYOA-39-ART-DIRECTION.json` e fonte
  `../Mossrail_BYOA_39_Fonte.tar.gz`. Cenários são revisão CPU 2D,
  não simulação VFX de gameplay, renderização 3D ou aprovação estética.
  Conjunto original de 65 IDs preservado; §13 continua parcial.


## BYOA 40: Level Design (§64), 14/65 aceitos

- `./mossrail level blockout` monta uma cena técnica com módulos em
  grade, elementos e portais; calcula rotas por largura de agente,
  linhas de visão, heatmap, distâncias e distribuição.
- Pátio técnico nativo 272×144, 74 células transitáveis, rota de
  11 passos incluindo portal. O replay de 13 ações confirma
  volumes, checkpoint/retorno, coleta única e objetivo.
  Colisão, perda de visão e caminho desconectado foram testados.
- Guia `docs/LEVEL-BLOCKOUT.md`, aceite
  `docs/evidence/BYOA-40-LEVEL-BLOCKOUT.json` e fonte
  `../Mossrail_BYOA_40_Fonte.tar.gz`. Simulação de design em grade,
  não engine de gameplay para os marcadores. §13 segue parcial.


## BYOA 41: Validação de gameplay (§53), 15/65 aceitos

- `./mossrail gameplay validate` une o gate estático de nível/estados
  de missão, invariantes declarativas de frames e comparações de
  checkpoint/ECS. Detecta violações configuradas, nunca infere ausência
  de falhas fora do modelo e dos roteiros avaliados.
- Ronda Neon nativo: 200 frames contínuos, diálogo do guardião no 19,
  vitória no 178, 100 frames iguais ao restaurar o checkpoint e ECS
  final idêntico. Testes refutam continuação divergente, progresso
  ausente e softlock/impossibilidade do modelo.
- Guia `docs/VALIDACAO-GAMEPLAY.md`, aceite
  `docs/evidence/BYOA-41-GAMEPLAY-VALIDATION.json` e fonte
  `../Mossrail_BYOA_41_Fonte.tar.gz`; §13 literal permanece parcial.


## BYOA 42: Monitoramento de agentes (§51), 16/65 aceitos

- `./mossrail monitor` mantém o mesmo estado local para humanos
  (texto) e agentes (JSON), com agentes/sessões, histórico,
  observações tipadas, fonte por hash e snapshots de cena verificados.
- Execução headless fixa com telemetria vinculada; cancelamento
  comprovado em processo nativo em andamento, sem artefato final.
  Observações não concedem permissão nem aprovam ações.
- Guia `docs/MONITORAMENTO-AGENTES.md`, aceite
  `docs/evidence/BYOA-42-AGENT-MONITOR.json`, fonte
  `../Mossrail_BYOA_42_Fonte.tar.gz`. §13 literal continua parcial.


## BYOA 43: Geração procedural (§33), 17/65 aceitos

- `./mossrail procedural generate` roda Perlin, Simplex, Voronoi,
  autômato celular, BSP e WFC, além de gramática L-system e grafo
  de encontros, loot e missões. Campos numéricos dão informações
  para bioma/material; preview nativo é técnico, sem gerar arte final.
- Laboratório BSP 32×24: 166 células livres e 45 passos de rota.
  Regeneração válida mudou 24 células dentro da seleção e preservou
  732 externas, ecologia e pontos de partida/chegada. Caso que corta
  a rota falha sem mover as âncoras.
- Guia `docs/GERACAO-PROCEDURAL.md`, aceite
  `docs/evidence/BYOA-43-PROCEDURAL.json` e fonte
  `../Mossrail_BYOA_43_Fonte.tar.gz`. §13 literal continua parcial.


## BYOA 44: Ciclo completo (§72), 18/65 aceitos

- `./mossrail cycle review` vincula briefing, arquitetura, design,
  importação, correção em duas versões, inspeção nativa e pacote
  Linux reproduzível. No teste real de Ronda Neon, a versão anterior
  não venceu; a corrigida venceu no quadro 178 e a troca de diálogo
  alterou o render verificado do quadro 60.
- `cycle export` exige digest exato de uma revisão e um arquivo novo;
  no teste, o launcher do pacote extraído reproduziu 200 quadros e
  atingiu o objetivo. Compactação medida; nenhum envio externo.
- Guia `docs/CICLO-DE-PRODUCAO.md`, aceite
  `docs/evidence/BYOA-44-PRODUCTION-CYCLE.json` e fonte
  `../Mossrail_BYOA_44_Fonte.tar.gz`. É um ciclo local verificável,
  não geração automática de um jogo arbitrário ou publicação.


## BYOA 45: Diagnóstico estruturado (§12), 19/65 aceitos

- `./mossrail diagnostics report` normaliza nove domínios,
  registra localização/causa/pilha quando disponíveis, agrupa
  por identidade estável e compara regressões contra baseline.
- Prova com compilador, motor nativo, áudio, assets, traceback
  Python e rede local descartável; observações vinculadas por hash.
  A CLI não executa logs, não publica e não corrige automaticamente.
- Guia `docs/DIAGNOSTICO-ESTRUTURADO.md`, aceite
  `docs/evidence/BYOA-45-STRUCTURED-DIAGNOSTICS.json`
  e fonte `../Mossrail_BYOA_45_Fonte.tar.gz`. §13 segue parcial.


## BYOA 46: Feedback visual (§10), 20/65 aceitos

- `./mossrail feedback capture` reúne screenshots 2D sem janela,
  imagem/recorte exatos, GIF, colisor/cobertura, câmeras, rota e
  prova de iluminação pareada nativa; compara PNG em resolução original.
- `feedback spatial` salva buffers CPU reais de profundidade,
  normais e overdraw. Chromium offline captura editor em desktop e
  retrato e registra a árvore semântica aproximada do DOM.
- Guia `docs/FEEDBACK-VISUAL.md`, aceite
  `docs/evidence/BYOA-46-VISUAL-FEEDBACK.json` e fonte
  `../Mossrail_BYOA_46_Fonte.tar.gz`. O aspecto do editor não mudou.
  §13 segue parcial, e o lote 19–30 segue com 21 a 30 pendentes.


## BYOA 47: IA tradicional de gameplay (§30), 21/65 aceitos

- `./mossrail npc simulate` roda quatro modos de decisão com
  percepção/blackboard, A*, reações, formação, agenda, necessidades
  e GOAP com consumo após chegar ao suprimento.
- Posto de Vigia: guia chegou no tick 6, escolta manteve formação,
  sentinela descansou na janela e evento ouvido atrás da parede
  expirou da memória sem revelar posição atual. Meta desconectada
  não passou. Relatório por tick não altera o jogo nativo.
- Guia `docs/IA-GAMEPLAY.md`, aceite
  `docs/evidence/BYOA-47-GAMEPLAY-AI.json` e fonte
  `../Mossrail_BYOA_47_Fonte.tar.gz`; §13 permanece parcial.


## BYOA 48: Visual scripting (§46), 22/65 aceitos

- `./mossrail visual-script profile` avalia nós tipados,
  funções/subgrafos, repetição limitada e condicionais; entrega
  trace e resultado para animação, material, VFX, comportamento e
  GLSL. Os grafos nativos de eventos existentes mantiveram a paridade.
- O perfil da Onça em Clareira produz X=137→161 e mudou o render
  nativo; shader emitido compilou/vinculou no Mesa. Edição por digest
  e diff estruturado não sobrescrevem originais; ciclo inválido falha.
- Guia `docs/PERFIS-VISUAIS.md`, aceite
  `docs/evidence/BYOA-48-VISUAL-SCRIPTING.json` e fonte
  `../Mossrail_BYOA_48_Fonte.tar.gz`. Nenhuma edição do layout visual.


## BYOA 49: Cinemáticas (§41), 23/65 aceitos

- `./mossrail cinematic render` monta cena nativa offline, com
  câmera em spline, timeline, escolhas, fades, exposição/foco 2D,
  áudio mixado, SRT, eventos e cue de boca por amplitude.
- Clareira: dois ramos de 1.250 ms renderizaram cinco PNGs
  480×270 com WAV real, legendas e eventos distintos; repetir a
  escolha repetiu os bytes. Skip não gera mídia.
- Guia `docs/SEQUENCIADOR-CINEMATICO.md`, aceite
  `docs/evidence/BYOA-49-CINEMATICS.json` e fonte
  `../Mossrail_BYOA_49_Fonte.tar.gz`. Não é publicação, captura
  de voz, player no gameplay nem produção de nova arte.


## BYOA 50: Acessibilidade (§39), 24/65 aceitos

- Player Web opcional, com texto/contraste/filtros, redução de
  movimento, cadência assistida, remapeamento, direção alternável
  e região ao vivo de falantes, sons e transcrições revisadas.
- Chromium offline verificou menus pela árvore semântica, teclado,
  toque/gamepad emulados, preferências e 200 frames WASM/nativos
  equivalentes. O export de entrada e a UI do editor ficam intactos.
- Guia `docs/ACESSIBILIDADE-PORTATIL.md`, aceite
  `docs/evidence/BYOA-50-ACCESSIBILITY.json` e fonte
  `../Mossrail_BYOA_50_Fonte.tar.gz`. Sem certificação clínica,
  dispositivo físico ou promessa de eliminação de todos os flashes.


## BYOA 51: Localização (§40), 25/65 aceitos

- Troca de idioma ao vivo no player Web portátil com fallback, Unicode,
  plurais e valores tipados. Texto RTL/CJK usa shaping do Chromium;
  direções de jogo permanecem físicas. Clipping e ausências são auditáveis.
- Pacotes HTML offline preservam o WASM e usam PNG, WAV PCM e WebM locais.
  O CSV preserva placeholders e plurais sem expor fórmulas.
- Guia `docs/LOCALIZACAO-PORTATIL.md`, aceite
  `docs/evidence/BYOA-51-LOCALIZATION.json` e fonte
  `../Mossrail_BYOA_51_Fonte.tar.gz`. Não há certificação de dispositivo
  físico, fontes embutidas ou mudanças no editor e no player nativo.


## BYOA 52: Gameplay Framework (§25), 26/65 aceitos

- Runner opt-in usa o pawn real da Scene nativa com objetivos, prazo,
  pontuação, habilidades, bloqueio físico de movimento e progressão.
- Ronda Neon vence no tick 178. O respawn volta à posição capturada sem
  retroceder o relógio; coletar de novo no mesmo lugar não duplica XP.
  Plataforma, RPG top-down e roguelike foram testados no motor nativo.
- Guia `docs/GAMEPLAY-FRAMEWORK-NATIVO.md`, aceite
  `docs/evidence/BYOA-52-GAMEPLAY-FRAMEWORK.json` e fonte
  `../Mossrail_BYOA_52_Fonte.tar.gz`. Limite: uma cena e um pawn local,
  sem alterações no editor, rede ou saves entre processos.


## BYOA 53: Animação 2D (§22), 27/65 aceitos

- Sampler nativo com estados, blend 1D, crossfade, camadas e cues. Harpia
  preserva comprimentos da malha/rig e resolve apoio de dois segmentos.
  Retarget mantém dimensões e limites do destino.
- Prévia PNG 320×180 desacopla a sobreposição onion do quadro corrente.
  Timeline no editor e cels temporizados da UI verificados separadamente.
- Guia `docs/ANIMACAO-2D-NATIVA.md`, aceite
  `docs/evidence/BYOA-53-ANIMATION-2D.json` e fonte
  `../Mossrail_BYOA_53_Fonte.tar.gz`. Sem mudança visual do editor,
  arte nova ou instalação automática da animação em gameplay.


## BYOA 54: Analytics e playtesting (§67), 28/65 aceitos

- HTML com consentimento por partida, rotas quantizadas, avaliação, A/B de
  orientação e download exclusivamente local. Parar e abandonar são
  distinguíveis. Ronda Neon passou no Chromium real sem rede ou storage.
- O adaptador nativo registra habilidades e derrotas realmente observadas.
  O agregador JSON/CSV suprime células, rotas e medidas com pouca amostragem;
  não atribui causalidade ou anonimato.
- Guia `docs/PLAYTEST-PORTATIL.md`, aceite
  `docs/evidence/BYOA-54-PLAYTEST-ANALYTICS.json` e fonte
  `../Mossrail_BYOA_54_Fonte.tar.gz`. Sem dados de pessoas, upload ou
  mudança no WASM, editor ou jogo-base.


## BYOA 55: Missões e narrativa (§28), 29/65 aceitos

- Redutor local conecta a interação e a saída reais em Ronda Neon.
  Aceitar a proposta conclui três missões; recusar acrescenta um desvio
  e nova interação com Keeper no tick 280, verificada no motor nativo.
- Diário, códice, escolhas, legendas, português/inglês e voz PCM local
  sem autoplay passaram no player portátil. O HTML não altera WASM.
- Guia `docs/MISSOES-NARRATIVA-PORTATIL.md`, aceite
  `docs/evidence/BYOA-55-NARRATIVE-QUESTS.json` e fonte
  `../Mossrail_BYOA_55_Fonte.tar.gz`. Sem sincronização remota,
  edição de arte ou mudança no desenho do editor.


## BYOA 56: Persistência (§44), 30/65 aceitos

- SQLite privado: perfis, preferências, mundos/entidades/componentes,
  migração, commits assíncronos, deduplicação por bloco e recuperação
  explícita. Gravador não sobrescreve uma cabeça com revisão obsoleta.
- Checkpoint recuperado/exportado em bytes idênticos; 100+100 ticks
  retomados reproduzem a telemetria/ECS dos 200 contínuos. A cópia
  independente valida autorização, CAS e separação local/servidor.
- Cliente HTTPS opcional para host do operador, verificado em TLS local.
  Sem publicação, conta cloud ou netcode de partidas. Guia
  `docs/PERSISTENCIA-VERSIONADA.md`, aceite
  `docs/evidence/BYOA-56-VERSIONED-PERSISTENCE.json` e fonte
  `../Mossrail_BYOA_56_Fonte.tar.gz`.


## BYOA 57: Câmeras (§29), 31/65 aceitos

- Enquadramento 2D nativo validado com o tempo fixo; na sessão Space3D,
  órbita, primeira pessoa, topo, isométrica e trilho renderizam vistas
  reais sem avançar o relógio da simulação.
- A prova mede obstrução, prioridade, mistura, zoom e dois canais em
  split/PiP. Os pixels por canal conferem com o raster nativo independente.
- Guia `docs/CAMERAS-DE-GAMEPLAY.md`, aceite
  `docs/evidence/BYOA-57-CAMERA-DIRECTOR.json` e fonte
  `../Mossrail_BYOA_57_Fonte.tar.gz`. Sem alteração visual do editor ou
  promessa de multiplayer em split screen.


## BYOA 58: CLI (§5), 32/65 aceitos

- Descoberta e schemas cobrem as 28 famílias conceituais. A CLI imprime
  autocomplete estático Bash/Zsh e formatos JSON, JSONL e texto.
- Lotes prevalidados só escrevem quando autorizados, com CAS terminal,
  histórico/reversão e limites/cancelamento em fronteiras seguras.
  Ronda Neon foi exportada localmente com o mesmo hash da revisão.
- Guia `docs/CLI-OPERACOES.md`, aceite
  `docs/evidence/BYOA-58-CLI-OPERATIONS.json` e fonte
  `../Mossrail_BYOA_58_Fonte.tar.gz`. Sem publicação ou execução de
  comandos arbitrários orientada por arquivos importados.


## BYOA 59: Física 2D (§20), 33/65 aceitos

- Solver nativo com convexos/compostos, inércia, sensores, cinemáticos,
  plataformas unidirecionais, forças, molas e cordas. Provas com trajetórias
  e contatos reais; eventos de sensor preservam o tick de transição.
- Shape cast contínuo AABB e CCD de caixas verificados separadamente.
  O renderer/solver complexo não ganha CCD geral. Quinze consultas AABB
  coincidiram com o Godot local, sem extrapolar para toda a física.
- Guia `docs/FISICA-2D-EXTENSOES.md`, aceite
  `docs/evidence/BYOA-59-PHYSICS2D-EXTENSIONS.json` e fonte
  `../Mossrail_BYOA_59_Fonte.tar.gz`. Sem arte nova ou mudança no editor.


## BYOA 60: Navegação (§31), 34/65 aceitos

- A* em malha XYZ autorada e dividida em blocos verificados. Portais,
  escadas declaradas, quatro modos, localização vertical, fluxo reverso,
  máscara de obstáculos e reservas discretas passaram em testes.
- Grade 2D concordou com o oráculo independente e o Godot local em 250
  casos de alcance/custo; não é prova de paridade de malha 3D.
- Guia `docs/NAVEGACAO-MUNDOS.md`, aceite
  `docs/evidence/BYOA-60-WORLD-NAVIGATION.json` e fonte
  `../Mossrail_BYOA_60_Fonte.tar.gz`. Sem mudança no editor ou arte.


## BYOA 61: Cenas e mundos (§4), 35/65 aceitos

- Composição de instâncias com pins, ativação por partição,
  hierarquia entre cenas, grupos/volumes e estado global/parcial.
  Rebase decimal preserva milionésimos próximos à coordenada 10^15.
- Resolvedor 2D e raster Space3D validam o mesmo snapshot. Transição
  demonstra o meio do blend com dois endpoints reais. Prefabs e
  billboards híbridos têm regressões nativas separadas.
- Guia `docs/MUNDOS-ADITIVOS.md`, aceite
  `docs/evidence/BYOA-61-ANCHORED-WORLD.json` e fonte
  `../Mossrail_BYOA_61_Fonte.tar.gz`. Sem editor, arte nova ou publicação.


## BYOA 62: Áudio (§34), 36/65 aceitos

- Mix offline PCM16 estéreo com buses, filtros e efeitos, panorâmica
  espacial, Doppler, atenuação, sidechain, loops e leitura local em blocos.
- Cues da Ronda Neon chegam às amostras exatas; o teste de animação
  reproduz voz sintética de prova local. Saídas determinísticas e
  sem clipping na fixture, sem teste em dispositivo físico.
- Guia `docs/MIXAGEM-ESPACIAL.md`, aceite
  `docs/evidence/BYOA-62-SPATIAL-AUDIO.json` e fonte
  `../Mossrail_BYOA_62_Fonte.tar.gz`. Sem publicação, voz pessoal ou
  mudança no mixer padrão do jogo.

 
## BYOA 63: API local para agentes (§6), 37/65 aceitos

- SDK Python e descoberta versionada de 14 métodos, JSON-RPC/MCP com
  stdio e IPC real entre processos Linux por descritor UNIX conectado.
- Escopo por método, ator fixo, comparação de revisão para resolver disputa
  entre escritores e eventos observáveis com cancelamento cooperativo.
- Guia `docs/SDK-AGENTES-LOCAL.md`, testes `make test-agent-api` e
  aceite `docs/evidence/BYOA-63-LOCAL-AGENT-API.json`. O listener por
  caminho tem smoke separado e exige ambiente que permita bind Unix local.
  Fonte `../Mossrail_BYOA_63_Fonte.tar.gz`; sem publicação.

 
## BYOA 64: Balanceamento (§65), extra fora da meta; total segue 37/65

- Tabelas de combate, progressão e mercado em experimento Monte Carlo
  pareado, com loot teórico, forja, gates, JSON e CSV observáveis.
- No exemplo com 512 trajetórias, mudar o primeiro nó de acerto do
  Assalto elevou a taxa de 84,4238% para 85,9570% sem mexer na Vigília.
  Ambos ficam na fronteira das métricas de vitória, meta e saldo.
- `make test-balance-lab` inclui prova independente do RNG de loot
  no template roguelike. O combate do laboratório não é o runtime.
- Guia `docs/LAB-BALANCEAMENTO.md`, aceite
  `docs/evidence/BYOA-64-BALANCE-LAB.json`, fonte
  `../Mossrail_BYOA_64_Fonte.tar.gz`. Sem publicação.

 
## BYOA 65: Pipeline de assets (§36), 38/65 aceitos

- Plano fechado, referências fixadas por SHA, reimportação transitiva,
  cache verificado, perfil e proveniência. Fonte não é sobrescrita.
- RGBA conserva pixels de origem; miniatura separada e PCM16 local.
  Ingestão estrutural não promete renderização universal nem codecs de
  opções futuras. Exportação por blocos e bundle determinístico testados.
- Guia `docs/PIPELINE-ASSETS.md`, aceite
  `docs/evidence/BYOA-65-ASSET-PIPELINE.json`, fonte
  `../Mossrail_BYOA_65_Fonte.tar.gz`. Sem publicação ou arte nova.

 
## BYOA 66: Controladores (§24), 39/65 aceitos

- Course runner de movimento cinemático em coordenadas inteiras,
  navegando rampas, degraus, plataformas móveis e volumes.
- Colisão varrida observável, input por tick, subida de saliências,
  buffers e controle aéreo, forma baixa e poses de câmera por modo.
- Essa biblioteca está disponível pela CLI; templates existentes não
  migraram para ela. Regressão nativa separada manteve o legado.
- Guia `docs/CONTROLADORES.md`, aceite
  `docs/evidence/BYOA-66-CHARACTER-CONTROLLERS.json`, fonte
  `../Mossrail_BYOA_66_Fonte.tar.gz`. Sem publicação ou arte nova.

 
## BYOA 67: Shaders e materiais (§19), 40/65 aceitos

- Grafo GLSL ES/core v1 com inclusões fechadas, UBO, textura, preview
  com leitura de dois pixels e compute real por SSBO em Mesa software.
- Recarga de receita por comparação e troca; recompila ambos os destinos
  e mantém o último preview/export válido se uma edição falhar.
- Guia `docs/SHADERS-MATERIAIS.md`, aceite
  `docs/evidence/BYOA-67-SHADERS-MATERIAIS.json`, fonte
  `../Mossrail_BYOA_67_Fonte.tar.gz`. Não é GPU nativa do jogo legado.

 
## BYOA 68: Simulação de gameplay (§11), 41/65 aceitos

- Faixas headless nativas com teclado, mouse, controle, toque e entrada
  virtual normalizados; fila sintética de atraso/perda e cursor por tick.
- Ronda Neon completa o objetivo no tick 178 sem perdas. Partir do
  checkpoint no tick 100 reproduz todos os frames e o ECS final, com
  e sem a perturbação do exemplo. Não é uma prova de multiplayer real.
- Guia `docs/SIMULACAO-GAMEPLAY.md`, aceite
  `docs/evidence/BYOA-68-GAMEPLAY-SIM.json`, fonte
  `../Mossrail_BYOA_68_Fonte.tar.gz`. Não publicado.

 
## BYOA 69: Profiler do runtime (§55), 42/65 aceitos

- Captura opt-in por fase com CPU/RSS de processo e amostras de threads.
  Headless e offscreen preservam a telemetria original sem mistura com a
  captura; timeline e flame folded usam tempo exclusivo.
- Timer OpenGL de software verifica execução de uma carga conhecida,
  separado das métricas de hardware. Gates de orçamento e baseline
  apontam regressões e exigem carga comparável.
- Guia `docs/PROFILER-RUNTIME.md`, aceite `docs/evidence/BYOA-69-PROFILER.json`
  e fonte `../Mossrail_BYOA_69_Fonte.tar.gz`. Sem publicação.

 
## BYOA 70: Arena ficcional (§26), 43/65 aceitos

- Arena determinística por ticks, guardas, cargas, combos e recursos,
  contato varrido 2D/3D, área e cura, relatório de state hash.
- Hitstop estende apresentação; trilha de cues aciona PCM real do mixer
  em duas posições exatas. Sem prova de netcode ou arte nova.
- Guia `docs/ARENA-COMBATE.md`, aceite
  `docs/evidence/BYOA-70-FANTASY-ARENA.json`, fonte
  `../Mossrail_BYOA_70_Fonte.tar.gz`. Sem publicação.

 
## BYOA 71: Partículas e VFX (§35), 44/65 aceitos

- Grafo determinístico com emissores, colisões varridas, sub-emissores,
  LOD, limites, trilhas e dados de flipbook/luz/densidade.
- A integração inteira comparou exatamente 110 passos com Mesa por
  software. A trilha real da arena disparou efeitos nos ticks 11/15.
- Guia `docs/PARTICULAS-VFX.md`, aceite
  `docs/evidence/BYOA-71-PARTICLE-VFX.json` e fonte
  `../Mossrail_BYOA_71_Fonte.tar.gz`. Nenhuma arte de produção criada.

 
## BYOA 72: Fluxos ECS (§3), 45/65 aceitos

- Ondas de consultas nativas paralelas com lotes atômicos, relações e
  recursos de autoria, observadores e índice de assinaturas refletidas.
- Snapshot seletivo reimportado e réplica reconstituída de delta
  estrutural, incluindo geração reciclada. Não é transporte de rede.
- Guia `docs/ECS-FLUXOS.md`, aceite `docs/evidence/BYOA-72-ECS-FLOW.json` e
  fonte `../Mossrail_BYOA_72_Fonte.tar.gz`. Nenhuma publicação.

 
## BYOA 73: Animação 3D (§23), 46/65 aceitos

- Clipes, blend de estados, máscaras, retarget, restrições de cadeia,
  skin C++ e deformação facial por nota/morph no tempo.
- Ragdoll PBD de dois elos, importação de take TRS e stream comprimido
  seletivo com instâncias em fases distintas. Sem arte ou sensor físico.
- Guia `docs/ANIMACAO-3D-FLUXOS.md`, aceite
  `docs/evidence/BYOA-73-ANIMACAO-3D.json`, fonte
  `../Mossrail_BYOA_73_Fonte.tar.gz`. Não publicado.

 
## BYOA 74: Iluminação 3D (§16), 47/65 aceitos

- Raios CPU para iluminação em receptores 3D, bake de lightmaps, sombras
  de quatro tipos de luz, cascatas diagnósticas, ambiente, fog e exposição.
- Parede bloqueia completamente luz pontual e parte da luz de área,
  com 228 raios observados. Testes independentes medem reflexos, emissivo
  e mudança dia/noite. Não é prova de GPU ou pipeline nativo de render.
- Guia `docs/ILUMINACAO-3D.md`, aceite `docs/evidence/BYOA-74-ILUMINACAO-3D.json`,
  fonte `../Mossrail_BYOA_74_Fonte.tar.gz`. Sem arte nova ou publicação.

 
## BYOA 75: Produção artística (§37), 48/65 aceitos

- Recorte exato de pixels RGBA, atlas, caixas alfa e intercâmbio de frames
  em Aseprite JSON e de camadas em OpenRaster.
- Blender headless validado com CSG, LOD (28→12), UV/tangentes/normais e
  amostras de textura/luz. Não foi teste das GUIs Aseprite/Krita.
- Guia `docs/OFICINA-ARTE-INTEROP.md`, aceite
  `docs/evidence/BYOA-75-OFICINA-ARTE.json`, fonte
  `../Mossrail_BYOA_75_Fonte.tar.gz`. Arte original preservada.

## BYOA 76: Terreno regional (§32), 49/65 aceitos

- Campo coerente, costura LOD real, edição de borda, descarte/reload e restauração comprovados.
- Clima em ticks, parâmetros atmosféricos, vegetação e água numéricos; sem física contínua, fluidos ou rendering volumétrico.
- Guia `docs/MUNDOS-ABERTOS.md`, aceite `docs/evidence/BYOA-76-OPEN-WORLD.json`, fonte `../Mossrail_BYOA_76_Fonte.tar.gz`.

## BYOA 77: Interface de jogos (§38), 50/65 aceitos

- HUD declarativo Web offline, modal/abas/foco, lista virtual, atlas bitmap/SDF e projeção diegética.
- Chromium verificado com toque e controle emulados e safe area simulada por CSS. Player portátil com o WASM anterior manteve a tela do jogo e a UI simultaneamente.
- Guia `docs/INTERFACE-JOGOS.md`, aceite `docs/evidence/BYOA-77-INTERFACE-JOGOS.json`, fonte `../Mossrail_BYOA_77_Fonte.tar.gz`.

## BYOA 78: Sistema de build (§58), 51/65 aceitos

- Seis perfis, build nativo completo em debug e headless, reuso comprovado, prova cross ELF32 e reprodução byte a byte do probe.
- Pacote USTAR/gzip Ed25519, inspeção ELF/WASM, depuração ELF separada e verificações adversariais offline.
- Sem execução em i686/ARM64, Windows ou macOS, publicação ou distribuição hospedada.
- Guia `docs/SISTEMA-DE-BUILD.md`, aceite `docs/evidence/BYOA-78-SISTEMA-BUILD.json`, fonte `../Mossrail_BYOA_78_Fonte.tar.gz`.

## BYOA 79: Componentes reutilizáveis (§69), 52/65 aceitos

- 28 tipos opcionais e composição de dois exemplos: expedição de gestão e rota de entregas.
- Definições custom sem código, rollback, revisão/checkpoint, slot CAS e quadros ordenados em socket local.
- Câmera alimentada por nove amostras reais da engine; sem renderer novo ou serviço multiplayer na Internet.
- Guia `docs/COMPONENTES-REUTILIZAVEIS.md`, aceite `docs/evidence/BYOA-79-COMPONENTES.json`, fonte `../Mossrail_BYOA_79_Fonte.tar.gz`.

## BYOA 80: Renderização 2D/2.5D (§14), 53/65 aceitos

- Sprites e atlas, três tilemaps, batching GLES com três materiais e
  equivalência byte a byte com o CPU em 29 instâncias numa chamada.
- Máscaras/recorte/blend, luz e sombras com normais, camadas/altura,
  linhas/polígonos/efeitos, pós-processamento e render em Full HD nativo.
- 129.600 pixels do quadro nativo da Clareira preservados em dois passes.
  Mesa software foi verificado; não foi teste de GPU física, Web ou APK.
- Guia `docs/RENDERIZACAO-2D.md`, aceite `docs/evidence/BYOA-80-RENDERIZACAO-2D.json`, fonte `../Mossrail_BYOA_80_Fonte.tar.gz`.

## BYOA 81: Ferramentas especializadas (§50), 54/65 aceitos

- 25 fluxos conectam autoria e diagnósticos aos produtores reais, com jobs
  tipados e recibos importados no painel local.
- Chromium desktop/móvel emulado testou edição de célula, timeline e
  inspeção de passes. Resultado é gerado externamente pela CLI local, sem
  servidor, sem mudanças no original e sem publicação.
- Guia `docs/FERRAMENTAS-ESPECIALIZADAS.md`, aceite
  `docs/evidence/BYOA-81-FERRAMENTAS-ESPECIALIZADAS.json`, fonte
  `../Mossrail_BYOA_81_Fonte.tar.gz`.

## BYOA 82: Otimização local (§56), 55/65 aceitos

- Dez fluxos de antes/depois. Pool de 40 posições, 29 integrações físicas
  evitadas, quatro chamadas instanciadas GLES e HLOD 2D pixel-exato.
- Streaming manteve a entrega com 9→4 leituras; codecs sem perda,
  adaptação direta de resolução, partículas/HUD e cache de precompilação.
- Pacote reduzido por grafo de dependências declarado; não apaga fonte.
- Guia `docs/OTIMIZACAO-LOCAL.md`, aceite `docs/evidence/BYOA-82-OTIMIZACAO-LOCAL.json`, fonte `../Mossrail_BYOA_82_Fonte.tar.gz`.

## BYOA 83: Segurança e colaboração (§13), 56/65 aceitos

- ACL real, quarentena inerte, cota de staging e limites Linux por processo.
- Dois agentes tentaram editar a mesma revisão; um commit em cada rodada,
  outro recusado e revisor sem escrita. Restaurar snapshot exige operação separada.
- Promoção Git assinada e árvore verificadas em ambiente local descartável.
- Guia `docs/GOVERNANCA-LOCAL.md`, aceite `docs/evidence/BYOA-83-GOVERNANCA-LOCAL.json`, fonte `../Mossrail_BYOA_83_Fonte.tar.gz`.

## BYOA 84: Regras de arquitetura (§75), 57/65 aceitos

- Gate local liga 15 regras a recibos verificáveis de interfaces públicas,
  artefatos, escopo de leitura, edição/reversão, medições e build.
- O build WebAssembly novo foi reproduzido no Game View do editor offline;
  200 frames tiveram estado, RGBA e blocos PCM iguais ao replay nativo.
- Guia `docs/ARQUITETURA-VERIFICAVEL.md`, aceite
  `docs/evidence/BYOA-84-ARQUITETURA-VERIFICAVEL.json`, fonte
  `../Mossrail_BYOA_84_Fonte.tar.gz`. Sem publicação.

## BYOA 85: Princípios fundamentais (§1), 58/65 aceitos

- Sem fornecedor: CLI/RPC/SDK/MCP com a mesma revisão candidata. Editor
  offline validou mudança e undo; execução automatizada sem GUI.
- JSON, TOML e manifesto chegam ao mesmo objetivo em 200 quadros,
  telemetria e ECS byte a byte; pacote editável reaberto sem tocar o motor.
- Jobs paralelos determinísticos, economia de bytes sem estimar tokens,
  sandbox pinado, documentação sincronizada e cache reproduzível.
- Guia `docs/FUNDACAO-AI-NATIVE.md`, aceite `docs/evidence/BYOA-85-FUNDACAO-AI-NATIVE.json`,
  fonte `../Mossrail_BYOA_85_Fonte.tar.gz`.

## BYOA 86: Núcleo nativo (§2), 59/65 aceitos

- Novo ponto de entrada nativo: passo fixo e variável, pausa independente,
  ordem de comandos, snapshots e retomada conferidos com 200 ticks de Ronda Neon.
- Pool/arena/SSE2 e fallback em teste nativo; NEON e configuração em ELF ARM64
  compilado sem alegar execução em hardware. Recursos recarregados sem alterar
  snapshots anteriores; regras e módulos são de dados.
- Guia `docs/NUCLEO-NATIVO.md`, aceite `docs/evidence/BYOA-86-NUCLEO-NATIVO.json`,
  fonte `../Mossrail_BYOA_86_Fonte.tar.gz`.

## BYOA 87: Renderização 3D headless (§15), 60/65 aceitos

- Uma prova integrada em fonte extraída verificou forward, Forward+ e deferred.
  Os dois modos com a mesma luz tiveram RGBA16F idêntico. Compute submeteu 8 de
  20 registros de meshlet; Hi-Z retirou um objeto sem alterar pixels.
- Geometria virtual avançou de 12 para 48 índices visíveis conforme a câmera,
  com páginas pinadas, cache de texturas residente, transparência, vidro, água,
  decalques e volumetria. Rota separada de pele difunde somente o AOV difuso.
- Terreno autorado e malha skin/morph do native chegaram ao renderer. Duas
  câmeras geraram PNG P3 e dois destinos SDL dummy. Sem hardware físico
  verificado, sem ray/path tracing nessa rota opcional e sem publicação.
- Guia `docs/RENDERIZACAO-3D.md`, aceite `docs/evidence/BYOA-87-RENDERIZACAO-3D.json`,
  fonte `../Mossrail_BYOA_87_Fonte.tar.gz`. Validação por um cenário integrado
  na conclusão, sem repetir a bateria a cada ajuste. Restam §§52,59,61,68,74.

## BYOA 88: CI/CD sem deploy (§61), 61/65 aceitos

- Um cenário integrado compilou com GCC 14 em staging isolado, executou as
  três regressões nativas, comprovou restore exato e conferiu o candidato de
  release local com ELF, fonte, versão, changelog e checksums.
- Workflows para PR/push e candidato por tag, com duas versões de GCC
  declaradas, ações pinadas e permissão somente leitura. Inspecionados
  localmente; não executados no GitHub. Pendências de licenças impedem
  promoção. Nenhum deploy/publicação.
- Guia `docs/CI-CD.md`; recibo `docs/evidence/BYOA-88-CI-CD.json`; fonte
  `../Mossrail_BYOA_88_Fonte.tar.gz`. Restam §§52,59,68,74.

## BYOA 89: Templates por gênero (§68), 62/65 aceitos

- Catálogo e scaffold públicos para 40 starters; 37 demos venceram de
  verdade e três bases C++ foram criadas, validadas e reproduzidas.
- Dez replays Space3D; sete templates multiplayer por dois peers locais,
  com persistência verificada por checkpoint exato após retomar. Nenhuma
  arte nova, dispositivo físico ou servidor público envolvido.
- Guia `docs/TEMPLATES-GENEROS.md`, aceite `docs/evidence/BYOA-89-TEMPLATES-GENEROS.json`,
  fonte `../Mossrail_BYOA_89_Fonte.tar.gz`. Restam §§52,59,74.

## BYOA 90: Framework de testes (§52), 63/65 aceitos

- A estrutura unifica física baseada em propriedades, execução nativa, raster/
  áudio, web/UI/localização/acessibilidade, rede Unix, save, estresse e gcov.
- O grupo Chromium passou após informar o binário local; apenas esse grupo foi
  reaberto, não a bateria. Implementados binding USB Android/verificação do
  recibo e coletor HTML offline; a execução física permanece não verificada.
- Guia `docs/FRAMEWORK-TESTES.md`; recibo `docs/evidence/BYOA-90-FRAMEWORK-TESTES.json`;
  fonte `../Mossrail_BYOA_90_Fonte.tar.gz`. Dispositivo físico permanece
  pendente como verificação, não como execução alegada. Restam §§59,74.

## BYOA 91: Rotas de plataformas (§59), 64/65 aceitos

- Matriz, rotas locais verificáveis e handoffs para SDKs externos. Linux,
  APK existente, navegador Canvas2D, Vulkan software e o scaffold Apple
  entram num cenário integrado; rotas não verificadas não são portas
  nativas certificadas. Guia `docs/PLATAFORMAS.md`.
- Aceite único verificou ELF Linux local, Vulkan software, Web Canvas2D,
  assinatura v2 do APK existente, shell Apple e rotas Windows/Deck offline.
  SDKs, GPUs/aparelhos e consoles externos não foram certificados.
  Recibo `docs/evidence/BYOA-91-PLATAFORMAS.json`, fonte
  `../Mossrail_BYOA_91_Fonte.tar.gz`. Resta §74 benchmark.

## BYOA 92: Benchmark de agentes (§74), 65/65 aceitos no escopo combinado

- Nove cargas congeladas, comparação estrita de recibos e orçamento
  medido sem imputar tokens. O runner local não inventa rodada de agente
  em Unity/Unreal e não publica externamente. Guia `docs/BENCHMARK-AGENTES.md`.
- Um cenário consolidado verificou starters locais, arte/áudio/UI/portabilidade,
  seis casos Godot/Mossrail e o comparador recusando recibo de host distinto.
  Unity/Unreal e equivalência do agente nos quatro não foram executados.
- Recibo `docs/evidence/BYOA-92-BENCHMARK-AGENTES.json`, guia
  `docs/BENCHMARK-AGENTES.md`, fonte `../Mossrail_BYOA_92_Fonte.tar.gz`.
  O lote original termina aqui. Studio Grade e paridade Pixelorama ficam separados.
