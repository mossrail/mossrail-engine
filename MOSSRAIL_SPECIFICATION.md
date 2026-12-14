# Mossrail Engine — Especificação técnica

**AI-Native Game Engine — Bring Your Own Agent (BYOA)**

> Your agent. Your vision. Your game.

Documento de visão e requisitos propostos, não uma declaração de funcionalidades implementadas. A Mossrail deve permitir que agentes externos como Codex e Claude Code instalem a engine e desenvolvam, testem, depurem, otimizem e distribuam jogos profissionais. A inteligência pertence ao agente externo; a engine fornece infraestrutura. Não exige chatbot, LLM, assinatura de IA ou serviço de nuvem próprio.

# Parte I — Fundação e arquitetura

## 1. Princípios fundamentais
- AI Native desde o núcleo; independência de modelos e fornecedores; funcionamento local e offline.
- Paridade funcional entre editor, CLI e API; nenhuma operação essencial exclusivamente gráfica.
- Arquitetura modular, extensível, orientada a dados, paralela e determinística quando necessário.
- Segurança por padrão, compatibilidade retroativa, compilação incremental, baixo consumo de recursos e tokens.
- Documentação sincronizada, propriedade integral dos projetos pelo usuário, desenvolvimento sem modificar o núcleo da engine.

## 2. Núcleo da engine
- Ciclo de vida, game loop, fixed e variable timestep, interpolação, escala temporal e pausa seletiva.
- Job system, thread pool, tarefas assíncronas, eventos, mensagens e comandos.
- Alocadores especializados, memory pools, object pooling, detecção de vazamentos, SIMD, x86-64 e ARM64.
- Serialização, reflexão, registro de tipos, componentes e sistemas, identificadores persistentes.
- Recursos, carregamento assíncrono, sistema virtual de arquivos, configuração, logging, recuperação de falhas, dependências, abstração de plataformas e dispositivos, módulos, plugins e hot reload.

## 3. Entity Component System (ECS)
- Entidades leves, componentes orientados a dados, sistemas independentes, arquétipos, consultas eficientes, processamento em lote e paralelo.
- Hierarquia, relacionamentos, componentes compartilhados, personalizados e dinâmicos, tags, filtros, observadores e eventos de alteração.
- Entidades persistentes e temporárias, instanciação e destruição em massa, command buffers, snapshots, serialização seletiva, replicação.
- Inspeção em tempo real, consultas semânticas, validação e visualização de dependências.

## 4. Cenas e mundos
- Cenas 2D, 3D, híbridas, aninhadas, aditivas; transições, streaming, world partition, divisão espacial, origin rebasing e alta precisão.
- Prefabs, variantes, instâncias, templates, subcenas, camadas, grupos e volumes.
- Objetos persistentes, referências entre cenas, estados globais, salvamento parcial, carregamento seletivo, validação, diffs e edição incremental.

# Parte II — Infraestrutura AI Native

## 5. CLI completa
Exemplos conceituais de comandos:

```bash
mossrail init my-game --template 2d
mossrail inspect
mossrail query
mossrail scene
mossrail entity
mossrail component
mossrail asset
mossrail material
mossrail shader
mossrail animation
mossrail physics
mossrail audio
mossrail ui
mossrail input
mossrail terrain
mossrail navigation
mossrail script
mossrail test
mossrail simulate
mossrail capture
mossrail replay
mossrail profile
mossrail validate
mossrail diagnose
mossrail build
mossrail export
mossrail package
mossrail docs
```

- JSON, JSON Lines, texto compacto, modos silencioso, detalhado e não interativo.
- Códigos de saída, erros estruturados, autocomplete, descoberta de comandos, schemas, validação prévia.
- Operações em lote, transações, dry run, paginação, filtros, seleção de campos, limites de resposta, cancelamento, timeouts, relatórios, histórico, idempotência, rollback e versionamento.

## 6. API universal para agentes
- SDK, API local, IPC, JSON-RPC, MCP por stdio, eventos em tempo real.
- Descoberta de capacidades, tipos, componentes, sistemas e recursos; schemas e contratos de entrada/saída.
- Validação, versionamento, permissões granulares, sessões isoladas, múltiplos agentes, concorrência, conflitos, cancelamento e notificações.
- MCP opcional: arquivos e terminal devem continuar suficientes.

## 7. Compreensão semântica
- Grafos de entidades, componentes, sistemas, dependências, recursos e referências.
- Índices de símbolos, funções, classes, eventos, cenas, assets e documentação.
- Busca por nome, tipo, propriedade, relacionamento e finalidade; metadados e resumos estruturados.
- Identificação de recursos não utilizados, referências quebradas, ciclos, incompatibilidades e alterações recentes; consultas incrementais e atualização automática.

