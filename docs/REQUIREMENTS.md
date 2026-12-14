# Registro dos 75 tópicos da Mossrail

Fonte normativa: [MOSSRAIL_SPECIFICATION.md](../MOSSRAIL_SPECIFICATION.md). A cópia incluída é o documento integral, sem cortes. O [registro JSON](REQUIREMENTS.json) guarda a contagem da meta original e as evidências por critério. Esta matriz não substitui os detalhes de cada tópico. **Parcial** quer dizer que uma parte tem implementação identificável, não que o tópico foi aceito. **Pendente** não recebe crédito de implementação nesta auditoria.

**Marco BYOA 04:** o [ECS](ECS.md) também guarda os NPCs e plataformas. A rodada acrescentou [inspeção visual](VISUAL-PROBE.md), [verificação de cenas empacotadas](SCENE-BUNDLE-VERIFY.md), [analytics local](PLAYTEST-METRICS.md), [Monte Carlo de loot](LOOT-BALANCE.md) e [benchmark nativo](NATIVE-BENCHMARK.md).

**Marco BYOA 05:** a [localização Web](LOCALIZATION.md) passa a cobrir plural, formatação, fallback por escrita, RTL, pseudolocalização e auditoria programática. O tópico 40 continua parcial.

**Marco BYOA 06:** [colisores autorais e replay físico local](SCENE-PHYSICS-PREVIEW.md) com CLI/RPC/MCP na mesma revisão. O editor preserva os colisores e altera a colocação por transformação. Sem mudança na contagem de tópicos aceitos.

**Marco BYOA 07:** a [partida contínua 2D](RUNTIME-SCENE-COLLIDERS.md) passa a carregar colisores estáticos de um grafo autoral, com camada/máscara e telemetria ECS. Nenhum tópico foi encerrado integralmente.

**Marco BYOA 08:** trabalho independente em paralelo ampliou auditoria/diffs/watch, índice semântico, combate determinístico, GOAP, inventário, missões, localização nativa e provas de aceitação. Missões e inventário têm transação conjunta no Web. O inventário (tópico 27, fora da lista original congelada) avançou de pendente para parcial.

**Marco BYOA 09:** checkpoints nativos, grafo tipado, gate de level design, validação de arte e kit de migração/lock. O interpretador restrito abriu cobertura parcial no tópico 45, fora dos 65 originalmente parciais.

**Marco BYOA 10:** a estrutura de projetos (§71) passa o [aceite por cláusula](evidence/BYOA-10-PROJECT-STRUCTURE.json): projeto novo/migrado, documentos e pastas normativos, lock verificável e execução nativa pela raiz ou manifesto. O player Web portátil recebe grafo e integração de missões/inventário enquanto saldos e objetivos se mantêm determinísticos ao reproduzir entradas. Os tópicos amplos de scripting e gameplay seguem parciais.

**Marco BYOA 11:** integração de execução nativa do grafo, cápsula de replay, exploração controlada de estados de missão, gate por pose e auditoria do aceite. Nenhum dos tópicos amplos adicionais foi fechado nesta rodada.

**Marco BYOA 12:** fechamento do tópico 70, estrutura da engine, com índice navegável, guias e namespaces concretos. O pacote passa o [gate da seção 70](evidence/BYOA-12-ENGINE-STRUCTURE.json), incluindo verificação de paridade do build, MCP local e replay nativo.

**Marco BYOA 13:** tópico 66 aceito com [prova integral do fluxo de produção local](evidence/BYOA-13-PRODUCTION.json).

**Marco BYOA 14:** tópico 54 aceito com [gate visual integrado](evidence/BYOA-14-VISUAL-QUALITY.json). Não implica novo desenho do editor, backend GPU ou Android físico.

**Marco BYOA 15:** tópico 48 aceito com [prova do editor funcional](evidence/BYOA-15-EDITOR-INTERFACE.json), sem afirmar redesign completo de arte ou teste em dispositivo físico.