## 8. Documentação para agentes
- AGENTS.md global e por módulo, llms.txt, referência completa, Markdown e JSON, documentação modular e versionada.
- Exemplos executáveis mínimos e avançados, receitas, guias por gênero, arquitetura, otimização, depuração, migração, segurança e publicação.
- Schemas de componentes, arquivos, eventos e comandos; catálogo de erros, efeitos colaterais, custos computacionais, alternativas a APIs obsoletas, testes de exemplos e geração automática.

## 9. Eficiência de tokens
- Consultas seletivas, respostas compactas, paginação, filtros, resumos hierárquicos, IDs estáveis, deltas, diffs, cache e índices locais.
- Documentação sob demanda, descoberta seletiva de ferramentas, operações em lote, compressão de logs, agrupamento de erros, limites de contexto, referências a arquivos e linhas, métricas por tarefa.

## 10. Feedback visual
- Screenshots de tela, regiões, cenas, câmeras e UI; sequências de frames, gravação, renderização offscreen e headless.
- Comparação visual, regressão, resoluções e proporções variadas; overlays de colisores, hitboxes, iluminação, profundidade, normais, navegação, overdraw e limites.
- Metadados de objetos visíveis, coordenadas de tela, elementos ocultos e árvore de UI. A interpretação cabe ao agente externo.

## 11. Simulação de gameplay
- Simulação de teclado, mouse, controle, toque e dispositivos virtuais; execução frame a frame, acelerada, lenta, pausa e avanço.
- Sementes aleatórias, inspeção de variáveis, entidades, estados e eventos; registro e replay de inputs, checkpoints e restauração.
- Múltiplos jogadores, latência, perda de pacotes, simulações em massa e testes sem renderização.

## 12. Diagnóstico estruturado
```json
{
  "code": "MR_PHYSICS_014",
  "severity": "error",
  "message": "Dynamic body has no collider",
  "entity": "player",
  "scene": "forest",
  "component": "Rigidbody2D",
  "file": "scenes/forest.scene",
  "suggested_actions": ["Add Collider2D", "Change body type to static"],
  "documentation": "physics/rigidbody2d"
}
```
- Stack traces, localização, códigos estáveis, causas, sugestões e documentação.
- Diagnósticos de compilação, execução, renderização, física, áudio, rede, assets e desempenho; agrupamento, reprodução e regressões.

## 13. Segurança e colaboração
- Permissões por projeto, ferramenta, diretório e operação; sandbox, isolamento, proteção de credenciais e arquivos externos.
- Limites de CPU, memória, armazenamento e execução; aprovação de operações destrutivas, auditoria, transações, snapshots e rollback.
- Concorrência, conflitos, bloqueio seletivo, revisões, branches, Git, atribuição por agente e proteção contra instruções maliciosas em arquivos importados.

# Parte III — Renderização

## 14. Renderização 2D
- Sprites, atlases, batching, sheets, slicing, pixel perfect, pixel snapping, tilemaps animados, isométricos e hexagonais, autotiling, terrain rules.
- Parallax, camadas, profundidade, ordenação Y, máscaras, clipping, blend modes, luzes, sombras, normal maps, materiais e shaders.
- Partículas, trails, linhas, decals, render textures, câmeras, pós-processamento, arte vetorial, alta resolução, pixel art e 2.5D.

## 15. Renderização 3D
- PBR, forward, forward+, deferred, render graph, compute shaders, GPU-driven rendering, instancing, frustum/occlusion/distance culling.
- LOD, HLOD, mesh e texture streaming, virtual textures, geometria virtualizada, meshlets.
- Materiais opacos, transparentes, translúcidos, emissivos, anisotrópicos, subsurface scattering, clear coat, cabelo, pele, tecido, vidro, água e vegetação.
- Decals, terrenos, skeletal meshes, morph targets, volumetria, estéreo, ray tracing e path tracing opcionais, HDR, espaços de cor, múltiplas câmeras e monitores.

## 16. Iluminação
- Luzes direcionais, pontuais, spot e área; ambiente, IBL, GI, iluminação indireta, dinâmica e estática.
- Baking, lightmaps, light probes, reflection probes, volumetria, sombras dinâmicas e suaves, cascaded shadow maps, contact shadows, AO, SSR, reflexões planares e ray tracing.
- Sky lighting, exposição automática, hora do dia, emissivos e orçamento de iluminação.

## 17. Pós-processamento
- Bloom, motion blur, depth of field, color grading, tone mapping, vignette, film grain, aberração cromática, lens flare, SSAO, SSR.
- TAA, FXAA, MSAA, upscaling temporal, resolução dinâmica, sharpening, dithering, CRT, pixel art, distorções, LUTs, volumes e efeitos personalizados.
- FSR, DLSS e XeSS opcionais conforme suporte e licenças.

## 18. APIs gráficas
- Vulkan, DirectX 12, Metal, WebGPU e backends de compatibilidade.
- Abstração gráfica, VRAM, pipeline e shader cache, compilação assíncrona, perfis, detecção de GPU, fallbacks, escalabilidade mobile e desktop, diagnóstico.

## 19. Shaders e materiais
- Linguagem documentada, shader graph, compute, instâncias e variantes, parâmetros, uniform/storage buffers, texturas parametrizadas, includes e bibliotecas.
- Funções reutilizáveis, validação, compilação multiplataforma, hot reload, erros, preview, materiais procedurais, templates, importação/exportação e grafos estruturados.

# Parte IV — Física, animação e personagens

## 20. Física 2D
- Corpos estáticos, dinâmicos e cinemáticos; colisores retangulares, circulares, poligonais e compostos; triggers, sensores, raycasts, shape casts, CCD.
- Fricção, restituição, gravidade, forças, impulsos, juntas, molas, cordas, plataformas móveis e unidirecionais, character controllers, camadas, máscaras, eventos e debug.

## 21. Física 3D
- Corpos rígidos, estáticos e cinemáticos; box, sphere, capsule, convex, mesh, compound e heightfield colliders.
- Triggers, ray/sphere/capsule casts, constraints, joints, ragdolls, veículos, suspensão, tecido, soft bodies, cordas, destruição, buoyancy e campos de força.
- Fricção, restituição, CCD, multithread, timestep configurável, eventos, debug, precisão e perfis de desempenho.

## 22. Animação 2D
- Sprites, sheets, clips, timeline, keyframes, esqueletos, deformação, IK, blend trees, state machines, transições, eventos, layers, animação procedural, propriedades, curvas, UI, onion skin, preview e retargeting.

## 23. Animação 3D
- Skeletal animation, clips, blending, blend spaces/trees, state machines, layers, additive, masks, root motion, montages, events e notifies.
- IK/FK, full-body IK, posicionamento de pés e mãos, look-at, motion matching, retargeting, procedural, física, ragdoll blending, facial, morph targets, lip sync, expressões, multidões, compressão, streaming, motion capture, inspeção de poses e validação.

## 24. Controladores de personagens
- Primeira/terceira pessoa, top-down, side-scroller, isométrico, 2D/3D; caminhar, correr, saltar, agachar, deslizar, escalar, nadar, voar, dash, wall jump/slide, grappling, mantling e vaulting.
- Rampas, escadas, plataformas móveis, aceleração, desaceleração, controle aéreo, coyote time, jump buffering, câmera, root motion, knockback, estados e parâmetros.

# Parte V — Gameplay reutilizável

## 25. Gameplay Framework
- Game modes/states, player states, controllers, pawns, regras, spawn, respawn, checkpoints, objetivos, vitória/derrota, pontuação, timers, cooldowns.
- Tags, eventos, efeitos, atributos, status, buffs/debuffs, habilidades, progressão, níveis, XP, skill trees, perks, facções, equipes, relacionamentos e reputação.

## 26. Combate
- Vida, energia, mana, stamina, escudos, armaduras, resistências, tipos de dano, hitboxes/hurtboxes, ataques corpo a corpo e à distância, projéteis, hitscan.
- Combos, bloqueio, esquiva, parry, ataques carregados, knockback, stagger, invulnerabilidade, target lock, assistência de mira, recuo, área de efeito.
- Feedback, hitstop, camera shake, números de dano, multiplicadores, críticos, friendly fire, integração com animação, áudio e partículas; testes de regras.

## 27. Inventário e equipamentos
- Slots, stacks, capacidade, peso, equipamentos, armas, armaduras, consumíveis, acessórios, raridades, durabilidade, modificadores, crafting, receitas, loot tables, drop rates, baús, lojas, trocas, moedas, economia, coleta, ordenação, filtros, comparação, persistência e replicação.

## 28. Missões e narrativa
- Missões principais, secundárias, opcionais, encadeadas e ramificadas; objetivos, pré-requisitos, recompensas, condições e gatilhos.
- Diálogos em árvore e condicionais, escolhas, consequências, variáveis, flags, relacionamentos, reputação, codex, diário, legendas, narração, localização e validação de caminhos, referências e acessibilidade de missões.