**Marco BYOA 16:** [autoria de cenas 2D](EDITOR-SCENE-AUTHORING.md): transformações, encaixe, organização, seleção, terreno e prévias no editor. O §49 segue parcial.

**Marco BYOA 17:** tópico 49 aceito com [prova por cláusula](evidence/BYOA-17-SCENE-EDITING.json), edição espacial nativa, instâncias ligadas e efeitos e volumes em execução.

**Marco BYOA 18:** tópico 57 aceito com [prova de replay e falhas](evidence/BYOA-18-REPLAY-BUGS.json). Gravação, cursor em checkpoint, comparação, reprodução mínima e recibos de falha.

**Marco BYOA 19:** tópico 8 aceito com [prova de documentação para agentes](evidence/BYOA-19-AGENT-DOCS.json). Referência automática, contratos, diagnósticos e receitas verificadas na CLI.

**Marco BYOA 20:** tópico 9 aceito com [prova de contexto enxuto](evidence/BYOA-20-TOKEN-EFFICIENCY.json). A medição é em bytes UTF-8, não tokens efetivamente cobrados.

**Marco BYOA 21:** tópico 7 aceito com [prova integrada do índice semântico](evidence/BYOA-21-SEMANTIC-UNDERSTANDING.json).

**Contagem oficial:** 10 completos, 58 parciais, 7 pendentes. **Alvo congelado: 10/65.** O conjunto original dos 65 tópicos é preservado na [matriz JSON](REQUIREMENTS.json), mesmo quando tópicos anteriormente pendentes ganham cobertura parcial.

Ordem de dependência: integrar ECS e núcleo → firmar runtime 2D e paridade editor/CLI → sistemas de produção e testes → renderização e física 3D → mundos, rede e plataformas → comparativos de jogos completos. Nada disso reduz o escopo final; publicação e acesso a plataformas fechadas continuam condicionados a autorização e credenciais oficiais.

A diretriz de geração visual é obrigatória para novas interfaces e novos assets. Nesta entrega não foi criada nem alterada arte: as provas visuais apenas renderizam cenas preexistentes com a engine.