## 29. Câmeras
- 2D/3D, ortográfica, perspectiva, primeira/terceira pessoa, isométrica, top-down, follow, smoothing, damping, bounds, dead zones, shake, zoom, colisão, blending, prioridades, cinematográficas, virtuais, split screen, picture-in-picture, tracking, framing e transições.

# Parte VI — NPCs e mundos

## 30. IA tradicional de gameplay
- FSM, HFSM, behavior trees, utility AI, GOAP, blackboards, decision trees, steering, percepção, visão, audição, memória, ameaças, alvos, patrulha, perseguição, fuga, busca, cobertura, grupos, formações, planejamento, rotinas, agendamento, necessidades, relacionamentos, reações e debug de decisões.

## 31. Navegação
- A*, navmesh, grids, graphs, links, off-mesh links, 2D/3D, múltiplos níveis, dinâmica e incremental, obstáculos, avoidance, multidões, flow fields, smoothing, custos de terreno, voo, água, veículos, mundos abertos, alcançabilidade, validação e debug.

## 32. Terrenos e mundos abertos
- Heightmaps, sculpting, pintura, layers, materiais, LOD, streaming, procedural, biomas, montanhas, vales, cavernas, rios, lagos, oceanos, estradas e trilhas.
- Vegetação, florestas, distribuição e instancing, vento, interação, clima, dia/noite, estações, neblina, nuvens, atmosfera, precipitação, água, world partition, regiões e persistência.

## 33. Geração procedural
- Terrenos, mapas, dungeons, cavernas, cidades, estruturas, vegetação, biomas, níveis, encontros, loot, missões por regras, texturas e materiais.
- Perlin, Simplex, Voronoi, cellular automata, WFC, L-systems, BSP, grafos e restrições; seeds, validação, regeneração seletiva, preview, distribuição e diversidade.

# Parte VII — Áudio e arte

## 34. Áudio profissional
- 2D/3D, espacial, listeners, sources, buses, mixers, grupos, volume, pan, pitch, Doppler, atenuação, occlusion, obstruction.
- Reverb, echo, delay, chorus, distortion, EQ, compression, limiting, filtros, sidechain, ducking.
- Música dinâmica/adaptativa, transições, crossfade, loops, streaming, randomização, variações, sincronização com animação e gameplay, voice-over, procedural, vozes simultâneas, níveis, clipping e integrações profissionais.

## 35. Partículas e VFX
- CPU/GPU, emitters, burst, contínua, eventos, superfícies, volumes, gravidade, turbulência, vento, forças, colisões, sub-emitters, trails, ribbons, animação, iluminação, volumetria e flipbooks.
- Fogo, fumaça, água, poeira, magia, impacto, clima, VFX graph, curvas, eventos, LOD, orçamentos, preview e representação estruturada.

## 36. Pipeline de assets
- Importação/reimportação automática e em lote, conversão, compressão, otimização, thumbnails, metadados, IDs, duplicatas, recursos ausentes, dependências, bundles, streaming, cache.
- Importadores/exportadores personalizados, configurações por plataforma e tipo, validação, versionamento, licenças, origem, autoria, modificações, Git LFS, tamanho e memória.

| Categoria | Formatos desejáveis |
|---|---|
| Imagens | PNG, JPEG, WebP, BMP, TGA, TIFF, SVG |
| Texturas | DDS, KTX2, EXR, HDR |
| Modelos | glTF, GLB, OBJ, FBX quando suportado, USD |
| Áudio | WAV, OGG, FLAC, MP3, Opus |
| Fontes | TTF, OTF, WOFF2 |
| Dados | JSON, YAML, TOML, CSV |
| Mapas | TMX, LDtk e próprios |
| Animações | glTF, BVH e próprios |
| Vídeo | MP4, WebM conforme codecs |

## 37. Produção artística
- Editores de sprites, slicing, atlases, tilemaps, tilesets, curvas, gradientes, materiais, shaders, partículas, terrenos, vegetação, iluminação, animação e colisores.
- Composição, construção modular, geometria básica, CSG, simplificação, LOD, normais, tangentes, UVs, baking de texturas e iluminação.
- Integrações programáticas com Blender, Aseprite, Krita e ferramentas externas de geração de assets; não é necessário reconstruí-las.

# Parte VIII — UI, acessibilidade e cinematografia

## 38. Interface de jogos
- UI declarativa e por componentes, canvas, containers, flex/grid, anchors, margins, padding, responsividade.
- Botões, labels, inputs, text areas, checkboxes, radio, sliders, dropdowns, scroll, barras, tooltips, modais, janelas, abas, listas virtualizadas, tabelas, ícones, imagens e máscaras.
- Temas, estilos, animações, transições, teclado, controle, toque, drag/drop, rich text, font atlases, SDF, UI 3D/diegética, HUD, safe areas, DPI, resoluções e inspeção programática.

## 39. Acessibilidade
- Remapeamento, múltiplos dispositivos, legendas, identificação de falantes e sons, tamanho de texto, contraste, daltonismo, redução de movimento e flashes, desligar shake/blur.
- Dificuldade, assistências, alternativas a ações repetitivas e prolongadas, menus acessíveis, tecnologias assistivas e testes.

## 40. Localização
- Arquivos, chaves, idiomas, fallback, plurais, números, datas, moedas, Unicode, RTL, idiomas asiáticos, shaping, font fallback.
- Imagens, áudio e vídeo localizados, troca em runtime, traduções ausentes, texto cortado, pseudolocalização, importação/exportação e placeholders.

## 41. Cinemáticas
- Timeline, sequencer, tracks, keyframes, câmeras, animação, áudio, eventos, VFX, diálogos, luzes, personagens e objetos.
- Transições, fades, câmeras cinematográficas, rails, splines, DOF, foco, exposição, letterboxing, legendas, lip sync, interatividade, ramificações, skip, replay determinístico e exportação/render offline.

# Parte IX — Multiplayer e persistência

## 42. Rede
- Cliente-servidor, P2P quando adequado, servidores dedicados e listen, autoridade, replicação de entidades/componentes, RPC, mensagens confiáveis e não confiáveis.
- Serialização, compressão, deltas, snapshot interpolation, prediction, reconciliation, lag compensation, rollback, interest management, relevancy, banda, reconexão, tempo, desconexões, migração de host.
- Criptografia, autenticação, validação no servidor, rate limiting e diagnóstico.

## 43. Serviços multiplayer
- Lobbies, salas, matchmaking, convites, grupos, amigos, presença, chat, voz por integração, rankings, estatísticas, espectadores, replays, sessões privadas/públicas, administração, moderação, denúncias, bloqueio, cross-play, cross-progression e self-hosting opcional.

## 44. Persistência
- Save/load, autosave, slots, checkpoints, incremental, assíncrono, serialização de entidades/componentes/mundos, migração, versionamento, integridade, recuperação, backups, cloud saves opcionais, configurações, preferências, perfis, multiplayer, bancos de dados, proteção e separação local/servidor.

# Parte X — Programação e extensibilidade

## 45. Scripting
- APIs tipadas, linguagem principal documentada, bindings, compilação incremental, hot reload, debugging, breakpoints, watches, stack traces, reflexão, eventos, corrotinas, async/await, segurança de memória.
- Scripts de gameplay, editor, ferramentas, importadores, testes, builds e servidores; sandbox, módulos, APIs estáveis, análise estática, lint, formatter, LSP, autocomplete, geração de bindings, tipos e docs.

## 46. Visual scripting
- Grafos de eventos, funções, comportamento, gameplay, animação, shaders, materiais e VFX; nós personalizados, subgrafos, variáveis, tipos, condições, loops, eventos, funções, debug, inspeção, validação, ciclos, representação textual, edição programática, diffs e conversão para código quando viável.

## 47. Plugins
- SDK, API, manifestos, semver, dependências, resolução, lockfiles, registro, instalação CLI/local/Git, atualização, remoção, compatibilidade, permissões, assinatura e integridade.
- Extensões de runtime, editor, importação, exportação, renderização, física, áudio, gameplay e agentes; documentação e descoberta.

# Parte XI — Editor visual

## 48. Interface principal
- Scene/Game View, Hierarchy, Inspector, Asset/Project Browser, Console, terminal, toolbar, menus, command palette, busca, abas, docking, painéis flutuantes, layouts, workspaces, monitores, temas, atalhos, multisseleção, multiedição, drag/drop, menus contextuais, undo/redo, histórico, autosave e recuperação.

## 49. Edição de cenas
- Gizmos, posição, rotação, escala, transformações locais/globais, pivôs, grid/vertex/surface snapping, alinhamento, distribuição, grupos, duplicação, instanciação, seleção por região/tipo, isolamento, bloqueio, ocultação, medidas, splines, volumes, terrenos, colisores e previews de luz, áudio, animação e partículas.