| Nº | Tópico | Estado | Cobertura identificada | O que falta |
| --- | --- | --- | --- | --- |
| 1 | Princípios fundamentais | Completo | Fluxo local sem fornecedor com CLI/RPC/SDK/MCP, edição independente do motor, custódia editável, compatibilidade, jobs paralelos determinísticos e compilação incremental. | [Recorte e prova](evidence/BYOA-85-FUNDACAO-AI-NATIVE.json). |
| 2 | Núcleo da engine | Completo | Kernel nativo com relógios, pausa seletiva, jobs e mensagens, arena/SIMD, reflexão e checkpoints, snapshots VFS, recarga e módulos declarativos. | [Recorte e prova](evidence/BYOA-86-NUCLEO-NATIVO.json). |
| 3 | Entity Component System (ECS) | Completo | ECS nativo tipado e refletido, sistemas por ondas, lotes, estados e recursos, observação, índice de arquétipos, seleção e replicação por delta verificada. | [Recorte e prova](evidence/BYOA-72-ECS-FLOW.json). |
| 4 | Cenas e mundos | Completo | Composição local de fragmentos 2D/3D com referências cruzadas, partições, precisão decimal e estado parcial; adaptadores nativos e prefabs/híbridos legados verificados. | [Recorte e prova](evidence/BYOA-61-ANCHORED-WORLD.json). |
| 5 | CLI completa | Completo | CLI local com 28 famílias mapeadas, ferramentas tipadas, formatos e autocomplete, operações em lote prevalidado com CAS e export local verificado. | [Recorte e prova](evidence/BYOA-58-CLI-OPERATIONS.json). |
| 6 | API universal para agentes | Completo | SDK Python, catálogo versionado, IPC UNIX por descritor conectado, stdio JSON-RPC/MCP, eventos de revisão canceláveis, escopo por método e concorrência CAS validados. | [Recorte e prova](evidence/BYOA-63-LOCAL-AGENT-API.json). |
| 7 | Compreensão semântica | Completo | Índice de símbolos C/C++, documentação, cenas/ECS e recursos com diagnóstico em escopo explícito, revisões, deltas e atualização incremental. | Não infere uso dinâmico em projetos fora do recorte. |
| 8 | Documentação para agentes | Completo | Índice e contratos versionados, guias por módulo, referência CLI/RPC/MCP, custos/efeitos e receitas executáveis verificadas. | Funcionalidades futuras não aparecem como implementadas. |
| 9 | Eficiência de tokens | Completo | Seleção por campos, páginas e deltas fixados à revisão, cache privado, lotes de contexto, documentação com linhas e métricas por tarefa. | Não estima cobrança nem tokens de um modelo específico. |
| 10 | Feedback visual | Completo | Frames e gravação nativos offscreen, overlays, comparação exata, buffers CPU 3D e capturas de UI/semântica em Chromium. | [Recorte e prova](evidence/BYOA-46-VISUAL-FEEDBACK.json). |
| 11 | Simulação de gameplay | Completo | Simulação headless em faixas nativas, cinco entradas virtuais, inspeção de ticks e eventos, atraso/perda determinísticos e replay com checkpoint verificado. | [Recorte e prova](evidence/BYOA-68-GAMEPLAY-SIM.json). |
| 12 | Diagnóstico estruturado | Completo | Diagnósticos normalizados por domínio, localização e pilha controladas, documentação, agrupamento reproduzível e comparação com baseline. | [Recorte e prova](evidence/BYOA-45-STRUCTURED-DIAGNOSTICS.json). |
| 13 | Segurança e colaboração | Completo | Políticas e importação inerte, limites Linux e staging pinado, concorrência CAS com atribuição, revisão de recuperação e atestado local Ed25519. | [Recorte e prova](evidence/BYOA-83-GOVERNANCA-LOCAL.json). |
| 14 | Renderização 2D | Completo | Render 2D/2.5D offline por passes com atlas, tilemaps, composição, luz e normais, vetor/efeitos, texturas e batching GLES, com integração RGBA nativa. | [Recorte e prova](evidence/BYOA-80-RENDERIZACAO-2D.json). |
| 15 | Renderização 3D | Completo | Mossrail render3d headless: forward, Forward+, deferred, compute/meshlets, LOD e páginas virtuais, materiais e efeitos, HDR/estéreo e destinos SDL. | [Recorte e prova](evidence/BYOA-87-RENDERIZACAO-3D.json). |
| 16 | Iluminação | Completo | Bake e probes 3D por raios CPU, sombras e cascatas, ambiente panorâmico, um salto indireto, reflexão, neblina e exposição com orçamento. | [Recorte e prova](evidence/BYOA-74-ILUMINACAO-3D.json). |
| 17 | Pós-processamento | Pendente | None | Pipeline de pós-processamento e antialiasing, escalabilidade e efeitos. |
| 18 | APIs gráficas | Pendente | None | Abstração de GPU e backends Vulkan/DX12/Metal/WebGPU. |
| 19 | Shaders e materiais | Completo | Grafo GLSL v1, biblioteca, UBO/textura, variantes, preview RGBA e compute SSBO em GLES/desktop Mesa; recarga CAS e exportação por estágio. | [Recorte e prova](evidence/BYOA-67-SHADERS-MATERIAIS.json). |
| 20 | Física 2D | Completo | Física 2D nativa: formas convexas/compostas, sensores, plataformas cinemáticas e unidirecionais, molas/cordas e shape cast contínuo AABB, com regressões independentes. | [Recorte e prova](evidence/BYOA-59-PHYSICS2D-EXTENSIONS.json). |
| 21 | Física 3D | Pendente | None | Corpos, colisores e constraints 3D validados, performance e debug. |
| 22 | Animação 2D | Completo | Animação 2D nativa de autoria com rig e deformação, blend por estados, camadas, IK, retarget e onion skin; timeline e controles UI verificados. | [Recorte e prova](evidence/BYOA-53-ANIMATION-2D.json). |
| 23 | Animação 3D | Completo | Fluxo 3D com blends/máscaras/retarget, IK por cadeias, ragdoll de dois elos, skinning nativo, morph/visemas, takes e stream de poses. | [Recorte e prova](evidence/BYOA-73-ANIMACAO-3D.json). |
| 24 | Controladores de personagens | Completo | Biblioteca e runner cinemático 2D/3D de percursos, ações, rampas/apoios, plataformas, janelas de salto, câmera e varredura de movimento externo. | [Recorte e prova](evidence/BYOA-66-CHARACTER-CONTROLLERS.json). |
| 25 | Gameplay Framework | Completo | Framework local ligado ao loop nativo com objetivos, pontuação, spawn/respawn, habilidades, efeitos, tags, progressão e testes nos três gêneros. | [Recorte e prova](evidence/BYOA-52-GAMEPLAY-FRAMEWORK.json). |
| 26 | Combate | Completo | Arena ficcional por ticks com volumes 2D/3D, recursos, defesas, combos, projéteis, área/cura, hash de replay e feedback ligado ao mixer. | [Recorte e prova](evidence/BYOA-70-FANTASY-ARENA.json). |
| 27 | Inventário e equipamentos | Parcial | Inventário Web/Node por transação: slots, peso, stacks, equipamento, durabilidade, moedas, crafting, snapshot versionado e recompensas de missão. O bridge portátil recebe interação e chegada da engine, valida as transações e preserva a simulação. | Loot/drop e integração nativa, lojas, baús, trocas, saves duráveis e replicação. |
| 28 | Missões e narrativa | Completo | Redutor compartilhado para narrativa e replay nativo, missões em três tipos e ramificações guiadas por eventos, diário/codex e interface Web de escolhas localizadas, legendas e mídia local. | [Recorte e prova](evidence/BYOA-55-NARRATIVE-QUESTS.json). |
| 29 | Câmeras | Completo | Direção de câmeras 3D com cinco modos, projeções, colisão, prioridades e janelas split/PiP reais, junto ao enquadramento/trilhos 2D nativos. | [Recorte e prova](evidence/BYOA-57-CAMERA-DIRECTOR.json). |
| 30 | IA tradicional de gameplay | Completo | Simulação ficcional 2D de NPCs com percepção, quatro modos de decisão, necessidades/rotinas GOAP, A*, formação e debug verificável. | [Recorte e prova](evidence/BYOA-47-GAMEPLAY-AI.json). |
| 31 | Navegação | Completo | Grade A* 2D nativa e malha convexa 3D offline de tiles verificados, portais, enlaces de nível, modos, obstáculos e fluxo/multidão discretos, com diagnóstico. | [Recorte e prova](evidence/BYOA-60-WORLD-NAVIGATION.json). |
| 32 | Terrenos e mundos abertos | Completo | Terreno regional com campo procedural, edição esparsa, malha LOD costurada, cache, checkpoint, clima e vegetação programáveis. | [Recorte e prova](evidence/BYOA-76-OPEN-WORLD.json). |
| 33 | Geração procedural | Parcial | Geração procedural limitada em templates roguelike, cenas e sons. | Biblioteca geral de algoritmos, restrições e preview incremental. |
| 34 | Áudio profissional | Completo | Mixer de produção PCM offline com espacialização 2D/3D, buses/DSP, leitura em blocos, eventos de gameplay/animação, voz WAV local e síntese/MML nativa preservada. | [Recorte e prova](evidence/BYOA-62-SPATIAL-AUDIO.json). |
| 35 | Partículas e VFX | Completo | Grafo VFX CPU com emissões, colisões, sub-emissores, presets, LOD, trilhas e preview; execução inteira verificada em Mesa e cues da arena. | [Recorte e prova](evidence/BYOA-71-PARTICLE-VFX.json). |
| 36 | Pipeline de assets | Completo | Importação e reimportação em lote por hash, perfis, cache e dependências, RGBA/PCM e ingestão estrutural, thumbnails, recibos por bloco e bundles verificados. | [Recorte e prova](evidence/BYOA-65-ASSET-PIPELINE.json). |
| 37 | Produção artística | Completo | Fluxo artístico local de recorte/atlas RGBA e intercâmbio Aseprite/OpenRaster; CSG/LOD/UV/TBN e bake amostral via Blender, ligado a módulos existentes. | [Recorte e prova](evidence/BYOA-75-OFICINA-ARTE.json). |
| 38 | Interface de jogos | Completo | Interface declarativa Web offline, navegação e widgets acessíveis, HUD diegético, atlas bitmap/SDF, inspeção e integração no player C++/WASM. | [Recorte e prova](evidence/BYOA-77-INTERFACE-JOGOS.json). |
| 39 | Acessibilidade | Completo | Player Web portátil com acessibilidade opcional, preferências, remapeamento, assistência, legendas, filtros e verificação semântica em Chromium real. | [Recorte e prova](evidence/BYOA-50-ACCESSIBILITY.json). |
| 40 | Localização | Completo | Catálogo e troca de idioma ao vivo no player Web portátil, auditoria de clipping/ausências, mídia localizada offline e CSV de ida e volta. | [Recorte e prova](evidence/BYOA-51-LOCALIZATION.json). |
| 41 | Cinemáticas | Completo | Sequencer offline de cena com trilho, tempo, efeitos, áudio/legendas, lip cues, escolha explícita de ramo, skip e exportação determinística. | [Recorte e prova](evidence/BYOA-49-CINEMATICS.json). |
| 42 | Rede | Pendente | None | Rede de gameplay autoritativa, replicação, criptografia e teste de perda de pacotes. |
| 43 | Serviços multiplayer | Pendente | None | Serviços multiplayer e self-hosting da engine; não confundir com jogos isolados. |
| 44 | Persistência | Completo | Slots nativos e SQLite com migração v1→v2, fila assíncrona, uso incremental por chunks, backups explícitos e sincronização autorizada, separação dos dados locais e do servidor. | [Recorte e prova](evidence/BYOA-56-VERSIONED-PERSISTENCE.json). |
| 45 | Scripting | Parcial | Interpretador declarativo restrito para eventos, sinais, tipos e aritmética via CLI. O player Web opt-in executa o interpretador do grafo sobre eventos de cada quadro C++/WASM. Interpretador C++ v1 integra os mesmos bindings ao loop nativo por flag explícita, sem scripts arbitrários. | Linguagem/bindings de outros runtimes, depuração com breakpoint/watch/LSP, SDK, módulos externos, corrotinas e recarga. |
| 46 | Visual scripting | Completo | Eventos nativos e perfis de grafos tipados para animação, material, VFX, comportamento e shaders, com avaliação, edição/diff e prova real dos adaptadores. | [Recorte e prova](evidence/BYOA-48-VISUAL-SCRIPTING.json). |
| 47 | Plugins | Pendente | None | Sistema de plugins, permissões, manifests, dependências e ABI. |
| 48 | Interface principal | Completo | Editor offline: Cena/Prévia/Jogo executável, comandos pesquisáveis, opções de painéis, multi-edição e restauração. Interações e regressões verificadas em Chromium com build WASM real e export validado no motor. | Editor local; edição avançada de cenas e ferramentas especializadas permanecem nos tópicos próprios. |
| 49 | Edição de cenas | Completo | Autoria 2D, local/global, pivô, encaixe, grupos/instâncias, seleção, medidas, terreno, 3D espacial e efeitos/volumes no runtime. | Rig, terreno físico avançado e ferramentas especializadas pertencem aos tópicos correspondentes. |
| 50 | Ferramentas especializadas | Completo | Painel offline e CLI de 25 ferramentas especializadas com jobs tipados, edição não destrutiva, backends reais e inspeção de quadros, tabelas e dependências. | [Recorte e prova](evidence/BYOA-81-FERRAMENTAS-ESPECIALIZADAS.json). |
| 51 | Monitoramento de agentes | Parcial | Transações com recibo por ator e revisão, auditoria, diffs sem mídia e monitoramento curto de mudanças de uma cena em CLI/RPC/MCP. | Dashboard compartilhado, sessões de agentes, histórico além de cenas, logs/aprovações e cancelamento. |
| 52 | Framework de testes | Completo | Framework QA com sete grupos locais, física por propriedades, navegador, Unix/save, estresse e gcov; suporte a recibos de hardware, sem verificação física. | [Recorte e prova](evidence/BYOA-90-FRAMEWORK-TESTES.json). |
| 53 | Validação de gameplay | Parcial | Invariantes em telemetria nativa e comparação de execuções reais por tick, entidade e campo (docs/REPLAY-COMPARE.md). Gate CLI de objetivos/checkpoints em grade estática com A* e visibilidade, validado em Ronda Neon e regressão de parede. Gate de fatos e portas declara casos impossíveis e ramos sem saída, com percurso mínimo. Regressão Chromium reproduz missão bloqueada por capacidade. | Catálogo amplo, exploração automática de estados, análise de missões e checkpoints do runtime real. |
| 54 | Qualidade visual | Completo | Comparação PNG de referência, contratos de cenas e pixels de visibilidade, pré-voo de shaders, inspeção do editor real em três perfis e paridade de RGBA Linux/Chromium/WASM, todos em gate local integrado. | Escopo de QA; substituição de arte, renderer GPU e validações físicas são distintos. |
| 55 | Profiler | Completo | Profiler local nativo opt-in de fases, CPU/RSS/threads, raster/áudio, timer OpenGL software, timeline/flame folded e gates comparáveis. | [Recorte e prova](evidence/BYOA-69-PROFILER.json). |
| 56 | Otimização | Completo | Comparações headless de pool, culling, batching GLES, HLOD, compressão, prefetch/cache, qualidade adaptativa, sleep, redes virtuais e pruning de pacote. | [Recorte e prova](evidence/BYOA-82-OTIMIZACAO-LOCAL.json). |
| 57 | Replay e bugs | Completo | Gravação portátil, reprodução, inspeção de estado e snapshots, navegação por checkpoint, exportação mínima e captura de exit/sinal/timeout com pins. | Depuração de instruções, rede e crash dumps não fazem parte do fluxo local. |
| 58 | Build System | Completo | Build nativo e cross de prova, seis perfis, cache verificável, reproducibilidade por conteúdo, pacote Ed25519 e inspeção ELF/WASM com símbolos separados. | [Recorte e prova](evidence/BYOA-78-SISTEMA-BUILD.json). |
| 59 | Plataformas | Completo | Matriz e rotas de entrega com ELF Linux, WASM/Canvas, WebGPU opcional, APK WebView, Vulkan CPU, handoff Apple, validação PE/ARM e OpenXR; não é certificação de portas. | [Recorte e prova](evidence/BYOA-91-PLATAFORMAS.json). |
| 60 | Distribuição | Pendente | None | Integrações de lojas, patching, consentimento, distribuição quando autorizada. |
| 61 | CI/CD | Completo | Workflows GitHub sem deploy, build local isolado, validação PR e cache exato, inventário de dependências/licenças, benchmark e candidatos SemVer verificáveis. | [Recorte e prova](evidence/BYOA-88-CI-CD.json). |
| 62 | Game Design | Parcial | Gates de produção e regras de projeto declarativas. | Ferramentas de design/rastreabilidade, economia e curvas de progressão. |
| 63 | Direção artística | Parcial | Guia de arte e arquivos de direção, revisão e composição. Gate de regras de arte nos PNGs originais da Clareira: dimensões, paleta, alpha, origem declarada e hash. Regras opt-in de coerência de folha checam conteúdo, margem e contato com pivô em oito poses originais. | Integração com autoria/importador, consistência além de PNG e revisão composicional/de procedência. |
| 64 | Level Design | Parcial | Editor de cenas, tilemap, grid, replay e A* de alcançabilidade. Gate da grade top-down analisa rota nativa, checkpoints de design e linha de visão. Busca limitada em nível estático inclui fatos, ações e portas com percursos de vitória/perda. | Blockout geral, volumes, heatmaps, rotas dinâmicas de NPC, checkpoints reais e navegação por corpo em movimento. |
| 65 | Balanceamento | Completo | Laboratório de balanceamento A/B com tabelas, curvas, Monte Carlo, combate, progressão, loot, economia, crafting, dominância por métricas, CSV e gates. | [Recorte e prova](evidence/BYOA-64-BALANCE-LAB.json). |
| 66 | Produção | Completo | Plano de produção v1 com roadmap, marcos, tarefas, dependências, decisões, problemas, riscos e qualidade. Progresso por CLI, rastreabilidade por requisito, arquivo, prova e commit Git local. Troca externa por JSON/CSV em prévia revisável. | Aceite do fluxo local; CI/integração hospedada e distribuição pertencem a outros escopos. |
| 67 | Analytics e playtesting | Completo | Playtest local opcional e consentido, captura de eventos/células, avaliação e comparação agregada A/B com supressão de baixa cobertura, exportação JSON e CSV. | [Recorte e prova](evidence/BYOA-54-PLAYTEST-ANALYTICS.json). |
| 68 | Templates por gênero | Completo | Catálogo de 40 starters 2D/3D/estratégia/veículos/multiplayer, regras editáveis, replay Space3D e sessão local persistente. | [Recorte e prova](evidence/BYOA-89-TEMPLATES-GENEROS.json). |
| 69 | Componentes reutilizáveis | Completo | 28 componentes locais opcionais com transações, composição e extensão declarativas, checkpoint, integração de câmera e transporte local de quadros. | [Recorte e prova](evidence/BYOA-79-COMPONENTES.json). |
| 70 | Estrutura da engine | Completo | Sete documentos e 20 namespaces canônicos do repositório, com fontes e limites descobríveis e compatibilidade dos caminhos antigos. Pacote extraído verificado, com fontes nativas e build equivalentes e execução validada. | Aceite estrutural; capacidades dos subsistemas têm seus próprios tópicos. |
| 71 | Estrutura dos jogos | Completo | Kit cria ou migra o layout normativo, arquivos de design e categorias de assets; sela fontes sem alterações; CLI nativa abre o manifesto ou raiz e preserva a compatibilidade com projetos legados. | Aceite limitado à estrutura da seção 71; distribuição e outros sistemas permanecem em seus próprios tópicos. |
| 72 | Ciclo completo | Parcial | Fluxo comprovado de editar, validar, renderizar e testar uma cena local. | Ciclo completo de produção para jogos de múltiplos gêneros e distribuição autorizada. |
| 73 | Métricas | Parcial | Benchmark offline nativo mede mediana e hashes em navegação, física e gameplay. | GPU, memória, custo e ciclos reais de produção de agentes. |
| 74 | Mossrail Agent Benchmark | Completo | Protocolo de benchmark com nove cenários, identidade e orçamento, baselines reais Mossrail/Godot e comparação de recibos equivalentes; sem métricas inventadas de Unity/Unreal. | [Recorte e prova](evidence/BYOA-92-BENCHMARK-AGENTES.json). |
| 75 | Regras de arquitetura | Completo | Gate local de 15 regras com provas da API/CLI/Editor, inspeção seletiva, transações, runtime e distribuição WebAssembly revalidada. | [Recorte e prova](evidence/BYOA-84-ARQUITETURA-VERIFICAVEL.json). |