## 50. Ferramentas especializadas
- Animation Editor/Graph, Shader, Material, VFX, Audio Mixer, Terrain, Tilemap, UI, Dialogue, Quest, Behavior Tree, Navigation, Cinematic Sequencer, Input, Physics/Network Debugger, Profiler, Memory Profiler, Frame Debugger, Render Graph Viewer, Build/Package Manager, Localization, Data Table e Asset Dependency Viewer.

## 51. Monitoramento de agentes
- Agentes e sessões, operações, arquivos, entidades, componentes, imports, testes, erros, propostas, alterações aplicadas, diffs, histórico, aprovações, cancelamento, snapshots, conflitos e logs. Humanos e agentes compartilham o estado do projeto.

# Parte XII — Qualidade e otimização

## 52. Framework de testes
- Unitários, integração, sistemas, componentes, cenas, gameplay, física, renderização, áudio, UI, rede, persistência, localização, acessibilidade, regressão, desempenho, memória, carregamento, stress, fuzz, property-based, determinísticos, headless, multiplataforma, dispositivos reais, relatórios, cobertura e CI/CD.

## 53. Validação de gameplay
- Níveis impossíveis, objetivos e portas inacessíveis, NPCs/personagens presos, objetos fora do mapa, quedas infinitas, colisões, checkpoints, missões incompletáveis, referências narrativas, estados sem saída, softlocks, loops, recompensas duplicadas, itens inacessíveis, progressão, vitória/derrota, saves e transições.
- A engine deve permitir declarar invariantes específicas do jogo; não há detector universal para todos esses problemas.

## 54. Qualidade visual
- Screenshots de referência, comparação pixel a pixel e tolerâncias, texturas ausentes, materiais/shaders inválidos, invisibilidade inesperada, clipping, sobreposição, texto cortado, fontes, proporções, resoluções, safe areas, comparação multiplataforma e regressões.

## 55. Profiler
- CPU/GPU/memória, frame timing, FPS, pacing, draw calls, triângulos, overdraw, VRAM/RAM, alocações, GC, tempos de física, animação, scripts, áudio, rede, carregamento e compilação.
- Latência de input/rede, threads/jobs, flame graphs, timeline, exportação, comparação, orçamentos e alertas de regressão.

## 56. Otimização
- Pooling, instancing, batching, culling, LOD/HLOD, compressão de texturas, meshes, animação e áudio, streaming, background/lazy loading, cache, precompilação, resolução dinâmica, qualidade adaptativa.
- Atualização reduzida de sistemas distantes, sleep físico, multidões, navegação, partículas, UI, rede, tamanho de build, remoção de código/assets não utilizados, gargalos, sugestões e comparação antes/depois.

## 57. Replay e bugs
- Inputs, eventos, seeds, estados, snapshots, checkpoints, replay frame a frame, rápido/lento, inspeção, comparação, exportação de reprodução, crash capture, time-travel debugging quando viável e divergências.

# Parte XIII — Builds e distribuição

## 58. Build System
- Incremental/completo, debug/release/development/profiling/server/headless, cross-compilation, configurações por plataforma/arquitetura, cache, paralelismo, empacotamento, compressão, assinatura, versões, manifestos, relatórios, validação, reprodutibilidade quando viável, símbolos separados, tamanho, dependências e CLI.

## 59. Plataformas
| Plataforma | Meta |
|---|---|
| Windows | x86-64, ARM64, DirectX, Vulkan |
| Linux | x86-64, ARM64, Vulkan |
| macOS | Apple Silicon, Metal |
| Android | ARM64, toque, Vulkan |
| iOS/iPadOS | ARM64, Metal, toque |
| Web | WebAssembly, WebGPU, fallback |
| Steam Deck | Linux e controles |
| Servidores | Linux/Windows headless |
| VR/AR | OpenXR e adaptadores |
| PlayStation, Xbox, Nintendo | Acesso e aprovação oficiais necessários |

## 60. Distribuição
- Steam, Epic, itch.io, Google Play, App Store, Microsoft Store, GOG; achievements, rankings, cloud saves, rich presence, DLC, patches, versões de conteúdo, metadados localizados, crash reporting, analytics, feedback e publicação autorizada.

## 61. CI/CD
- GitHub Actions, pipelines, builds/testes automáticos, validação de PR, análise estática, formatação, dependências, licenças, segurança, regressão, benchmarks, artefatos, changelogs, versionamento, releases, isolamento, cache, falhas e credenciais.

# Parte XIV — Produção em escala de estúdio

## 62. Game Design
- Documentos estruturados, mecânicas, regras, objetivos, progressão, dificuldade, tabelas, curvas, simulação de economia, combate e recompensas, probabilidades, duração, distribuição, restrições e rastreabilidade de requisitos, implementação e testes.

## 63. Direção artística
- Paletas, materiais, estilos, referências, proporções, iluminação, composição, presets de renderização, câmera, pós-processamento, partículas e animação.
- Metadados e regras de consistência, dimensões, densidade de pixels, escalas, formatos e comparação visual.

## 64. Level Design
- Blockout, greyboxing, módulos, grids, prefabs, templates, volumes, triggers, spawn, encontros, áreas seguras, checkpoints, segredos, portais, navegação, medidas, alcançabilidade, rotas, visibilidade, linhas de visão, heatmaps, distribuição de inimigos/recursos, simulação e objetivos.

## 65. Balanceamento
- Data tables, curvas, fórmulas, Monte Carlo, batalhas, progressão, loot, economia, crafting, taxas de vitória, tempo de combate/progressão, distribuição de itens, estratégias dominantes, comparação, experimentos, exportação, limites e validação.

## 66. Produção
- Roadmaps, milestones, tarefas, dependências, requisitos, critérios de aceitação, decisões, problemas, riscos, status de implementação/testes/assets/cenas, qualidade, progresso, regressão, integração externa e rastreabilidade entre tarefas, arquivos, commits e testes.

## 67. Analytics e playtesting
- Sessões, eventos, tempo de jogo/nível, conclusão, abandono, mortes, heatmaps, caminhos, habilidades, itens, partidas, desempenho, estabilidade, feedback, comparação, A/B, exportação, consentimento, privacidade e telemetria opcional.

# Parte XV — Biblioteca oficial

## 68. Templates por gênero
- 2D: platformer, metroidvania, roguelike/lite, top-down, RPG, shoot em up, beat em up, puzzle, tower defense, visual novel.
- 3D: FPS, TPS, action RPG, soulslike, survival, horror, aventura, stealth, exploração, mundo aberto.
- Estratégia: RTS, turnos, city builder, colony simulator, tycoon, farming, grand strategy e gerenciamento.
- Veículos/esportes: corrida, simuladores, kart, voo e combate veicular.
- Multiplayer: coop, competitivo, arena, party, MOBA, battle royale e persistente.

## 69. Componentes reutilizáveis
- Personagens, veículos, câmeras, combate, armas, habilidades, inventário, equipamentos, crafting, construção, diálogos, missões, progressão, economia, interação, coleta, agricultura, clima, sobrevivência, facções, reputação, stealth, percepção, spawn, checkpoints, saves, menus, configurações, tutoriais e multiplayer.
- Todos opcionais, extensíveis, substituíveis, documentados e testados.

# Parte XVI — Repositórios

## 70. Estrutura da engine
```text
mossrail/
├── AGENTS.md
├── README.md
├── LICENSE
├── CONTRIBUTING.md
├── SECURITY.md
├── CHANGELOG.md
├── llms.txt
├── engine/       # core, ecs, math, memory, jobs, events, reflection, serialization, platform, resources
├── runtime/      # rendering, physics, animation, audio, input, scripting, navigation, networking, ui, scenes, world
├── editor/       # interface, viewport, hierarchy, inspector, asset_browser, animation, shaders, terrain, tilemaps, profiler, debugger
├── agent/        # protocol, context, queries, inspection, diagnostics, transactions, permissions, sessions
├── cli/
├── mcp/
├── sdk/
├── schemas/
├── gameplay/
├── importers/
├── exporters/
├── plugins/
├── packages/
├── templates/
├── examples/
├── tools/
├── tests/
├── benchmarks/
├── docs/
└── scripts/
```

## 71. Estrutura dos jogos
```text
my-game/
├── AGENTS.md
├── mossrail.toml
├── mossrail.lock
├── README.md
├── design/       # game_design.md, art_direction.md, technical_design.md, narrative.md, requirements.json
├── assets/       # sprites, textures, models, materials, shaders, animations, audio, fonts, cinematics
├── scenes/
├── prefabs/
├── scripts/
├── components/
├── systems/
├── gameplay/
├── ui/
├── levels/
├── worlds/
├── dialogues/
├── quests/
├── localization/
├── data/
├── settings/
├── tests/
├── tools/
└── builds/
```
Estruturas propostas, adaptáveis à linguagem e arquitetura escolhidas.

# Parte XVII — Fluxo autônomo

## 72. Ciclo completo
1. Usuário define o jogo.
2. Agente instala e compreende a Mossrail.
3. Planeja e documenta.
4. Cria a arquitetura.
5. Implementa mecânicas.
6. Produz ou importa assets.
7. Constrói níveis e interfaces.
8. Executa e simula gameplay.
9. Inspeciona resultados visuais e técnicos.
10. Corrige, balanceia e dá polimento.
11. Valida e otimiza; repete o ciclo conforme necessário.
12. Gera builds e distribui mediante autorização.

# Parte XVIII — Benchmarks

## 73. Métricas
- Tokens por tarefa, tempo até primeiro jogo, tempo de implementação, chamadas, sucesso, erros de API, tentativas de correção, intervenções humanas, regressões, requisitos atendidos, consistência visual, bugs encontrados, tempo de build, FPS, memória, tamanho do executável e custo total.

## 74. Mossrail Agent Benchmark
Comparar com Unity, Unreal e Godot usando mesmo agente, modelo, orçamento, hardware e requisitos. Publicar resultados reproduzíveis.

- [ ] Platformer 2D completo: movimento, colisões, inimigos, níveis, menus e saves.
- [ ] Metroidvania: mapa interconectado, habilidades, combate e progressão.
- [ ] RPG 3D: NPCs, missões, inventário, animação e combate.
- [ ] FPS multiplayer: rede, replicação, partidas e servidores.
- [ ] Mundo aberto: streaming, terreno, navegação e otimização.
- [ ] Estratégia: multidões, pathfinding, economia e decisões.
- [ ] Correção de projeto existente sem regressões.
- [ ] Polimento de animação, áudio, UI, VFX e desempenho.
- [ ] Exportação multiplataforma funcional.

# Parte XIX — Roadmap proposto

| Versão | Escopo |
|---|---|
| 0.1 Foundation | Núcleo, ECS, matemática, memória, eventos, serialização, recursos, CLI, schemas, docs |
| 0.2 2D Runtime | Sprites, tilemaps, física, input, áudio, scripting, cenas |
| 0.3 Visual Editor | Hierarchy, inspector, viewport, assets, console, edição |
| 0.4 Agent Infrastructure | MCP, consultas, inspeção, screenshots, simulação, transações, diagnóstico |
| 0.5 Production 2D | Animação, UI, partículas, gameplay, testes, saves, localização, builds |
| 0.6 3D Runtime | PBR, física 3D, modelos, materiais, iluminação, esqueletos |
| 0.7 Advanced Worlds | Terrenos, navegação, streaming, procedural, NPCs |
| 0.8 Multiplayer | Rede, replicação, servidores, prediction, rollback, testes |
| 0.9 Professional Production | Cinemáticas, ferramentas, otimização, pipelines, benchmarks |
| 1.0 Production Release | APIs estáveis, documentação, plugins, qualidade e compatibilidade |
| 2.0+ Advanced Rendering & Scale | Geometria virtualizada, iluminação avançada, ray tracing, mundos massivos, plataformas |

Versões conceituais, sem estimativa de prazo ou compromisso de entrega.

# Parte XX — Diferenciais e regras inegociáveis

## 75. Regras de arquitetura
1. Toda operação visual relevante deve ter equivalente programático.
2. Tudo que o agente cria deve ser inspecionável.
3. Falhas devem produzir diagnósticos estruturados.
4. Alterações potencialmente inválidas devem ser validadas.
5. Operações destrutivas exigem proteção e reversão quando possível.
6. APIs devem possuir documentação e contratos verificáveis.
7. Extensões devem ser descobríveis.
8. Funcionalidades testáveis devem ter infraestrutura de testes.
9. Consultas diretas devem evitar leitura integral do projeto.
10. Dependências externas devem ser opcionais sempre que possível.
11. Desempenho deve ser mensurável.
12. Projetos executáveis no editor devem possuir caminho confiável de build e distribuição.
13. Automação não deve exigir interação gráfica obrigatória.
14. Alterações dos agentes devem ser rastreáveis.
15. Nenhuma funcionalidade deve existir apenas para demonstração.

## Visão definitiva

A Mossrail combina poder técnico (renderização, física, áudio, ECS), acessibilidade aos agentes (CLI, API, MCP, contexto, schemas), qualidade (testes, diagnóstico, validação, profiler) e produção (assets, gameplay, editor e distribuição).

**Agent First · Production Grade · Modular by Design · Model Agnostic**

Nenhuma engine garante por si só qualidade equivalente a um estúdio AAA. O resultado depende também das capacidades do agente, orçamento computacional, assets, ferramentas externas, direção artística, iterações e testes. A Mossrail deve eliminar as limitações impostas pela engine para ampliar a capacidade produtiva de agentes externos ao nível de um estúdio profissional.
