# Matriz de conformidade Mossrail · 193 tópicos

Inventário verificável de código e provas do checkout público; não é certificação integral nem execução dos testes.

[JSON completo e verificável](matriz.json) · [CSV](matriz.csv) · [Gerador](build_conformity_matrix.py)

Conferência estrutural: `python3 docs/conformidade/build_conformity_matrix.py --check`.

Referências privadas e arquivos fechados de evidência (.zip) não são distribuídos nesta edição.

Os status originais aparecem separados do status auditado. **Recorte com evidência** significa apenas que o trecho implementado tem código e recibo localizáveis. Nunca significa que o tópico inteiro foi provado. **Parcial com evidência** identifica um limite material demonstrável. **Revisão necessária** pede correlação, conferência de integridade ou material ausente. **Pendente no ledger** não é uma afirmação de inexistência global: não há aceite registrado para o tópico.

Os recibos históricos indicam comandos, logs e resultados quando preservados. O gerador não reexecuta comandos. Verifique a execução da revisão pública na aba Actions e compare os resultados. Hash de recibo não é atestado de autoria, data ou resultado independente.

Resumo: **163** recorte com evidencia, **7** pendente no ledger, **3** parcial, **20** parcial com evidencia.

## Índice

| Tópico | Status público |
|---|---|
| [1 · Princípios fundamentais](#topico-1) | recorte com evidencia |
| [2 · Núcleo da engine](#topico-2) | recorte com evidencia |
| [3 · Entity Component System (ECS)](#topico-3) | recorte com evidencia |
| [4 · Cenas e mundos](#topico-4) | recorte com evidencia |
| [5 · CLI completa](#topico-5) | recorte com evidencia |
| [6 · API universal para agentes](#topico-6) | recorte com evidencia |
| [7 · Compreensão semântica](#topico-7) | recorte com evidencia |
| [8 · Documentação para agentes](#topico-8) | recorte com evidencia |
| [9 · Eficiência de tokens](#topico-9) | recorte com evidencia |
| [10 · Feedback visual](#topico-10) | recorte com evidencia |
| [11 · Simulação de gameplay](#topico-11) | recorte com evidencia |
| [12 · Diagnóstico estruturado](#topico-12) | recorte com evidencia |
| [13 · Segurança e colaboração](#topico-13) | recorte com evidencia |
| [14 · Renderização 2D](#topico-14) | recorte com evidencia |
| [15 · Renderização 3D](#topico-15) | recorte com evidencia |
| [16 · Iluminação](#topico-16) | recorte com evidencia |
| [17 · Pós-processamento](#topico-17) | pendente no ledger |
| [18 · APIs gráficas](#topico-18) | pendente no ledger |
| [19 · Shaders e materiais](#topico-19) | recorte com evidencia |
| [20 · Física 2D](#topico-20) | recorte com evidencia |
| [21 · Física 3D](#topico-21) | pendente no ledger |
| [22 · Animação 2D](#topico-22) | recorte com evidencia |
| [23 · Animação 3D](#topico-23) | recorte com evidencia |
| [24 · Controladores de personagens](#topico-24) | recorte com evidencia |
| [25 · Gameplay Framework](#topico-25) | recorte com evidencia |
| [26 · Combate](#topico-26) | recorte com evidencia |
| [27 · Inventário e equipamentos](#topico-27) | parcial |
| [28 · Missões e narrativa](#topico-28) | recorte com evidencia |
| [29 · Câmeras](#topico-29) | recorte com evidencia |
| [30 · IA tradicional de gameplay](#topico-30) | recorte com evidencia |
| [31 · Navegação](#topico-31) | recorte com evidencia |
| [32 · Terrenos e mundos abertos](#topico-32) | recorte com evidencia |
| [33 · Geração procedural](#topico-33) | recorte com evidencia |
| [34 · Áudio profissional](#topico-34) | recorte com evidencia |
| [35 · Partículas e VFX](#topico-35) | recorte com evidencia |
| [36 · Pipeline de assets](#topico-36) | recorte com evidencia |
| [37 · Produção artística](#topico-37) | recorte com evidencia |
| [38 · Interface de jogos](#topico-38) | recorte com evidencia |
| [39 · Acessibilidade](#topico-39) | recorte com evidencia |
| [40 · Localização](#topico-40) | recorte com evidencia |
| [41 · Cinemáticas](#topico-41) | recorte com evidencia |
| [42 · Rede](#topico-42) | pendente no ledger |
| [43 · Serviços multiplayer](#topico-43) | pendente no ledger |
| [44 · Persistência](#topico-44) | recorte com evidencia |
| [45 · Scripting](#topico-45) | parcial |
| [46 · Visual scripting](#topico-46) | recorte com evidencia |
| [47 · Plugins](#topico-47) | pendente no ledger |
| [48 · Interface principal](#topico-48) | recorte com evidencia |
| [49 · Edição de cenas](#topico-49) | recorte com evidencia |
| [50 · Ferramentas especializadas](#topico-50) | recorte com evidencia |
| [51 · Monitoramento de agentes](#topico-51) | recorte com evidencia |
| [52 · Framework de testes](#topico-52) | recorte com evidencia |
| [53 · Validação de gameplay](#topico-53) | recorte com evidencia |
| [54 · Qualidade visual](#topico-54) | recorte com evidencia |
| [55 · Profiler](#topico-55) | recorte com evidencia |
| [56 · Otimização](#topico-56) | recorte com evidencia |
| [57 · Replay e bugs](#topico-57) | recorte com evidencia |
| [58 · Build System](#topico-58) | recorte com evidencia |
| [59 · Plataformas](#topico-59) | recorte com evidencia |
| [60 · Distribuição](#topico-60) | pendente no ledger |
| [61 · CI/CD](#topico-61) | recorte com evidencia |
| [62 · Game Design](#topico-62) | recorte com evidencia |
| [63 · Direção artística](#topico-63) | recorte com evidencia |
| [64 · Level Design](#topico-64) | recorte com evidencia |
| [65 · Balanceamento](#topico-65) | recorte com evidencia |
| [66 · Produção](#topico-66) | recorte com evidencia |
| [67 · Analytics e playtesting](#topico-67) | recorte com evidencia |
| [68 · Templates por gênero](#topico-68) | recorte com evidencia |
| [69 · Componentes reutilizáveis](#topico-69) | recorte com evidencia |
| [70 · Estrutura da engine](#topico-70) | recorte com evidencia |
| [71 · Estrutura dos jogos](#topico-71) | recorte com evidencia |
| [72 · Ciclo completo](#topico-72) | recorte com evidencia |
| [73 · Métricas](#topico-73) | recorte com evidencia |
| [74 · Mossrail Agent Benchmark](#topico-74) | recorte com evidencia |
| [75 · Regras de arquitetura](#topico-75) | recorte com evidencia |
| [76 · Direção criativa e visão do jogo](#topico-76) | recorte com evidencia |
| [77 · Bíblia artística e identidade visual](#topico-77) | recorte com evidencia |
| [78 · Concept art e geração de imagens](#topico-78) | parcial com evidencia |
| [79 · Pixel art profissional](#topico-79) | recorte com evidencia |
| [80 · Sprites e animação quadro a quadro](#topico-80) | recorte com evidencia |
| [81 · Tilesets e composição 2D/2.5D](#topico-81) | recorte com evidencia |
| [82 · Modelagem 3D e geometria](#topico-82) | recorte com evidencia |
| [83 · Personagens 3D e rigging](#topico-83) | recorte com evidencia |
| [84 · Materiais, texturas e superfícies](#topico-84) | recorte com evidencia |
| [85 · Animação corporal avançada](#topico-85) | recorte com evidencia |
| [86 · Atuação facial e personagens expressivos](#topico-86) | recorte com evidencia |
| [87 · Vestuário, cabelo e simulação secundária](#topico-87) | recorte com evidencia |
| [88 · Direção de iluminação e composição](#topico-88) | recorte com evidencia |
| [89 · VFX e linguagem de efeitos](#topico-89) | parcial com evidencia |
| [90 · Game feel e responsividade](#topico-90) | parcial com evidencia |
| [91 · Design de combate e encontros](#topico-91) | recorte com evidencia |
| [92 · Level design e ritmo](#topico-92) | recorte com evidencia |
| [93 · Construção de mundos e storytelling ambiental](#topico-93) | recorte com evidencia |
| [94 · Narrativa e construção de universo](#topico-94) | recorte com evidencia |
| [95 · Design de progressão e economia](#topico-95) | recorte com evidencia |
| [96 · UI/UX e design system](#topico-96) | parcial com evidencia |
| [97 · Onboarding e experiência do jogador](#topico-97) | parcial com evidencia |
| [98 · Composição musical e chiptune](#topico-98) | recorte com evidencia |
| [99 · Sound design e síntese procedural](#topico-99) | recorte com evidencia |
| [100 · Mixagem, voz e acessibilidade sonora](#topico-100) | recorte com evidencia |
| [101 · Cinematografia e cutscenes](#topico-101) | recorte com evidencia |
| [102 · Trailers e apresentação comercial](#topico-102) | recorte com evidencia |
| [103 · Pipeline de assets em escala](#topico-103) | recorte com evidencia |
| [104 · Revisão artística e correção localizada](#topico-104) | recorte com evidencia |
| [105 · Consistência entre agentes e produção paralela](#topico-105) | recorte com evidencia |
| [106 · Playtesting avançado](#topico-106) | recorte com evidencia |
| [107 · QA multidisciplinar](#topico-107) | parcial com evidencia |
| [108 · Performance de produção](#topico-108) | parcial com evidencia |
| [109 · Manutenção, mods e conteúdo pós-lançamento](#topico-109) | recorte com evidencia |
| [110 · Operação comercial e serviços online](#topico-110) | parcial com evidencia |
| [111 · Ecossistema e ferramentas externas](#topico-111) | recorte com evidencia |
| [112 · Produção e governança de estúdio](#topico-112) | recorte com evidencia |
| [113 · Validação comparativa e certificação Studio Grade](#topico-113) | parcial com evidencia |
| [114 · Arquitetura do Creative Studio](#topico-114) | recorte com evidencia |
| [115 · Editor unificado](#topico-115) | parcial com evidencia |
| [116 · Canvas raster e camadas](#topico-116) | recorte com evidencia |
| [117 · Motor de pincéis MossBrush](#topico-117) | recorte com evidencia |
| [118 · Pixel art MossPixel](#topico-118) | recorte com evidencia |
| [119 · Paletas MossColor](#topico-119) | recorte com evidencia |
| [120 · Seleções e transformações](#topico-120) | recorte com evidencia |
| [121 · Pintura e filtros MossPaint](#topico-121) | recorte com evidencia |
| [122 · Arte vetorial MossVector](#topico-122) | recorte com evidencia |
| [123 · Animação raster 2D](#topico-123) | recorte com evidencia |
| [124 · Tilesets MossTile](#topico-124) | recorte com evidencia |
| [125 · Rigging 2D](#topico-125) | recorte com evidencia |
| [126 · Atlas e spritesheets](#topico-126) | recorte com evidencia |
| [127 · Modelagem MossMesh](#topico-127) | recorte com evidencia |
| [128 · Modificadores não destrutivos](#topico-128) | recorte com evidencia |
| [129 · Booleanas e geometria robusta](#topico-129) | recorte com evidencia |
| [130 · Escultura MossSculpt](#topico-130) | recorte com evidencia |
| [131 · Retopologia e simplificação](#topico-131) | recorte com evidencia |
| [132 · MossUV](#topico-132) | recorte com evidencia |
| [133 · MossTexture](#topico-133) | recorte com evidencia |
| [134 · MossBake](#topico-134) | recorte com evidencia |
| [135 · MossRig](#topico-135) | recorte com evidencia |
| [136 · MossMotion 3D](#topico-136) | recorte com evidencia |
| [137 · MossGeometry e MossGraph](#topico-137) | recorte com evidencia |
| [138 · MossVoxel](#topico-138) | recorte com evidencia |
| [139 · MossSim](#topico-139) | parcial com evidencia |
| [140 · MossRender artístico](#topico-140) | parcial com evidencia |
| [141 · Compositor e pós-produção](#topico-141) | recorte com evidencia |
| [142 · Studio híbrido 2.5D](#topico-142) | recorte com evidencia |
| [143 · Conversão entre 2D e 3D](#topico-143) | recorte com evidencia |
| [144 · MossVision e revisão localizada](#topico-144) | recorte com evidencia |
| [145 · Integração com geração de imagens](#topico-145) | parcial com evidencia |
| [146 · Formatos nativos e interoperabilidade](#topico-146) | recorte com evidencia |
| [147 · API artística para agentes](#topico-147) | recorte com evidencia |
| [148 · Algoritmos e bibliotecas nativas](#topico-148) | recorte com evidencia |
| [149 · Integração direta com jogos](#topico-149) | recorte com evidencia |
| [150 · Desempenho e documentos grandes](#topico-150) | recorte com evidencia |
| [151 · Paridade com quatro referências](#topico-151) | parcial com evidencia |
| [152 · Validação de produção Creative Studio](#topico-152) | parcial com evidencia |
| [153 · Governança e entrega do Creative Studio](#topico-153) | parcial com evidencia |
| [154 · Reconstrução de pixel art verdadeira](#topico-154) | recorte com evidencia |
| [155 · Detecção de grades inconsistentes](#topico-155) | recorte com evidencia |
| [156 · Normalização da resolução nativa](#topico-156) | recorte com evidencia |
| [157 · Análise de clusters de pixels](#topico-157) | recorte com evidencia |
| [158 · Correção de pixels isolados](#topico-158) | recorte com evidencia |
| [159 · Controle de antialiasing artístico](#topico-159) | recorte com evidencia |
| [160 · Controle de dithering](#topico-160) | recorte com evidencia |
| [161 · Ciência das cores](#topico-161) | recorte com evidencia |
| [162 · Paleta global compartilhada](#topico-162) | recorte com evidencia |
| [163 · Rampas de cores e hue shifting](#topico-163) | recorte com evidencia |
| [164 · Consistência de materiais](#topico-164) | recorte com evidencia |
| [165 · Consistência de escala](#topico-165) | recorte com evidencia |
| [166 · Consistência de perspectiva](#topico-166) | recorte com evidencia |
| [167 · Consistência de iluminação](#topico-167) | recorte com evidencia |
| [168 · Preservação da identidade](#topico-168) | recorte com evidencia |
| [169 · Preservação anatômica](#topico-169) | recorte com evidencia |
| [170 · Análise de silhuetas](#topico-170) | recorte com evidencia |
| [171 · Legibilidade em resolução nativa](#topico-171) | recorte com evidencia |
| [172 · Economia de detalhes](#topico-172) | recorte com evidencia |
| [173 · Intenção artística](#topico-173) | parcial com evidencia |
| [174 · Hierarquia visual](#topico-174) | recorte com evidencia |
| [175 · Composição e enquadramento](#topico-175) | recorte com evidencia |
| [176 · Espaços negativos e respiro](#topico-176) | recorte com evidencia |
| [177 · Continuidade temporal](#topico-177) | recorte com evidencia |
| [178 · Preservação de volumes](#topico-178) | recorte com evidencia |
| [179 · Avaliação de peso e movimento](#topico-179) | recorte com evidencia |
| [180 · Prevenção de deformações](#topico-180) | recorte com evidencia |
| [181 · Validação de spritesheets](#topico-181) | recorte com evidencia |
| [182 · Validação de tilesets](#topico-182) | recorte com evidencia |
| [183 · Correção de transições ambientais](#topico-183) | recorte com evidencia |
| [184 · Revisão artística contextual](#topico-184) | recorte com evidencia |
| [185 · Correção regional não destrutiva](#topico-185) | recorte com evidencia |
| [186 · Memória artística persistente](#topico-186) | recorte com evidencia |
| [187 · Aprendizado por referências autorizadas](#topico-187) | parcial com evidencia |
| [188 · Revisão independente entre agentes](#topico-188) | recorte com evidencia |
| [189 · Prevenção de regressões artísticas](#topico-189) | recorte com evidencia |
| [190 · Originalidade e identidade visual](#topico-190) | parcial com evidencia |
| [191 · Procedência, licenciamento e transparência](#topico-191) | parcial com evidencia |
| [192 · Eficiência computacional](#topico-192) | recorte com evidencia |
| [193 · Benchmarks artísticos comparativos](#topico-193) | parcial |

<a id="topico-1"></a>
## 1. Princípios fundamentais

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Fluxo local sem fornecedor com CLI/RPC/SDK/MCP, edição independente do motor, custódia editável, compatibilidade, jobs paralelos determinísticos e compilação incremental.
- **Código/funções:** [`tools/mossrail_foundation_build.py`](../../tools/mossrail_foundation_build.py) · [`tools/mossrail_agent.py`](../../tools/mossrail_agent.py) · [`run`](../../tools/mossrail_foundation_build.py#L21), [`capabilities`](../../tools/mossrail_agent.py#L33), [`dispatch`](../../tools/mossrail_agent.py#L140), [`fault`](../../tools/mossrail_agent.py#L171)
- **Algoritmos/mecanismos:** Orquestração local de processos e comparação determinística de interfaces.; Prove scoped reproducible native build and incremental reuse for the trusted Mossrail probe.; The external Mossrail CLI and JSON-RPC 2.0 stdio interface.
- **Testes:** Não mapeado. · `unit.log` → 0; `e2e.log` → 0; `first.json` → 0; `editor.log` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-85-FUNDACAO-AI-NATIVE.json": {"requirements": [{"criterio": "AI-native, independência de modelos/fornecedores e operação offline", "resultado": "pass", "observacao": "Sandbox nativo pinado nega sockets, sem credenciais herdadas; 9 amostras deterministicamente idênticas e quatro interfaces independentes do modelo."}, {"criterio": "Paridade funcional entre editor, CLI e API nas operações verificadas", "resultado": "pass", "observacao": "CLI/RPC/SDK/MCP retornam a mesma consulta e revisão prevista. Editor Chromium com seleção, mudança, undo, hierarquia e recusa de colisor confirmou editável sem exigir UI em automação."}, {"criterio": "Arquitetura orientada a dados, módulos…
- **Limites:** Provider-free local paths and tested read/edit parity; not all tools of external studios or runtimes.; Wall time/RSS are samples; no tokenizer, external connection or device test.; Project ZIP is editable sources only. No published application, no alteration to user originals.
- **Recibos e documentação:** [`docs/evidence/BYOA-85-FUNDACAO-AI-NATIVE.json`](../../docs/evidence/BYOA-85-FUNDACAO-AI-NATIVE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-2"></a>
## 2. Núcleo da engine

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Kernel nativo com relógios, pausa seletiva, jobs e mensagens, arena/SIMD, reflexão e checkpoints, snapshots VFS, recarga e módulos declarativos.
- **Código/funções:** [`core/kernel_clock.hpp`](../../core/kernel_clock.hpp) · [`core/kernel_jobs.hpp`](../../core/kernel_jobs.hpp) · [`core/kernel_memory.hpp`](../../core/kernel_memory.hpp) · [`core/kernel_session.cpp`](../../core/kernel_session.cpp) · [`pixel`](../../core/kernel_clock.hpp#L8), [`ClockMode`](../../core/kernel_clock.hpp#L10), [`ClockConfig`](../../core/kernel_clock.hpp#L12), [`pixel`](../../core/kernel_jobs.hpp#L19), [`std`](../../core/kernel_jobs.hpp#L26), [`StagedBatch`](../../core/kernel_jobs.hpp#L27), [`pixel`](../../core/kernel_memory.hpp#L20), [`std`](../../core/kernel_memory.hpp#L22), [`Arena`](../../core/kernel_memory.hpp#L23)
- **Algoritmos/mecanismos:** Timestep e controle de sessão, filas de jobs e pools separados.
- **Testes:** Não mapeado. · `e2e.log` → 0; `platform.log` → 0; `native-build.log` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-86-NUCLEO-NATIVO.json": {"requirements": [{"criterio": "Ciclo de vida, loop, timestep fixo/variável, escala, interpolação e pausa", "resultado": "pass", "observacao": "Replay de 200 ticks usa Scene::step real e bate com o estado final da rota legada. Caso de escala 3/2, pausas distintas por trilha e teto de atraso observado."}, {"criterio": "Jobs, thread pool, eventos/mensagens/comandos e async", "resultado": "pass", "observacao": "Pool C++ drena tickets em ordem e executa jobs fora de ordem; saturação e cancelamento testados. Trilha nativa aplicou 200 comandos na ordem."}, {"criterio": "Alocadores, pool, detecção, SIMD e arquitetura", "resultado": "pass", "observacao":…
- **Limites:** Kernel replay nativo opt-in; mantém compatibilidade da rota anterior. Física é de passo fixo; ritmo variável só na trilha de apresentação.; Recursos virtuais em memória, loader em thread; não recarrega bibliotecas de máquina nem oferece SDK de plugins.; ARM64 é prova de código de plataforma e NEON compilados, não execução de jogo no aparelho. Nenhuma publicação ou arte nova.
- **Recibos e documentação:** [`docs/evidence/BYOA-86-NUCLEO-NATIVO.json`](../../docs/evidence/BYOA-86-NUCLEO-NATIVO.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-3"></a>
## 3. Entity Component System (ECS)

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** ECS nativo tipado e refletido, sistemas por ondas, lotes, estados e recursos, observação, índice de arquétipos, seleção e replicação por delta verificada.
- **Código/funções:** [`tools/mossrail_ecs_flow.py`](../../tools/mossrail_ecs_flow.py) · [`tools/mossrail_ecs_archetypes.py`](../../tools/mossrail_ecs_archetypes.py) · [`core/ecs.cpp`](../../core/ecs.cpp) · [`need`](../../tools/mossrail_ecs_flow.py#L14), [`digest`](../../tools/mossrail_ecs_flow.py#L18), [`validate`](../../tools/mossrail_ecs_flow.py#L22), [`handle`](../../tools/mossrail_ecs_archetypes.py#L5), [`index`](../../tools/mossrail_ecs_archetypes.py#L8), [`inspect`](../../tools/mossrail_ecs_archetypes.py#L28), [`pixel`](../../core/ecs.cpp#L12), [`std`](../../core/ecs.cpp#L15), [`std`](../../core/ecs.cpp#L16)
- **Algoritmos/mecanismos:** Armazenamento por componentes, consultas de arquétipo e deltas.; Execute a revisioned native ECS workflow with deterministic parallel reads.; Report semantic archetypes and changes from native worlds, not storage layout.
- **Testes:** [`tests/test_mossrail_ecs_delta.py`](../../tests/test_mossrail_ecs_delta.py) · [`tests/test_mossrail_ecs_flow.py`](../../tests/test_mossrail_ecs_flow.py) · [`tests/spec_ecs.py`](../../tests/spec_ecs.py) · [`tests/ecs_runtime.py`](../../tests/ecs_runtime.py) · `make test-ecs-flows` → 0; `./mossrail ecs-flow run --plan fixtures/ecs-flow/workshop.json` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-72-ECS-FLOW.json": {"requirements": [{"criterio": "Entidades, componentes tipados, sistemas, processamento paralelo e consultas", "resultado": "pass", "observacao": "Consultas executadas por processos ECS independentes a partir do mesmo snapshot em ondas que separam leituras/escritas conflitantes. Plugins arbitrários não entram no DAG."}, {"criterio": "Arquétipos, filtros, hierarquia, tags, valores compartilhados e observadores", "resultado": "pass", "observacao": "Índice de assinaturas e tags efetivas; relação Parent inspecionada por geração e resolvida no World nativo. Recursos imutáveis são compartilhados entre ações; observer produzido após aceitar suas alterações."…
- **Limites:** Archetype index for actual reflected snapshot, not a new storage layout inside the typed 2D gameplay ECS.; Parallel work independent on local snapshots. Replication is validated data delta, no network transport or broader shared trust.
- **Recibos e documentação:** [`docs/evidence/BYOA-72-ECS-FLOW.json`](../../docs/evidence/BYOA-72-ECS-FLOW.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-4"></a>
## 4. Cenas e mundos

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Composição local de fragmentos 2D/3D com referências cruzadas, partições, precisão decimal e estado parcial; adaptadores nativos e prefabs/híbridos legados verificados.
- **Código/funções:** [`tools/mossrail_anchored_world.py`](../../tools/mossrail_anchored_world.py) · [`core/scene_graph.cpp`](../../core/scene_graph.cpp) · [`need`](../../tools/mossrail_anchored_world.py#L28), [`encode`](../../tools/mossrail_anchored_world.py#L32), [`read`](../../tools/mossrail_anchored_world.py#L37), [`pixel`](../../core/scene_graph.cpp#L15), [`std`](../../core/scene_graph.cpp#L17), [`std`](../../core/scene_graph.cpp#L18)
- **Algoritmos/mecanismos:** Particionamento ancorado, transmissão sob demanda e rebasing.; Select pinned world pieces, rebase precisely, and prove actual native adapter output.
- **Testes:** [`tests/test_mossrail_anchored_store.py`](../../tests/test_mossrail_anchored_store.py) · [`tests/test_mossrail_anchored_math.py`](../../tests/test_mossrail_anchored_math.py) · [`tests/test_mossrail_anchored_projection.py`](../../tests/test_mossrail_anchored_projection.py) · [`tests/test_mossrail_anchored_state.py`](../../tests/test_mossrail_anchored_state.py) · [`tests/test_mossrail_anchored_world.py`](../../tests/test_mossrail_anchored_world.py) · [`tests/test_mossrail_linked_prefabs.py`](../../tests/test_mossrail_linked_prefabs.py) · [`tests/space3d.py`](../../tests/space3d.py) · `make test-anchored-world` → 0; `python3 tools/mossrail_anchored_world.py --manifest fixtures/anchored-world/world.json --plan fixtures/anchored-world/plan.json --engine build/engine --out &lt;new-dir&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-61-ANCHORED-WORLD.json": {"requirements": [{"criterio": "Cenas 2D, 3D, híbridas, aninhadas e aditivas", "resultado": "pass", "observacao": "Resolvedor 2D e raster Space3D observam a mesma composição ancorada; dois conjuntos do mesmo fragmento e uma referência cruzada. Billboard híbrido existente também testado nativamente."}, {"criterio": "Transições, streaming, partição espacial, origin rebasing e precisão", "resultado": "pass", "observacao": "Abre só peças escolhidas, reutiliza fonte em instâncias distintas, testa blending de dois renders e mantém diferença de um milionésimo em torno de 10^15."}, {"criterio": "Prefabs, variantes, instâncias, templates, subcenas, camad…
- **Limites:** Opt-in offline additive compositor; no automatic camera-driven streaming or deployment in all runtimes.; Translation-only authored frames for this compositor; owning runtime tools support other transforms separately.; No continuous playable transition; test proves one blend frame from real endpoint rasters.; No new game artwork, publication or editor redesign.
- **Recibos e documentação:** [`docs/evidence/BYOA-61-ANCHORED-WORLD.json`](../../docs/evidence/BYOA-61-ANCHORED-WORLD.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-5"></a>
## 5. CLI completa

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** CLI local com 28 famílias mapeadas, ferramentas tipadas, formatos e autocomplete, operações em lote prevalidado com CAS e export local verificado.
- **Código/funções:** [`tools/mossrail_cli_tools.py`](../../tools/mossrail_cli_tools.py) · [`tools/mossrail_cli_batch.py`](../../tools/mossrail_cli_batch.py) · [`tools/mossrail_cli_completion.py`](../../tools/mossrail_cli_completion.py) · [`request_schema`](../../tools/mossrail_cli_tools.py#L27), [`need`](../../tools/mossrail_cli_tools.py#L94), [`details`](../../tools/mossrail_cli_tools.py#L99), [`need`](../../tools/mossrail_cli_batch.py#L39), [`fields`](../../tools/mossrail_cli_batch.py#L44), [`integer`](../../tools/mossrail_cli_batch.py#L48), [`need`](../../tools/mossrail_cli_completion.py#L32), [`word`](../../tools/mossrail_cli_completion.py#L37), [`reference`](../../tools/mossrail_cli_completion.py#L41)
- **Algoritmos/mecanismos:** Despacho por catálogo, lote validado e paginação de resultados.; Fixed read-only CLI adapters and precise handoffs to artifact-producing tools.; Bounded local scene batches with zero or one explicitly authorized CAS.; Emit data-derived, offline Bash/Zsh completion for Mossrail.
- **Testes:** [`tests/test_mossrail_cli_tools.py`](../../tests/test_mossrail_cli_tools.py) · [`tests/test_mossrail_cli_batch.py`](../../tests/test_mossrail_cli_batch.py) · [`tests/test_mossrail_cli_completion.py`](../../tests/test_mossrail_cli_completion.py) · [`tests/test_mossrail_cli_output.py`](../../tests/test_mossrail_cli_output.py) · [`tests/test_mossrail_cli_surface.py`](../../tests/test_mossrail_cli_surface.py) · [`tests/test_mossrail_cli_concepts.py`](../../tests/test_mossrail_cli_concepts.py) · `make test-cli-operations` → 0; `./mossrail tool list` → 0; `./mossrail cycle review --recipe fixtures/production-cycle/ronda-neon.json` → 0; `./mossrail cycle export --recipe fixtures/production-cycle/ronda-neon.json --approve-sha b7cd01ecae1a4467bad1c39a9bff7e3e857291d368d8b12ebb4f10aa1d8a06de --out &lt;new-tar&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-58-CLI-OPERATIONS.json": {"requirements": [{"criterio": "Descoberta, schemas, comandos conceituais e validação prévia", "resultado": "pass", "observacao": "Todas as 28 famílias possuem entrada direta ou catálogo tipado; 13 executáveis no roteador e 7 com comando dedicado sem simular execução; provas nativas de asset, navegação, colisão, pose e UI."}, {"criterio": "JSON, JSONL, texto compacto, silencioso, detalhado, não interativo, autocomplete e códigos", "resultado": "pass", "observacao": "Saídas e códigos exercitados no CLI; Bash e Zsh realmente carregados em teste sem chamar executável nas sugestões."}, {"criterio": "Lotes, transações, dry run, filtros, campos, pagin…
- **Limites:** Static CLI/tool registry and dedicated commands; not every conceptual name is a top-level parser alias.; Batch write is a single scene compare-and-swap; deadline and cancel marker operate at safe boundaries.; No automatic publishing, shell execution from inputs, provider access, cross-artifact rollback or global idempotency.
- **Recibos e documentação:** [`docs/evidence/BYOA-58-CLI-OPERATIONS.json`](../../docs/evidence/BYOA-58-CLI-OPERATIONS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-6"></a>
## 6. API universal para agentes

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** SDK Python, catálogo versionado, IPC UNIX por descritor conectado, stdio JSON-RPC/MCP, eventos de revisão canceláveis, escopo por método e concorrência CAS validados.
- **Código/funções:** [`tools/mossrail_agent_ipc.py`](../../tools/mossrail_agent_ipc.py) · [`tools/mossrail_agent_sdk.py`](../../tools/mossrail_agent_sdk.py) · [`require`](../../tools/mossrail_agent_ipc.py#L26), [`socket_parts`](../../tools/mossrail_agent_ipc.py#L31), [`inode`](../../tools/mossrail_agent_ipc.py#L42), [`SDKError`](../../tools/mossrail_agent_sdk.py#L33), [`timeout_value`](../../tools/mossrail_agent_sdk.py#L42), [`before`](../../tools/mossrail_agent_sdk.py#L48)
- **Algoritmos/mecanismos:** Enquadramento JSON-RPC, descoberta e filas de eventos locais.; Bounded same-user UNIX socket transport for the Mossrail local agent API.; Small synchronous SDK for Mossrail stdio RPC and a private Unix socket. Calls are serialized per client. A failed transport is never automatically reopened or replayed: in particular, a timed-out write may have committe…
- **Testes:** [`tests/test_mossrail_interface_catalog.py`](../../tests/test_mossrail_interface_catalog.py) · [`tests/test_mossrail_managed_session.py`](../../tests/test_mossrail_managed_session.py) · [`tests/test_mossrail_managed_approvals.py`](../../tests/test_mossrail_managed_approvals.py) · [`tests/test_mossrail_agent_workflow.py`](../../tests/test_mossrail_agent_workflow.py) · [`tests/test_mossrail_agent_api.py`](../../tests/test_mossrail_agent_api.py) · [`tests/test_mossrail_agent_events.py`](../../tests/test_mossrail_agent_events.py) · `make test-agent-api` → 0; `python3 tests/test_mossrail_interface_catalog.py build/engine` → 0; `python3 tests/test_mossrail_managed_session.py` → 0; `python3 tests/test_mossrail_managed_approvals.py` → 0; `python3 tests/test_mossrail_agent_workflow.py build/engine` → 0; `./mossrail api describe` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-63-LOCAL-AGENT-API.json": {"requirements": [{"criterio": "SDK, API local, IPC, JSON-RPC, MCP por stdio e eventos de edição", "resultado": "pass", "observacao": "Cliente oficial Python por stdio e por descritor Linux UNIX conectado passado ao processo servidor; watch informa o hash real da nova revisão. MCP stdio legado executado no teste de workflow."}, {"criterio": "Descoberta de capacidades, tipos, componentes, sistemas, recursos e contratos", "resultado": "pass", "observacao": "Catálogo v1 lista os 14 métodos reais, seus efeitos e referências aos schemas de parâmetros/retorno; recursos, catálogo de interfaces e guia ECS são referenciados sem virar métodos fictícios."…
- **Limites:** Validated UNIX IPC crosses real process boundary on inherited connected UNIX stream. Filesystem pathname listener smoke is skipped where allocating named UNIX socket is denied by the sandbox.; Revision observation is bounded and can coalesce, not a persistent event queue or hard real-time deadline.; Cancellation is cooperative; a timed-out write can still have committed. Same UID is not authority isolation from direct filesystem access.
- **Recibos e documentação:** [`docs/evidence/BYOA-63-LOCAL-AGENT-API.json`](../../docs/evidence/BYOA-63-LOCAL-AGENT-API.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-7"></a>
## 7. Compreensão semântica

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Índice offline de símbolos, docs, grafos de cena/ECS e assets; filtros, diagnóstico por recorte, revisões, deltas e atualização incremental.
- **Código/funções:** [`tools/mossrail_semantic_graph.py`](../../tools/mossrail_semantic_graph.py) · [`tools/mossrail_semantic_code.py`](../../tools/mossrail_semantic_code.py) · [`revision_for`](../../tools/mossrail_semantic_graph.py#L25), [`role_kind`](../../tools/mossrail_semantic_graph.py#L31), [`inspected_tree`](../../tools/mossrail_semantic_graph.py#L47), [`SemanticCodeError`](../../tools/mossrail_semantic_code.py#L29), [`supported`](../../tools/mossrail_semantic_code.py#L35), [`path_ok`](../../tools/mossrail_semantic_code.py#L39)
- **Algoritmos/mecanismos:** Índice simbólico e travessia de dependências em grafo.; Pure, bounded relationship projection of supplied Mossrail documents. No I/O, source execution, implicit discovery or whole-project unused claims.; Bounded offline C/C++ source index. Never reads a file or invokes a compiler.
- **Testes:** [`tests/test_mossrail_semantic_sources.py`](../../tests/test_mossrail_semantic_sources.py) · [`tests/test_mossrail_semantic_docs.py`](../../tests/test_mossrail_semantic_docs.py) · [`tests/test_mossrail_semantic_code.py`](../../tests/test_mossrail_semantic_code.py) · [`tests/test_mossrail_semantic_graph.py`](../../tests/test_mossrail_semantic_graph.py) · [`tests/test_mossrail_semantic_workflow.py`](../../tests/test_mossrail_semantic_workflow.py) · [`tests/test_mossrail_context_workflow.py`](../../tests/test_mossrail_context_workflow.py) · [`tests/test_mossrail_context_gather.py`](../../tests/test_mossrail_context_gather.py) · [`tests/test_mossrail_compact_query.py`](../../tests/test_mossrail_compact_query.py) · [`tests/test_mossrail_context_delta.py`](../../tests/test_mossrail_context_delta.py) · [`tests/test_mossrail_index_cache.py`](../../tests/test_mossrail_index_cache.py) · [`tests/test_mossrail_project_index.py`](../../tests/test_mossrail_project_index.py) · [`tests/test_mossrail_efficiency_bench.py`](../../tests/test_mossrail_efficiency_bench.py) · [`tests/test_mossrail_agent_reference.py`](../../tests/test_mossrail_agent_reference.py) · [`tests/test_mossrail_docs_index.py`](../../tests/test_mossrail_docs_index.py) · [`tests/test_mossrail_interface_catalog.py`](../../tests/test_mossrail_interface_catalog.py) · [`tests/test_agent_operations_catalog.py`](../../tests/test_agent_operations_catalog.py) · [`tests/test_agent_recipes.py`](../../tests/test_agent_recipes.py) · `make test-agent-semantic` → 0; `make test-agent-context` → 0; `make test-agent-docs` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-21-SEMANTIC-UNDERSTANDING.json": {"clauses": ["Grafos de entidades, componentes, sistemas e referências com ECS nativo, rig e cenas reais.", "Índices coordenados de símbolos C/C++, funções, classes, eventos, cenas, assets e documentação com posições rastreáveis.", "Busca combinável por nome, tipo, propriedade, relacionamento e finalidade, com projeções estruturadas e paginação por revisão.", "Detecção de referência quebrada, ciclo, incompatibilidade verificável e recurso sem referência no recorte declarado.", "Consulta incremental com projeções reutilizáveis, delta entre execuções e atualização automática durante a observação limitada."]}}
- **Limites:** Análise C/C++ lexical, não resolução completa de tipos, pré-processamento ou comportamento dinâmico.; Uso/incompatibilidade somente no recorte de declarações e inventário de mídias examinados.; Reutilização em sessão; o baseline/delta funciona entre processos, mas não persiste tokens ou textos-fonte.; Arte e HTML do editor inalterados.
- **Recibos e documentação:** [`docs/evidence/BYOA-21-SEMANTIC-UNDERSTANDING.json`](../../docs/evidence/BYOA-21-SEMANTIC-UNDERSTANDING.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-8"></a>
## 8. Documentação para agentes

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Documentação versionada com índice verificável, AGENTS local, referências automáticas, schemas, diagnósticos e receitas executadas em Linux.
- **Código/funções:** [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Geração de referência vinculada ao catálogo de comandos e esquemas.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_agent_reference.py`](../../tests/test_mossrail_agent_reference.py) · [`tests/test_mossrail_docs_index.py`](../../tests/test_mossrail_docs_index.py) · [`tests/test_mossrail_interface_catalog.py`](../../tests/test_mossrail_interface_catalog.py) · [`tests/test_agent_operations_catalog.py`](../../tests/test_agent_operations_catalog.py) · [`tests/test_agent_recipes.py`](../../tests/test_agent_recipes.py) · `python3 tools/mossrail_agent_reference.py --engine build/engine --check` → 0; `python3 tests/test_mossrail_agent_reference.py` → 0; `python3 tests/test_mossrail_docs_index.py` → 0; `python3 tests/test_mossrail_interface_catalog.py build/engine` → 0; `python3 tests/test_agent_operations_catalog.py build/engine` → 0; `python3 tests/test_agent_recipes.py build/engine` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-19-AGENT-DOCS.json": {"clauses": ["Contrato AGENTS global, llms.txt e guia por namespace; índice JSON versionado fixa os hashes dos documentos e reprova deriva.", "Referência Markdown e JSON determinística para o CLI realmente anunciado, ajuda nativa e negociação RPC/MCP nas duas permissões.", "Receitas executáveis mínimas e avançadas para plataforma, RPG top-down, roguelike e sessão espacial; arquitetura, medição, depuração, migração, segurança e preparação de pacote local verificadas.", "Esquemas versionados de componentes, arquivos, entradas, eventos e comandos testados contra CLI e protocolos reais, com casos inválidos.", "Catálogo JSON/Markdown de erros, efeitos e …
- **Limites:** Documenta interfaces reais; metas não implementadas não aparecem como capacidades.; Exemplos são executados localmente; nenhum release enviado ou publicação externa.; Custos descrevem trabalho e limites, não prometem latência.
- **Recibos e documentação:** [`docs/evidence/BYOA-19-AGENT-DOCS.json`](../../docs/evidence/BYOA-19-AGENT-DOCS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-9"></a>
## 9. Eficiência de tokens

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Consultas reduzidas paginadas, resumo/deltas, índice persistente opt-in, contexto seletivo e métricas comparativas por tarefa.
- **Código/funções:** [`tools/mossrail_agent.py`](../../tools/mossrail_agent.py) · [`tools/mossrail_efficiency_bench.py`](../../tools/mossrail_efficiency_bench.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`capabilities`](../../tools/mossrail_agent.py#L33), [`dispatch`](../../tools/mossrail_agent.py#L140), [`fault`](../../tools/mossrail_agent.py#L171), [`require`](../../tools/mossrail_efficiency_bench.py#L17), [`sha`](../../tools/mossrail_efficiency_bench.py#L22), [`encoded`](../../tools/mossrail_efficiency_bench.py#L26), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Projeção seletiva, deltas e consultas compactas; sem inferência de consumo de tokens.; The external Mossrail CLI and JSON-RPC 2.0 stdio interface.; Benchmark the actual response budget of bounded, equivalent Mossrail tasks.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_context_workflow.py`](../../tests/test_mossrail_context_workflow.py) · [`tests/test_mossrail_context_gather.py`](../../tests/test_mossrail_context_gather.py) · [`tests/test_mossrail_compact_query.py`](../../tests/test_mossrail_compact_query.py) · [`tests/test_mossrail_context_delta.py`](../../tests/test_mossrail_context_delta.py) · [`tests/test_mossrail_index_cache.py`](../../tests/test_mossrail_index_cache.py) · [`tests/test_mossrail_project_index.py`](../../tests/test_mossrail_project_index.py) · [`tests/test_mossrail_efficiency_bench.py`](../../tests/test_mossrail_efficiency_bench.py) · [`tests/test_mossrail_docs_index.py`](../../tests/test_mossrail_docs_index.py) · `make test-agent-context` → 0; `python3 tests/test_mossrail_context_workflow.py` → 0; `python3 tests/test_mossrail_context_gather.py` → 0; `python3 tests/test_mossrail_compact_query.py build/engine --require-cli` → 0; `python3 tests/test_mossrail_context_delta.py build/engine --dispatcher` → 0; `python3 tests/test_mossrail_index_cache.py` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-20-TOKEN-EFFICIENCY.json": {"clauses": ["Consultas seletivas e respostas compactas com campos únicos, filtros, orçamento UTF-8 e páginas vinculadas à revisão.", "Resumos hierárquicos e deltas/diffs seletivos entre revisões, com identidade UID explícita e estável para renomeações.", "Índice local de projeto com cache privado explicitamente opt-in, reaproveitamento entre processos e invalidação por bytes, esquema e workspace.", "Documentação e descoberta seletiva de ferramentas sob demanda, lote de operações de leitura, limites e referências com hash, arquivo e linha.", "Compressão de diagnósticos em grupos sem repetir mensagens brutas e métricas reais por tarefa com byte…
- **Limites:** Bytes UTF-8 reais, não tokens oficiais ou custo de API.; Cache acelera parsing; checagem de fontes/refs não é eliminada.; Gather de contexto é leitura. Escrita de cache exige opt-in local.
- **Recibos e documentação:** [`docs/evidence/BYOA-20-TOKEN-EFFICIENCY.json`](../../docs/evidence/BYOA-20-TOKEN-EFFICIENCY.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-10"></a>
## 10. Feedback visual

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Frames e gravação nativos offscreen, overlays, comparação exata, buffers CPU 3D e capturas de UI/semântica em Chromium.
- **Código/funções:** [`tools/mossrail_visual_diff.py`](../../tools/mossrail_visual_diff.py) · [`core/render.cpp`](../../core/render.cpp) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`integers`](../../tools/mossrail_visual_diff.py#L18), [`decode`](../../tools/mossrail_visual_diff.py#L23), [`metrics`](../../tools/mossrail_visual_diff.py#L49), [`pixel`](../../core/render.cpp#L8), [`wavePixels`](../../core/render.cpp#L10), [`repeatAnchor`](../../core/render.cpp#L14), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Diff de pixels com diferenças regionais e capturas de runtime.; Compare two project-local PNG snapshots without resampling or writing assets.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/legacy.py`](../../tests/legacy.py) · [`tests/space3d.py`](../../tests/space3d.py) · [`tests/runtime_scene_effects.py`](../../tests/runtime_scene_effects.py) · [`tests/test_mossrail_feedback_capture.py`](../../tests/test_mossrail_feedback_capture.py) · [`tests/test_mossrail_feedback_overlay.py`](../../tests/test_mossrail_feedback_overlay.py) · [`tests/test_mossrail_visual_space_debug.py`](../../tests/test_mossrail_visual_space_debug.py) · [`tests/test_mossrail_feedback_lighting.py`](../../tests/test_mossrail_feedback_lighting.py) · [`tests/test_mossrail_feedback_cli.py`](../../tests/test_mossrail_feedback_cli.py) · [`tests/test_mossrail_feedback_ui.cjs`](../../tests/test_mossrail_feedback_ui.cjs) · `make test-agent-feedback` → 0; `make test-editor-feedback-ui` → 0; `tests/legacy.py tests/space3d.py tests/runtime_scene_effects.py` → 0; `./mossrail feedback capture/spatial native` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-46-VISUAL-FEEDBACK.json": {"requirements": [{"criterio": "Screenshots, regiões, cenas, câmeras, UI, gravação e offscreen", "resultado": "pass", "observacao": "Captura nativa 2D sem janela, gravador GIF real, recorte RGBA sem resize, câmera registrada, cena CPU 3D e screenshots de UI desktop/retrato Chromium offline."}, {"criterio": "Comparação visual, regressão e resoluções", "resultado": "pass", "observacao": "Frame independente prova o mesmo conteúdo RGBA e recorte, referência alinhada indica zero pixels alterados e teste legado preserva séries e visualizações; UI em duas proporções medidas."}, {"criterio": "Colisores, caixas de cobertura, luz, profundidade, normais, …
- **Limites:** 3D technical CPU buffers are not GPU profiling; UI Chromium mobile is emulated.; Coverage bounds are visible sprite bounds, not combat hitboxes; those come from available native colliders.; Tool does not judge art, create new assets, or replace the visual editor.
- **Recibos e documentação:** [`docs/evidence/BYOA-46-VISUAL-FEEDBACK.json`](../../docs/evidence/BYOA-46-VISUAL-FEEDBACK.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-11"></a>
## 11. Simulação de gameplay

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Simulação headless em faixas nativas, cinco entradas virtuais, inspeção de ticks e eventos, atraso/perda determinísticos e replay com checkpoint verificado.
- **Código/funções:** [`tools/mossrail_sim_gameplay.py`](../../tools/mossrail_sim_gameplay.py) · [`tools/mossrail_sim_native.py`](../../tools/mossrail_sim_native.py) · [`tools/mossrail_sim_summary.py`](../../tools/mossrail_sim_summary.py) · [`need`](../../tools/mossrail_sim_gameplay.py#L20), [`int_in`](../../tools/mossrail_sim_gameplay.py#L24), [`playback`](../../tools/mossrail_sim_gameplay.py#L27), [`need`](../../tools/mossrail_sim_native.py#L16), [`snapshot`](../../tools/mossrail_sim_native.py#L20), [`split_input`](../../tools/mossrail_sim_native.py#L24), [`race`](../../tools/mossrail_sim_summary.py#L5)
- **Algoritmos/mecanismos:** Simulação headless de sequências de entrada com traço e critérios de sucesso.; Native headless simulation of isolated race lanes with virtual input transport.; Bounded native baseline and checkpoint restore with trace/ECS parity.; Summarize independent native lanes without assuming shared-world collisions.
- **Testes:** [`tests/test_mossrail_sim_network.py`](../../tests/test_mossrail_sim_network.py) · [`tests/test_mossrail_sim_devices.py`](../../tests/test_mossrail_sim_devices.py) · [`tests/test_mossrail_sim_gameplay.py`](../../tests/test_mossrail_sim_gameplay.py) · `make test-gameplay-simulation` → 0; `./mossrail simulate gameplay --plan plano.json --project ronda` → 0; `./mossrail simulate gameplay --plan plano.json --project ronda` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-68-GAMEPLAY-SIM.json": {"requirements": [{"criterio": "Simulação de teclado, mouse, controle, toque e dispositivos virtuais", "resultado": "pass", "observacao": "Cinco dispositivos distintos normalizaram os mesmos nove inputs da Ronda e reproduziram as mesmas 200 linhas do runtime no teste integrado."}, {"criterio": "Quadro a quadro, avanço/retrocesso, acelerado/lento e pausa", "resultado": "pass", "observacao": "Visitas individuais acessam exatamente o tick solicitado, avançam ou duplicam frames sem mudar o estado simulado e carregam hash e eventos reais."}, {"criterio": "Sementes, estado, entidades, eventos, replay e checkpoint", "resultado": "pass", "observacao": "Se…
- **Limites:** Each lane has its own native single-player state. Ghost positions are comparisons and are not authoritative multiplayer collision/replication.; Virtual inputs do not operate OS devices; playback controls visits, not engine wall-clock rate.; Offline synthetic packet scheduler does not open sockets or measure network/service latency.
- **Recibos e documentação:** [`docs/evidence/BYOA-68-GAMEPLAY-SIM.json`](../../docs/evidence/BYOA-68-GAMEPLAY-SIM.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-12"></a>
## 12. Diagnóstico estruturado

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Diagnósticos normalizados por domínio, localização e pilha controladas, documentação, agrupamento reproduzível e comparação com baseline.
- **Código/funções:** [`tools/mossrail_diag_build.py`](../../tools/mossrail_diag_build.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`require`](../../tools/mossrail_diag_build.py#L21), [`compiler_location`](../../tools/mossrail_diag_build.py#L26), [`compiler_rows`](../../tools/mossrail_diag_build.py#L36), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Agrupamento de diagnósticos estruturados e códigos de saída.; Normalize bounded compiler observations and observed performance thresholds.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_diag_build.py`](../../tests/test_mossrail_diag_build.py) · [`tests/test_mossrail_diag_stack.py`](../../tests/test_mossrail_diag_stack.py) · [`tests/test_mossrail_diag_native.py`](../../tests/test_mossrail_diag_native.py) · [`tests/test_mossrail_diag_baseline.py`](../../tests/test_mossrail_diag_baseline.py) · [`tests/test_mossrail_diagnostics_cli.py`](../../tests/test_mossrail_diagnostics_cli.py) · `make test-agent-diagnostics` → 0; `./mossrail diagnostics report --manifest manifest.json --require-clean` → 3; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-45-STRUCTURED-DIAGNOSTICS.json": {"requirements": [{"criterio": "Stack traces, localização, códigos estáveis, causas, sugestões e documentação", "resultado": "pass", "observacao": "Diagnóstico estruturado de erro real do compilador/Python, localização e pilha limitadas, orientações de correção e links do repo; sem ecoar caminhos privados."}, {"criterio": "Compilação, execução, renderização, física, áudio, rede, assets e desempenho", "resultado": "pass", "observacao": "Nove domínios observados no CLI, compilação/nativo/Python e loopback reais. Métrica medida de início local com limiar diagnóstico; não é benchmark nem escaneamento externo."}, {"criterio": "Agrupamento, re…
- **Limites:** Local typed inputs are not evidence of provenance without third-party verification.; Not all possible native failures produce a stack; supported stack domain reads trusted Python capture.; Suggestions are advisory; reports never run observations, fix code, or send data.
- **Recibos e documentação:** [`docs/evidence/BYOA-45-STRUCTURED-DIAGNOSTICS.json`](../../docs/evidence/BYOA-45-STRUCTURED-DIAGNOSTICS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-13"></a>
## 13. Segurança e colaboração

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Políticas e importação inerte, limites Linux e staging pinado, concorrência CAS com atribuição, revisão de recuperação e atestado local Ed25519.
- **Código/funções:** [`tools/mossrail_agent_contracts.py`](../../tools/mossrail_agent_contracts.py) · [`tools/mossrail_agent_ipc.py`](../../tools/mossrail_agent_ipc.py) · [`describe`](../../tools/mossrail_agent_contracts.py#L11), [`require`](../../tools/mossrail_agent_ipc.py#L26), [`socket_parts`](../../tools/mossrail_agent_ipc.py#L31), [`inode`](../../tools/mossrail_agent_ipc.py#L42)
- **Algoritmos/mecanismos:** Contração por esquemas, isolamento e permissões por sessão.; Discover implemented local agent contracts and point to canonical wire schemas.; Bounded same-user UNIX socket transport for the Mossrail local agent API.
- **Testes:** [`tests/test_mossrail_governance.py`](../../tests/test_mossrail_governance.py) · [`tests/test_mossrail_managed_native.py`](../../tests/test_mossrail_managed_native.py) · [`tests/test_mossrail_managed_approvals.py`](../../tests/test_mossrail_managed_approvals.py) · [`tests/test_mossrail_collab_rollback_cli.py`](../../tests/test_mossrail_collab_rollback_cli.py) · `python3 tests/test_mossrail_governance.py` → 0; `python3 -m unittest discover -s tests -p test_*governance*.py` → 0; `python3 tests/test_mossrail_managed_native.py &lt;native-engine&gt;` → 0; `python3 tests/test_mossrail_managed_approvals.py` → 0; `python3 tests/test_mossrail_collab_rollback_cli.py` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-83-GOVERNANCA-LOCAL.json": {"requirements": [{"criterio": "Permissões por projeto/ferramenta/diretório/operação e segurança de imports", "resultado": "pass", "observacao": "Política real em 7 casos; nativo pinado RPC/MCP sem fallback; importador opaco sem execução, conteúdo privado ou links externos."}, {"criterio": "CPU, memória, armazenamento e execução", "resultado": "pass", "observacao": "RLIMITs confirmados pelo kernel para sonda fixa; espaço de endereçamento e RSS são distintos. Staging temporário de 92 bytes permitido por inventário pinado, caso acima da cota não escreve nada."}, {"criterio": "Aprovação, auditoria, transações, snapshots e rollback", "resultado": …
- **Limites:** Dados importados ficam inertes; não é scanner de código nem autenticação humana.; Cotas Linux são locais por processo/arquivo, e a cota aditiva é de staging controlado, não filesystem global.; Nenhuma mudança em produção; Git apenas temporário e sem acesso externo.
- **Recibos e documentação:** [`docs/evidence/BYOA-83-GOVERNANCA-LOCAL.json`](../../docs/evidence/BYOA-83-GOVERNANCA-LOCAL.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-14"></a>
## 14. Renderização 2D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Render 2D/2.5D offline por passes com atlas, tilemaps, composição, luz e normais, vetor/efeitos, texturas e batching GLES, com integração RGBA nativa.
- **Código/funções:** [`graphics/renderer.cpp`](../../graphics/renderer.cpp) · [`tools/mossrail_render2d_camera.py`](../../tools/mossrail_render2d_camera.py) · [`pixel`](../../graphics/renderer.cpp#L8), [`hue`](../../graphics/renderer.cpp#L11), [`saturation`](../../graphics/renderer.cpp#L15), [`need`](../../tools/mossrail_render2d_camera.py#L15), [`numeric`](../../tools/mossrail_render2d_camera.py#L20), [`integer`](../../tools/mossrail_render2d_camera.py#L24)
- **Algoritmos/mecanismos:** Rasterização e composição em 2D, câmera e buffers.; World-to-pixel projection and bounded native-resolution 2D postprocessing.
- **Testes:** [`tests/test_mossrail_render2d.py`](../../tests/test_mossrail_render2d.py) · `python3 -m unittest discover -s tests -p test_render2d_*.py` → 0; `python3 tests/test_mossrail_render2d.py` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-80-RENDERIZACAO-2D.json": {"requirements": [{"criterio": "Sprites, atlas, batching, sheets, slicing, pixel perfect/snapping", "resultado": "pass", "observacao": "Recorte RGBA do entregador existente idêntico à referência; shader GLES desenhou 29 instâncias em uma chamada; CPU e GLES idênticos em cada byte, com escala inteira, recorte pelo viewport e três materiais."}, {"criterio": "Tilemaps animados, ortogonais, isométricos, hexagonais, autotiling e regras de terreno", "resultado": "pass", "observacao": "Três layouts; coordenadas e vizinhos verificadas, animação usa o tick e muda a imagem da oficina sem reamostragem."}, {"criterio": "Parallax, camadas, profundidade/Y, m…
- **Limites:** Headless CLI graph. The native runtime hands off a PNG; this does not replace the native C++ game loop.; Mesa software GLES was tested, not hardware GPU, Web or Android. Cutout batching is restricted; general compositing runs on CPU.; Screen-space normals and shadows; vector geometry is simple polygons and lines, not SVG. Byte-space rendering and retained textures within stated bounds.; No new art, network, production or publication.
- **Recibos e documentação:** [`docs/evidence/BYOA-80-RENDERIZACAO-2D.json`](../../docs/evidence/BYOA-80-RENDERIZACAO-2D.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-15"></a>
## 15. Renderização 3D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Mossrail render3d headless: forward, Forward+, deferred, compute/meshlets, LOD e páginas virtuais, materiais e efeitos, HDR/estéreo e destinos SDL.
- **Código/funções:** [`core/pose3d.cpp`](../../core/pose3d.cpp) · [`core/skin3d.cpp`](../../core/skin3d.cpp) · [`author/gltf_import.cpp`](../../author/gltf_import.cpp) · [`pixel`](../../core/pose3d.cpp#L15), [`std`](../../core/pose3d.cpp#L17), [`std`](../../core/pose3d.cpp#L18), [`pixel`](../../core/skin3d.cpp#L9), [`std`](../../core/skin3d.cpp#L11), [`std`](../../core/skin3d.cpp#L12), [`pixel`](../../author/gltf_import.cpp#L10), [`std`](../../author/gltf_import.cpp#L17), [`little`](../../author/gltf_import.cpp#L20)
- **Algoritmos/mecanismos:** Amostragem e deformação de malhas; subcaminhos offscreen auditados.
- **Testes:** [`tests/acceptance_render3d.py`](../../tests/acceptance_render3d.py) · `python3 tests/acceptance_render3d.py` Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-87-RENDERIZACAO-3D.json": {"requirements": [{"criterio": "PBR, forward, forward+, deferred, grafo e compute", "resultado": "pass", "observacao": "Forward e deferred com G-buffer GLSL geraram o mesmo RGBA16F. Forward+ usou duas luzes, 96 clusters e compute validado, com 53 atribuições consumidas no desenho."}, {"criterio": "Desenho indireto, instanciamento e seleção por frustum, oclusão e distância", "resultado": "pass", "observacao": "Compute Mesa criou 20 registros de meshlet, oito usados no multi-draw real. Hi-Z conservador retirou um objeto com profundidade opaca atual sem alterar os pixels."}, {"criterio": "LOD/HLOD, streaming de malhas/texturas e geometria/texturas…
- **Limites:** Rota opt-in headless, não substitui Space3D nativo nem prova desempenho em jogo 3D.; Mesa llvmpipe e janelas SDL dummy, sem GPU, headset ou monitor físico verificado.; Comunicação entre contextos Mesa passa pela CPU; residência tem limites explícitos e não garante ganho de desempenho.; Pele subsuperficial, vidro, água e volume são modelos bounded descritos no guia.; Ray/path tracing opcionais não implementados neste caminho; nenhuma publicação ou arte final nova.
- **Recibos e documentação:** [`docs/evidence/BYOA-87-RENDERIZACAO-3D.json`](../../docs/evidence/BYOA-87-RENDERIZACAO-3D.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-16"></a>
## 16. Iluminação

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Bake e probes 3D por raios CPU, sombras e cascatas, ambiente panorâmico, um salto indireto, reflexão, neblina e exposição com orçamento.
- **Código/funções:** [`tools/mossrail_lighting.py`](../../tools/mossrail_lighting.py) · [`tools/mossrail_light_direct.py`](../../tools/mossrail_light_direct.py) · [`tools/mossrail_light_indirect.py`](../../tools/mossrail_light_indirect.py) · [`need`](../../tools/mossrail_lighting.py#L15), [`num`](../../tools/mossrail_lighting.py#L17), [`integer`](../../tools/mossrail_lighting.py#L19), [`dot`](../../tools/mossrail_light_direct.py#L9), [`plus`](../../tools/mossrail_light_direct.py#L13), [`minus`](../../tools/mossrail_light_direct.py#L17), [`indirect`](../../tools/mossrail_light_indirect.py#L7)
- **Algoritmos/mecanismos:** Integração de luz e bake reproduzível com comparação de captura.; Deterministic diagnostic 3D lighting and bake for authored probes.; Deterministic Lambert lights and actual scene-ray shadow samples.; Local hemispheric AO, one ray-traced bounce and reflection.
- **Testes:** [`tests/test_mossrail_light_direct.py`](../../tests/test_mossrail_light_direct.py) · [`tests/test_mossrail_lighting.py`](../../tests/test_mossrail_lighting.py) · `make test-lighting-bake` → 0; `./mossrail lighting bake --scene fixtures/lighting/studio.json` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-74-ILUMINACAO-3D.json": {"requirements": [{"criterio": "Luzes direcionais, pontuais, spot, área, sky e iluminação estática/dinâmica", "resultado": "pass", "observacao": "Raios reais contra volume: oclusão total no ponto, parcial em 8/9 da área, fora de cone sem contribuição e movimento da fonte por tick validado por oráculo em distância conhecida."}, {"criterio": "Lightmaps, baking, probes difuso/reflexão, IBL e iluminação indireta", "resultado": "pass", "observacao": "Lightmap RGB por receptor com fonte pinada, ambiente panorâmico bilinear dia/noite, reflexão em emissivo e difusa de um salto com contraste de AO conferido numericamente."}, {"criterio": "Volumetria, casc…
- **Limites:** Diagnostic numerical CPU lighting for authored receivers; no hardware ray tracing, recursive GI or game renderer installation.; Reflection based on bounded orthographic screen depth and AABB probes, not a full graphics postprocess for existing games.
- **Recibos e documentação:** [`docs/evidence/BYOA-74-ILUMINACAO-3D.json`](../../docs/evidence/BYOA-74-ILUMINACAO-3D.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-17"></a>
## 17. Pós-processamento

- **Status:** pendente no ledger. Registro original: `pending`.
- **Escopo:** Ver especificação; sem recorte aceito registrado.
- **Código/funções:** Não mapeado.
- **Algoritmos/mecanismos:** Nenhum algoritmo de pós-processamento integral identificado de forma verificável.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Pipeline de pós-processamento e antialiasing, escalabilidade e efeitos.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-18"></a>
## 18. APIs gráficas

- **Status:** pendente no ledger. Registro original: `pending`.
- **Escopo:** Ver especificação; sem recorte aceito registrado.
- **Código/funções:** Não mapeado.
- **Algoritmos/mecanismos:** Não há comprovação de camada multiplataforma Vulkan/DX12/Metal/WebGPU.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Abstração de GPU e backends Vulkan/DX12/Metal/WebGPU.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-19"></a>
## 19. Shaders e materiais

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Grafo GLSL v1, biblioteca, UBO/textura, variantes, preview RGBA e compute SSBO em GLES/desktop Mesa; recarga CAS e exportação por estágio.
- **Código/funções:** [`tools/mossrail_material_pipeline.py`](../../tools/mossrail_material_pipeline.py) · [`need`](../../tools/mossrail_material_pipeline.py#L15), [`vector`](../../tools/mossrail_material_pipeline.py#L19), [`validate`](../../tools/mossrail_material_pipeline.py#L23)
- **Algoritmos/mecanismos:** Validação de grafo de material e atualização de recursos por versão.; Versioned shader material build, in-process CAS reload and source export.
- **Testes:** [`tests/test_mossrail_shader_compute.py`](../../tests/test_mossrail_shader_compute.py) · [`tests/test_mossrail_shader_session.py`](../../tests/test_mossrail_shader_session.py) · [`tests/test_mossrail_shader_quality.py`](../../tests/test_mossrail_shader_quality.py) · [`tests/test_mossrail_material_shader.py`](../../tests/test_mossrail_material_shader.py) · `make test-material-shaders` → 0; `./mossrail material build --recipe fixtures/shader-materials/surface.json --reload fixtures/shader-materials/surface-broken.json --reload fixtures/shader-materials/surface-edit.json` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-67-SHADERS-MATERIAIS.json": {"requirements": [{"criterio": "Linguagem documentada, shader graph, includes/bibliotecas, funções e templates", "resultado": "pass", "observacao": "JSON v1 tipado com DAG de operações escalares/cores, AST de dados e includes por ID/revisão. Código fixo de dois estágios; ciclo de receita rejeitado antes de mexer no ativo."}, {"criterio": "Instâncias, variantes, uniform buffers, texturas, preview e materiais procedurais", "resultado": "pass", "observacao": "UBO std140 de 16 bytes e sampler ativos no driver. Framebuffer RGBA8 foi desenhado e leu cores dos dois ramos do checker, com duas instâncias, nos dois destinos."}, {"criterio": "Compute, s…
- **Limites:** Two GLSL targets executed on Mesa software on one Linux host. No claims on hardware, HLSL, Vulkan, Metal or browsers.; Recipe CAS for preview and export, not a file watcher or native runtime shader GPU backend.; Compute is the bounded storage-buffer transform, and textures are parameterized diagnostic RGBA texels.
- **Recibos e documentação:** [`docs/evidence/BYOA-67-SHADERS-MATERIAIS.json`](../../docs/evidence/BYOA-67-SHADERS-MATERIAIS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-20"></a>
## 20. Física 2D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Física 2D nativa: formas convexas/compostas, sensores, plataformas cinemáticas e unidirecionais, molas/cordas e shape cast contínuo AABB, com regressões independentes.
- **Código/funções:** [`physics/query.cpp`](../../physics/query.cpp) · [`physics/rigid2d.cpp`](../../physics/rigid2d.cpp) · [`physics/rigid_shape2d_extended.cpp`](../../physics/rigid_shape2d_extended.cpp) · [`tools/mossrail_rigid_shape_debug.py`](../../tools/mossrail_rigid_shape_debug.py) · [`pixel`](../../physics/query.cpp#L12), [`valid`](../../physics/query.cpp#L14), [`intersect`](../../physics/query.cpp#L20), [`pixel`](../../physics/rigid2d.cpp#L12), [`limitSpeed`](../../physics/rigid2d.cpp#L23), [`pair`](../../physics/rigid2d.cpp#L27), [`pixel`](../../physics/rigid_shape2d_extended.cpp#L11), [`std`](../../physics/rigid_shape2d_extended.cpp#L13), [`rotate`](../../physics/rigid_shape2d_extended.cpp#L23)
- **Algoritmos/mecanismos:** Consultas geométricas, colisores 2D, sensores e passos de simulação.; Summarize native 2D rigid-body samples and draw a numeric debug overlay.
- **Testes:** [`tests/physics_query_godot.py`](../../tests/physics_query_godot.py) · [`tests/test_rigid_shape2d_extended.cpp`](../../tests/test_rigid_shape2d_extended.cpp) · [`tests/test_mossrail_rigid_extensions.py`](../../tests/test_mossrail_rigid_extensions.py) · [`tests/test_mossrail_rigid_shape_debug.py`](../../tests/test_mossrail_rigid_shape_debug.py) · [`tests/test_mossrail_physics2d_core.py`](../../tests/test_mossrail_physics2d_core.py) · [`tests/test_mossrail_shape_cast.py`](../../tests/test_mossrail_shape_cast.py) · [`tests/rigid2d.py`](../../tests/rigid2d.py) · [`tests/rigid_shape2d.py`](../../tests/rigid_shape2d.py) · [`tests/rigid_shape2d_sweep.py`](../../tests/rigid_shape2d_sweep.py) · [`tests/physics_query.py`](../../tests/physics_query.py) · [`tests/runtime_scene_colliders.py`](../../tests/runtime_scene_colliders.py) · `make test-rigid-extensions` → 0; `python3 tests/physics_query_godot.py build/engine godot` → 0; `build/engine rigid-shape-2d fixtures/rigid-extensions/sensors-force.json` → 0; `build/engine rigid-shape-2d fixtures/rigid-extensions/platforms.json` → 0; `build/engine rigid-shape-2d fixtures/rigid-extensions/convex-joints.json` → 0; `python3 tools/mossrail_rigid_shape_debug.py &lt;native-trace&gt; --tick 50 --out &lt;new-json&gt; --svg &lt;new-svg&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-59-PHYSICS2D-EXTENSIONS.json": {"requirements": [{"criterio": "Corpos estáticos, dinâmicos e cinemáticos e as quatro formas", "resultado": "pass", "observacao": "Solver nativo exercita caixas, círculos, convexos e peças compostas, incluindo inércia analítica; kinematic mass-0 move segundo velocidade e empurra outro corpo."}, {"criterio": "Triggers, sensores, raycasts, shape casts e CCD", "resultado": "pass", "observacao": "Sensor real begin/end sem impulso, raycast e shape cast AABB; CCD clássico comprovado contra obstáculo de 0,2 px a 12.000 px/s. O solver convexo usa subpassos discretos."}, {"criterio": "Fricção, restituição, gravidade, forças, impulsos, juntas, molas…
- **Limites:** Continuous CCD and shape cast cover translated AABBs only. Advanced convex and compound shape solver uses discrete substeps.; Godot comparison covers only the 15 shared AABB queries; no universal comparison or physical handset.; No editor redesign, asset publication, or new game art. Runtime controllers and shaped CPU solver are distinct interfaces.
- **Recibos e documentação:** [`docs/evidence/BYOA-59-PHYSICS2D-EXTENSIONS.json`](../../docs/evidence/BYOA-59-PHYSICS2D-EXTENSIONS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-21"></a>
## 21. Física 3D

- **Status:** pendente no ledger. Registro original: `pending`.
- **Escopo:** Ver especificação; sem recorte aceito registrado.
- **Código/funções:** Não mapeado.
- **Algoritmos/mecanismos:** Nenhum conjunto integral de algoritmos de física 3D comprovado.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Corpos, colisores e constraints 3D validados, performance e debug.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-22"></a>
## 22. Animação 2D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Animação 2D nativa de autoria com rig e deformação, blend por estados, camadas, IK, retarget e onion skin; timeline e controles UI verificados.
- **Código/funções:** [`core/timeline.cpp`](../../core/timeline.cpp) · [`pixel`](../../core/timeline.cpp#L16), [`std`](../../core/timeline.cpp#L21), [`near`](../../core/timeline.cpp#L24)
- **Algoritmos/mecanismos:** Amostragem temporal, transições, crossfade e sincronização.
- **Testes:** [`tests/test_editor_scene_animation_preview.cjs`](../../tests/test_editor_scene_animation_preview.cjs) · [`tests/legacy.py`](../../tests/legacy.py) · [`tests/test_mossrail_animation2d.py`](../../tests/test_mossrail_animation2d.py) · [`tests/timeline.py`](../../tests/timeline.py) · [`tests/animation2d_motion_driver.cpp`](../../tests/animation2d_motion_driver.cpp) · `make test-animation-2d` → 0; `node tests/test_editor_scene_animation_preview.cjs` → 0; `python3 tests/legacy.py build/engine` → 0; `build/engine timeline sample fixtures/timeline/field-signal.json 2.75 2` → 0; `build/engine ui preview --in fixtures/workshop/courier.interface.json --view dialogue --tokens clock:0,8,16` → 0; `build/engine animation-2d sample fixtures/animation2d/harpia.json --rig demos/studio/harpia-mesh.rig.json --palette demos/studio/ponte-mesh.scene.json --out &lt;new-directory&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-53-ANIMATION-2D.json": {"requirements": [{"criterio": "Sprites, sheets, clips, timeline, keyframes, propriedades, curvas e UI", "resultado": "pass", "observacao": "Editor real offline revisou keyframes de sprite sem alterar a pose base. CLI nativa conferiu curva de propriedade e cue em loop. Três PNGs nativos da UI validaram cels 0→8→16 por relógio."}, {"criterio": "Esqueletos, deformação, IK, camadas, animação procedural e retargeting", "resultado": "pass", "observacao": "Harpia real com malha ponderada e layer aditiva mascarada; IK de dois segmentos atingiu (164,126) com comprimentos de 9 px. Retarget para asa renomeada manteve o comprimento de destino."}, {"criterio"…
- **Limites:** Native 2D authoring/sampler and unchanged visual editor; no automatic deployment to every pawn.; One-dimensional blend nodes, explicit compatible retarget hierarchies, and two-link IK.; Technical renders of existing artwork, no original visual assets made or published.
- **Recibos e documentação:** [`docs/evidence/BYOA-53-ANIMATION-2D.json`](../../docs/evidence/BYOA-53-ANIMATION-2D.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-23"></a>
## 23. Animação 3D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Fluxo 3D com blends/máscaras/retarget, IK por cadeias, ragdoll de dois elos, skinning nativo, morph/visemas, takes e stream de poses.
- **Código/funções:** [`core/pose3d.cpp`](../../core/pose3d.cpp) · [`core/skin3d.cpp`](../../core/skin3d.cpp) · [`pixel`](../../core/pose3d.cpp#L15), [`std`](../../core/pose3d.cpp#L17), [`std`](../../core/pose3d.cpp#L18), [`pixel`](../../core/skin3d.cpp#L9), [`std`](../../core/skin3d.cpp#L11), [`std`](../../core/skin3d.cpp#L12)
- **Algoritmos/mecanismos:** Amostragem de pose e skinning com pesos.
- **Testes:** [`tests/test_mossrail_anim3d.py`](../../tests/test_mossrail_anim3d.py) · [`tests/test_mossrail_anim3d_native.py`](../../tests/test_mossrail_anim3d_native.py) · [`tests/pose3d.py`](../../tests/pose3d.py) · [`tests/skin3d.py`](../../tests/skin3d.py) · `make test-animation3d-flow` → 0; `./mossrail animation3d run --plan fixtures/anim3d-flow/workshop.json` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-73-ANIMACAO-3D.json": {"requirements": [{"criterio": "Esqueleto, clipes, blend, estados/camadas, máscaras, root motion e eventos", "resultado": "pass", "observacao": "C++ amostra clipes e resolve hierarquia, notifies e root delta são extraídos por tick; blends e máscara funcionam contra oráculos com transformação e vértices nativos."}, {"criterio": "FK/IK, pés/mãos, look-at, movimento procedural, retarget e seleção", "resultado": "pass", "observacao": "Cadeias rígidas de dois ossos com alvo/polo e look-at; rig estrangeiro é escolhido por features e reatribuído por diferenças do bind. A ponta deformada chega ao alvo sem mudar comprimentos."}, {"criterio": "Física/ragdoll…
- **Limites:** Sequential rigid chain IK, not a global whole-body optimizer; two-link ragdoll against a static plane.; Capture means recorded numeric takes and supplied phoneme timing, not hardware acquisition or speech recognition.; Crowd uses phase-shifted copies of poses, not GPU instancing/independent live agents. No raster art was made.
- **Recibos e documentação:** [`docs/evidence/BYOA-73-ANIMACAO-3D.json`](../../docs/evidence/BYOA-73-ANIMACAO-3D.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-24"></a>
## 24. Controladores de personagens

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Biblioteca e runner cinemático 2D/3D de percursos, ações, rampas/apoios, plataformas, janelas de salto, câmera e varredura de movimento externo.
- **Código/funções:** [`tools/mossrail_controller_camera.py`](../../tools/mossrail_controller_camera.py) · [`physics/query.cpp`](../../physics/query.cpp) · [`camera`](../../tools/mossrail_controller_camera.py#L7), [`pixel`](../../physics/query.cpp#L12), [`valid`](../../physics/query.cpp#L14), [`intersect`](../../physics/query.cpp#L20)
- **Algoritmos/mecanismos:** Sondagens espaciais e controle de personagem em casos testados.; Deterministic camera presets for the kinematic controller.
- **Testes:** [`tests/runtime_scene_colliders.py`](../../tests/runtime_scene_colliders.py) · [`tests/legacy.py`](../../tests/legacy.py) · [`tests/test_mossrail_controller_world.py`](../../tests/test_mossrail_controller_world.py) · [`tests/test_mossrail_controller.py`](../../tests/test_mossrail_controller.py) · [`tests/test_controller_authored_courses.py`](../../tests/test_controller_authored_courses.py) · `make test-character-controller` → 0; `python3 tests/runtime_scene_colliders.py build/engine` → 0; `python3 tests/legacy.py build/engine` → 0; `./mossrail controller run --course fixtures/controller/side-course.json` → 0; `./mossrail controller run --course fixtures/controller/side-platform.json` → 0; `./mossrail controller run --course fixtures/controller/third-person-course.json` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-66-CHARACTER-CONTROLLERS.json": {"requirements": [{"criterio": "Controladores 2D/3D, primeira/terceira pessoa, top-down, side-scroller, isométrico e voo", "resultado": "pass", "observacao": "Presets exercitados pela CLI real com câmeras inteiras distintas, eixo Z fixo na visão lateral, movimento XYZ de voo e nado."}, {"criterio": "Caminhar, correr, salto, agachar, deslizar, escalar, nadar, voo, dash, wall jump/slide e grappling", "resultado": "pass", "observacao": "Testes observam o deslocamento, não só o nome do estado: teto e pouso, abaixar sob viga, subida de escada, nado, dash de 64, chutar na direção da normal X/Z e tração em âncora."}, {"criterio": "Mantling, vaul…
- **Limites:** Authoring/QA kinematic controller runner in Python, not automatically enabled in legacy games. Legacy collider/golden suite is separate.; Integer AABB/slope/volume and camera pose; no arbitrary triangle character collider, ragdoll or raster output. Root motion consumed as input data.
- **Recibos e documentação:** [`docs/evidence/BYOA-66-CHARACTER-CONTROLLERS.json`](../../docs/evidence/BYOA-66-CHARACTER-CONTROLLERS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-25"></a>
## 25. Gameplay Framework

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Framework local ligado ao loop nativo com objetivos, pontuação, spawn/respawn, habilidades, efeitos, tags, progressão e testes nos três gêneros.
- **Código/funções:** [`game/framework_rules.cpp`](../../game/framework_rules.cpp) · [`game/framework_effects.cpp`](../../game/framework_effects.cpp) · [`tools/mossrail_gameplay_portable.py`](../../tools/mossrail_gameplay_portable.py) · [`pixel`](../../game/framework_rules.cpp#L8), [`std`](../../game/framework_rules.cpp#L12), [`selectors`](../../game/framework_rules.cpp#L13), [`pixel`](../../game/framework_effects.cpp#L11), [`std`](../../game/framework_effects.cpp#L14), [`invalid`](../../game/framework_effects.cpp#L16), [`transform`](../../tools/mossrail_gameplay_portable.py#L29), [`main`](../../tools/mossrail_gameplay_portable.py#L52)
- **Algoritmos/mecanismos:** Aplicação de regras, efeitos, estado e integração de observação em runtime.; Attach an optional campaign profile to a copy of the standalone Mossrail Web player.
- **Testes:** [`tests/legacy.py`](../../tests/legacy.py) · [`tests/test_mossrail_gameplay_framework.py`](../../tests/test_mossrail_gameplay_framework.py) · [`tests/test_mossrail_framework_profile.py`](../../tests/test_mossrail_framework_profile.py) · [`tests/test_mossrail_framework_checkpoint.cpp`](../../tests/test_mossrail_framework_checkpoint.cpp) · `make test-gameplay-framework` → 0; `python3 tests/legacy.py build/engine` → 0; `build/engine gameplay-framework run fixtures/gameplay-framework/ronda-neon.json --project demos/portable/ronda-neon --input demos/portable/ronda-neon/input.json --frames 200` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-52-GAMEPLAY-FRAMEWORK.json": {"requirements": [{"criterio": "Modos, estados, jogador, controllers, pawns, spawn e respawn", "resultado": "pass", "observacao": "A CLI vincula controle à Scene nativa; morte, captura e restauração alteram o pawn físico, com tempo externo monotônico."}, {"criterio": "Regras, objetivos, vitória/derrota, pontuação, timers e cooldowns", "resultado": "pass", "observacao": "Objetivo real Ronda Neon no tick 178, derrota por prazo, vitória de sobrevivência, score por coleta e habilidade recusada enquanto em cooldown."}, {"criterio": "Tags, eventos, efeitos, atributos, status, buffs e debuffs", "resultado": "pass", "observacao": "Eventos e tags hab…
- **Limites:** One local native 2D player pawn and world, three exercised native genres.; Opt-in headless runtime; no network, multi-pawn switching or inter-process persistence.; Native fixture commands exercise gameplay without changing legacy project assets.
- **Recibos e documentação:** [`docs/evidence/BYOA-52-GAMEPLAY-FRAMEWORK.json`](../../docs/evidence/BYOA-52-GAMEPLAY-FRAMEWORK.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-26"></a>
## 26. Combate

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Arena ficcional por ticks com volumes 2D/3D, recursos, defesas, combos, projéteis, área/cura, hash de replay e feedback ligado ao mixer.
- **Código/funções:** [`tools/arena-runtime.js`](../../tools/arena-runtime.js) · [`tools/combat-runtime.js`](../../tools/combat-runtime.js) · [`assertSpec`](../../tools/arena-runtime.js#L4), [`cpuEngine`](../../tools/arena-runtime.js#L10), [`normalize`](../../tools/arena-runtime.js#L17), [`compile`](../../tools/combat-runtime.js#L8), [`const`](../../tools/combat-runtime.js#L10), [`features`](../../tools/combat-runtime.js#L11)
- **Algoritmos/mecanismos:** Resolução de ataque por fases e trilhas de ação e reação.
- **Testes:** [`tests/test_mossrail_arena_rules.py`](../../tests/test_mossrail_arena_rules.py) · [`tests/test_mossrail_arena.py`](../../tests/test_mossrail_arena.py) · [`tests/test_mossrail_arena_audio.py`](../../tests/test_mossrail_arena_audio.py) · [`tests/combat_rules_test.py`](../../tests/combat_rules_test.py) · `make test-fantasy-arena` → 0; `./mossrail arena run --scenario fixtures/arena-combat/orchard.json` → 0; `./mossrail arena run --scenario fixtures/arena-combat/orchard.json --format feedback-track` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-70-FANTASY-ARENA.json": {"requirements": [{"criterio": "Pools, defesas, tipos, escudos e volumes de contato 2D/3D", "resultado": "pass", "observacao": "Desfechos analíticos de armadura/resistência/escudo e recurso no CLI. Orbe de fantasia varre volume fino em 3D, feixe instantâneo respeita política de fogo amigo. Golpes curtos, área e cura demonstrados."}, {"criterio": "Combos, bloqueio, esquiva, aparo, carga, knockback, stagger e alvo", "resultado": "pass", "observacao": "Janela de recarga com dívida exata, dois disparos carregados observados em frames distintos, combo incrementa. O reducer aplica janelas de guarda, crítico tipado, deslocamentos, cura e invulnerabilida…
- **Limites:** Fictional game abstraction in an offline tick runner; not shared-world network play or real-world weapon modelling.; Audio cue integration tested with the offline mixer; visual/animation cues are typed outputs for a consumer, not graphics produced by the arena.
- **Recibos e documentação:** [`docs/evidence/BYOA-70-FANTASY-ARENA.json`](../../docs/evidence/BYOA-70-FANTASY-ARENA.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-27"></a>
## 27. Inventário e equipamentos

- **Status:** parcial. Registro original: `partial`.
- **Escopo:** Inventário Web/Node por transação: slots, peso, stacks, equipamento, durabilidade, moedas, crafting, snapshot versionado e recompensas de missão. O bridge portátil recebe interação e chegada da engine, valida as transações e preserva a simulação.
- **Código/funções:** [`tools/game-inventory-runtime.js`](../../tools/game-inventory-runtime.js) · [`tools/gameplay-quest-inventory.js`](../../tools/gameplay-quest-inventory.js) · [`Error`](../../tools/game-inventory-runtime.js#L10), [`object`](../../tools/game-inventory-runtime.js#L14), [`integer`](../../tools/game-inventory-runtime.js#L21), [`Error`](../../tools/gameplay-quest-inventory.js#L8), [`exact`](../../tools/gameplay-quest-inventory.js#L12), [`integer`](../../tools/gameplay-quest-inventory.js#L17)
- **Algoritmos/mecanismos:** Inventário por slot/peso, transações e snapshots versionados.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Loot/drop e integração nativa, lojas, baús, trocas, saves duráveis e replicação.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-28"></a>
## 28. Missões e narrativa

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Redutor compartilhado para narrativa e replay nativo, missões em três tipos e ramificações guiadas por eventos, diário/codex e interface Web de escolhas localizadas, legendas e mídia local.
- **Código/funções:** [`tools/mossrail_narrative_native.cjs`](../../tools/mossrail_narrative_native.cjs) · [`tools/quest-web-runtime.js`](../../tools/quest-web-runtime.js) · [`tools/portable_runtime/package_narrative.py`](../../tools/portable_runtime/package_narrative.py) · [`fail`](../../tools/mossrail_narrative_native.cjs#L16), [`requireThat`](../../tools/mossrail_narrative_native.cjs#L21), [`exact`](../../tools/mossrail_narrative_native.cjs#L25), [`Error`](../../tools/quest-web-runtime.js#L4), [`object`](../../tools/quest-web-runtime.js#L14), [`list`](../../tools/quest-web-runtime.js#L19), [`need`](../../tools/portable_runtime/package_narrative.py#L26), [`sha`](../../tools/portable_runtime/package_narrative.py#L31), [`objects`](../../tools/portable_runtime/package_narrative.py#L35)
- **Algoritmos/mecanismos:** Progressão por estados, ramificações e validação de flags.; Rebuild a pinned portable game with reviewed localized narrative and voice.
- **Testes:** [`tests/test_mossrail_narrative_view.cjs`](../../tests/test_mossrail_narrative_view.cjs) · [`tests/test_mossrail_package_narrative.py`](../../tests/test_mossrail_package_narrative.py) · [`tests/test_mossrail_narrative_native.py`](../../tests/test_mossrail_narrative_native.py) · [`tests/test_mossrail_narrative_detour.py`](../../tests/test_mossrail_narrative_detour.py) · [`tests/test_mossrail_narrative_session.cjs`](../../tests/test_mossrail_narrative_session.cjs) · [`tests/quest_runtime.cjs`](../../tests/quest_runtime.cjs) · [`tests/test_mossrail_narrative_player.cjs`](../../tests/test_mossrail_narrative_player.cjs) · `make test-portable-narrative PORTABLE_BUILD=../runtime06-web` → 0; `node tests/test_mossrail_narrative_view.cjs` → 0; `node tools/mossrail_narrative_native.cjs replay fixtures/narrative-portable/ronda.json &lt;native-200-frame-trace&gt; fixtures/narrative-portable/actions.json` → 0; `node tools/mossrail_narrative_native.cjs replay fixtures/narrative-portable/ronda.json &lt;native-300-frame-detour&gt; fixtures/narrative-portable/actions-decline.json` → 0; `python3 tools/portable_runtime/package_narrative.py ../runtime06-web --profile fixtures/narrative-portable/ronda.json --media-root &lt;reviewed-fixture&gt; --out &lt;new-html&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-55-NARRATIVE-QUESTS.json": {"requirements": [{"criterio": "Missões principais, secundárias, opcionais, encadeadas e ramificadas", "resultado": "pass", "observacao": "Ronda Neon real completa três tipos; recusar a proposta exige retornar ao Keeper e o segundo encontro é confirmado no tick 280."}, {"criterio": "Objetivos, pré-requisitos, recompensas, condições e gatilhos", "resultado": "pass", "observacao": "A interação real abre missão e diálogo; a saída física só libera a rota autorizada; confiança destrava a missão paralela e conclusão habilita o arquivo opcional."}, {"criterio": "Árvore de diálogos, escolhas, consequências, flags, relações, reputação, codex e diário",…
- **Limites:** One local native scene replay and one portable browser player. No remote autosaving, editor redesign, physical device or external services.; Structural reachability and reproducible scenario branches, not a universal winning-path theorem.
- **Recibos e documentação:** [`docs/evidence/BYOA-55-NARRATIVE-QUESTS.json`](../../docs/evidence/BYOA-55-NARRATIVE-QUESTS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-29"></a>
## 29. Câmeras

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Direção de câmeras 3D com cinco modos, projeções, colisão, prioridades e janelas split/PiP reais, junto ao enquadramento/trilhos 2D nativos.
- **Código/funções:** [`tools/mossrail_camera_director.py`](../../tools/mossrail_camera_director.py) · [`tools/mossrail_camera_geometry.py`](../../tools/mossrail_camera_geometry.py) · [`tools/mossrail_camera.py`](../../tools/mossrail_camera.py) · [`need`](../../tools/mossrail_camera_director.py#L22), [`ident`](../../tools/mossrail_camera_director.py#L27), [`integer`](../../tools/mossrail_camera_director.py#L31), [`require`](../../tools/mossrail_camera_geometry.py#L11), [`number`](../../tools/mossrail_camera_geometry.py#L16), [`point`](../../tools/mossrail_camera_geometry.py#L20), [`need`](../../tools/mossrail_camera.py#L30), [`raw`](../../tools/mossrail_camera.py#L35), [`check`](../../tools/mossrail_camera.py#L47)
- **Algoritmos/mecanismos:** Posicionamento por limites, interpolação e enquadramento.; Bounded per-channel camera direction over actual native 3D observations.; Camera obstruction against bounded native-style solid 3D boxes.; Drive virtual cameras against the same native 3D simulation and compose its views.
- **Testes:** [`tests/test_mossrail_camera_geometry.py`](../../tests/test_mossrail_camera_geometry.py) · [`tests/test_mossrail_camera_composite.py`](../../tests/test_mossrail_camera_composite.py) · [`tests/test_mossrail_camera_director_model.py`](../../tests/test_mossrail_camera_director_model.py) · [`tests/test_mossrail_camera_director.py`](../../tests/test_mossrail_camera_director.py) · [`tests/test_space3d_camera_view.py`](../../tests/test_space3d_camera_view.py) · [`tests/space3d.py`](../../tests/space3d.py) · [`tests/test_mossrail_cinematic_camera.py`](../../tests/test_mossrail_cinematic_camera.py) · `make test-camera-director` → 0; `python3 tools/mossrail_camera.py --engine build/engine --world fixtures/camera-director/terrace.json --profile fixtures/camera-director/profile.json --out &lt;new-directory&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-57-CAMERA-DIRECTOR.json": {"requirements": [{"criterio": "2D, 3D, ortográfica, perspectiva, primeira/terceira pessoa, isométrica e top-down", "resultado": "pass", "observacao": "2D nativo muda pixels com o tempo fixo; Space3D captura os cinco modos com projeções reais e mantém o tick da simulação."}, {"criterio": "Follow, smoothing, damping, bounds, dead zones, shake, zoom, colisão, tracking e framing", "resultado": "pass", "observacao": "Diretor determinístico tem seguimento amortecido, limites e zona morta, âncoras e zoom; obstáculo real recua a câmera sem deslocar o jogador."}, {"criterio": "Prioridades, blending, câmeras cinematográficas/virtuais e transições", "res…
- **Limites:** Opt-in native headless 3D and existing 2D authored cinema; not automatic gameplay in all runtimes.; Split/PiP are two views of one scene, not a multiplayer feature; AABB camera occlusion, not concave mesh support.
- **Recibos e documentação:** [`docs/evidence/BYOA-57-CAMERA-DIRECTOR.json`](../../docs/evidence/BYOA-57-CAMERA-DIRECTOR.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-30"></a>
## 30. IA tradicional de gameplay

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Simulação ficcional 2D de NPCs com percepção, quatro modos de decisão, necessidades/rotinas GOAP, A*, formação e debug verificável.
- **Código/funções:** [`tools/mossrail_npc_sim.py`](../../tools/mossrail_npc_sim.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`need`](../../tools/mossrail_npc_sim.py#L19), [`integer`](../../tools/mossrail_npc_sim.py#L24), [`ident`](../../tools/mossrail_npc_sim.py#L28), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Simulação de estados e objetivos de NPC com sequência de ações e traço.; Bounded deterministic NPC simulation for authored, fictional gameplay grids.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_npc_perception.py`](../../tests/test_mossrail_npc_perception.py) · [`tests/test_mossrail_npc_steering.py`](../../tests/test_mossrail_npc_steering.py) · [`tests/test_mossrail_npc_decision.py`](../../tests/test_mossrail_npc_decision.py) · [`tests/test_mossrail_npc_needs.py`](../../tests/test_mossrail_npc_needs.py) · [`tests/test_mossrail_npc_sim_cli.py`](../../tests/test_mossrail_npc_sim_cli.py) · [`tests/test_mossrail_npc_supply_cli.py`](../../tests/test_mossrail_npc_supply_cli.py) · `make test-agent-npc-sim` → 0; `./mossrail npc simulate --scenario fixtures/npc-simulation/watchpost.json --require-goal` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-47-GAMEPLAY-AI.json": {"requirements": [{"criterio": "FSM/HFSM, behavior trees, utility, GOAP, blackboards e decision trees", "resultado": "pass", "observacao": "Quatro controladores reais e distintos alimentados por blackboards; máquina hierárquica retém estado e planejador GOAP real gera busca/consumo de suprimento com efeito condicionado à chegada."}, {"criterio": "Steering, visão, audição, memória, ameaças e alvos", "resultado": "pass", "observacao": "Grade fictícia com A* e colisão, linha de visão nativa-equivalente, som por distância/ruído, ameaça identificada por estímulo e relações, memória expira sem vazar posição atual."}, {"criterio": "Patrulha, perseguição, …
- **Limites:** Deterministic fictional 2D grid with four documented controllers; not an NPC runtime wired into every game.; GOAP receipt records a plan; actual simulated movement/contact is required before needs change.
- **Recibos e documentação:** [`docs/evidence/BYOA-47-GAMEPLAY-AI.json`](../../docs/evidence/BYOA-47-GAMEPLAY-AI.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-31"></a>
## 31. Navegação

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Grade A* 2D nativa e malha convexa 3D offline de tiles verificados, portais, enlaces de nível, modos, obstáculos e fluxo/multidão discretos, com diagnóstico.
- **Código/funções:** [`tools/mossrail_nav_router.py`](../../tools/mossrail_nav_router.py) · [`tools/mossrail_nav_mesh.py`](../../tools/mossrail_nav_mesh.py) · [`tools/mossrail_nav_crowd.py`](../../tools/mossrail_nav_crowd.py) · [`tools/mossrail_navigation_world.py`](../../tools/mossrail_navigation_world.py) · [`need`](../../tools/mossrail_nav_router.py#L13), [`Router`](../../tools/mossrail_nav_router.py#L18), [`need`](../../tools/mossrail_nav_mesh.py#L25), [`exact`](../../tools/mossrail_nav_mesh.py#L30), [`ident`](../../tools/mossrail_nav_mesh.py#L34), [`need`](../../tools/mossrail_nav_crowd.py#L16), [`identifier`](../../tools/mossrail_nav_crowd.py#L21), [`path`](../../tools/mossrail_nav_crowd.py#L25), [`need`](../../tools/mossrail_navigation_world.py#L26)
- **Algoritmos/mecanismos:** Busca de caminho, representação navegável e coordenação de tráfego.; Deterministic bounded routing on an already validated convex tile mesh.; Validate a sparse 3D navigation surface and assemble mode-aware portals.; Deterministic disjoint node reservations for a bounded navmesh crowd.
- **Testes:** [`tests/navigation.py`](../../tests/navigation.py) · [`tests/test_mossrail_nav_tiles.py`](../../tests/test_mossrail_nav_tiles.py) · [`tests/test_mossrail_nav_mesh.py`](../../tests/test_mossrail_nav_mesh.py) · [`tests/test_mossrail_nav_router.py`](../../tests/test_mossrail_nav_router.py) · [`tests/test_mossrail_nav_crowd.py`](../../tests/test_mossrail_nav_crowd.py) · [`tests/test_mossrail_nav_locate.py`](../../tests/test_mossrail_nav_locate.py) · [`tests/test_mossrail_navigation_world.py`](../../tests/test_mossrail_navigation_world.py) · `make test-world-navigation` → 0; `python3 tests/navigation.py build/engine --godot` → 0; `python3 tools/mossrail_navigation_world.py --manifest fixtures/nav-world/world.json --plan fixtures/nav-world/route-plan.json` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-60-WORLD-NAVIGATION.json": {"requirements": [{"criterio": "A*, navmesh, grids, graphs, links/off-mesh, 2D/3D e múltiplos níveis", "resultado": "pass", "observacao": "A* nativo na grade 2D, e malha 3D autorada com portais XYZ e ligação de um sentido entre Y=0 e Y=3. A rota real custa 10000."}, {"criterio": "Dinâmica incremental, obstáculos, avoidance, multidões e mundos abertos", "resultado": "pass", "observacao": "Tiles verificados só quando ativados; máscara de obstáculo bloqueia/reabre sem reconstruir grafo, resolução discreta da multidão previne ocupação ou troca de nós."}, {"criterio": "Flow fields, smoothing, custos, voo, água, veículos e alcance", "resultado": "pa…
- **Limites:** Bounded offline authored convex navigation and explicit tile activation; no automatic live-world streaming or physics/controller deployment.; Modes constrain graph traversal and are not aircraft/hydrodynamics/vehicle simulation.; Discrete node/edge reservations are not continuous model avoidance; only shared 2D grid query behavior was compared with Godot.
- **Recibos e documentação:** [`docs/evidence/BYOA-60-WORLD-NAVIGATION.json`](../../docs/evidence/BYOA-60-WORLD-NAVIGATION.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-32"></a>
## 32. Terrenos e mundos abertos

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Terreno regional com campo procedural, edição esparsa, malha LOD costurada, cache, checkpoint, clima e vegetação programáveis.
- **Código/funções:** [`tools/mossrail_region_stream.py`](../../tools/mossrail_region_stream.py) · [`need`](../../tools/mossrail_region_stream.py#L5), [`ref`](../../tools/mossrail_region_stream.py#L8), [`stream`](../../tools/mossrail_region_stream.py#L11)
- **Algoritmos/mecanismos:** Carregamento regional sob demanda e consistência de fronteiras.; Bounded region residency with deterministic LOD and actual payload loads.
- **Testes:** [`tests/test_mossrail_region_state.py`](../../tests/test_mossrail_region_state.py) · [`tests/test_mossrail_open_world.py`](../../tests/test_mossrail_open_world.py) · [`tests/test_mossrail_terrain3d.py`](../../tests/test_mossrail_terrain3d.py) · `make test-open-world` → 0; `./mossrail world-stream run --plan fixtures/open-world/regions.json` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-76-OPEN-WORLD.json": {"requirements": [{"criterio": "Escultura, altura, pintura, camadas e materiais", "resultado": "pass", "observacao": "Escultura e maquete nativa preservadas; alterações absolutas no campo regional recompõem o ponto de borda e são restauradas de um checkpoint vinculado."}, {"criterio": "LOD, streaming e persistência regional", "resultado": "pass", "observacao": "Borda com nove vértices idênticos em LODs diferentes, invalidação explícita e descarte/reload; verificação de base e checksum."}, {"criterio": "Biomas, montanhas, vales, cavernas, águas e caminhos", "resultado": "pass", "observacao": "Campo coerente global, estratos, cortes de boca na malha e…
- **Limites:** Bounded headless spatial data and mesh; not volumetric cave rendering, physics terrain, asynchronous disk streaming or fluid simulation.
- **Recibos e documentação:** [`docs/evidence/BYOA-76-OPEN-WORLD.json`](../../docs/evidence/BYOA-76-OPEN-WORLD.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-33"></a>
## 33. Geração procedural

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Geradores 2D determinísticos de terreno, estrutura e tiles; ecologia por L-system/grafo, campos, validação, distribuição e regeneração local com visualização nativa.
- **Código/funções:** [`tools/mossrail_procedural.py`](../../tools/mossrail_procedural.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`need`](../../tools/mossrail_procedural.py#L21), [`integer`](../../tools/mossrail_procedural.py#L26), [`point`](../../tools/mossrail_procedural.py#L30), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Geração condicionada a semente com checagem de consistência regional.; Seeded native-preview procedural generation with explicit, checked boundaries.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_proc_noise.py`](../../tests/test_mossrail_proc_noise.py) · [`tests/test_mossrail_proc_structures.py`](../../tests/test_mossrail_proc_structures.py) · [`tests/test_mossrail_proc_wfc.py`](../../tests/test_mossrail_proc_wfc.py) · [`tests/test_mossrail_proc_ecology.py`](../../tests/test_mossrail_proc_ecology.py) · [`tests/test_mossrail_proc_family.py`](../../tests/test_mossrail_proc_family.py) · [`tests/test_mossrail_procedural_cli.py`](../../tests/test_mossrail_procedural_cli.py) · `make test-agent-procedural` → 0; `./mossrail procedural generate --plan fixtures/procedural/lab.json --require-pass` → 0; `./mossrail procedural generate --plan fixtures/procedural/lab.json --region 20 7 6 6 --variant 4190 --require-pass` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-43-PROCEDURAL.json": {"requirements": [{"criterio": "Terrenos, mapas, níveis, dungeons, cavernas, cidades/estruturas, biomas, texturas e materiais", "resultado": "pass", "observacao": "Campos Perlin/Simplex/Voronoi, cavernas celulares, salas BSP, tiles urbanos autoráveis por adjacências WFC; mapas, materiais/biomas e textura numérica com preview nativo de geometria, sem arte final."}, {"criterio": "Vegetação, encontros, loot e missões por regras", "resultado": "pass", "observacao": "L-system de vegetação limitado, marcadores determinísticos sobre células transitáveis, encontros, loot e grafo acíclico objetivo→recurso."}, {"criterio": "Algoritmos, grafos e restrições", "…
- **Limites:** 2D bounded authoring pipeline; generated texture field is numeric data, not final visual art.; City layouts need authored WFC catalogs; tile adjacency does not impose specific architecture.; Quest and ecology output is a rules/placement result, not automatic gameplay wiring.
- **Recibos e documentação:** [`docs/evidence/BYOA-43-PROCEDURAL.json`](../../docs/evidence/BYOA-43-PROCEDURAL.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-34"></a>
## 34. Áudio profissional

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Mixer de produção PCM offline com espacialização 2D/3D, buses/DSP, leitura em blocos, eventos de gameplay/animação, voz WAV local e síntese/MML nativa preservada.
- **Código/funções:** [`tools/mossrail_audio_mix.py`](../../tools/mossrail_audio_mix.py) · [`tools/mossrail_audio_spatial.py`](../../tools/mossrail_audio_spatial.py) · [`tools/mossrail_audio_dsp.py`](../../tools/mossrail_audio_dsp.py) · [`need`](../../tools/mossrail_audio_mix.py#L30), [`shape`](../../tools/mossrail_audio_mix.py#L34), [`scalar`](../../tools/mossrail_audio_mix.py#L38), [`require`](../../tools/mossrail_audio_spatial.py#L15), [`finite`](../../tools/mossrail_audio_spatial.py#L20), [`vector`](../../tools/mossrail_audio_spatial.py#L24), [`need`](../../tools/mossrail_audio_dsp.py#L18), [`validate`](../../tools/mossrail_audio_dsp.py#L22), [`signal`](../../tools/mossrail_audio_dsp.py#L36)
- **Algoritmos/mecanismos:** Mixagem, espacialização e operações DSP; emissão sem dispositivo.; Offline native-event stereo mixer with verified local PCM media.; Offline direct-path sound gain, pan and Doppler in bounded score geometry.; Deterministic bounded stereo DSP for the offline declarative mixer.
- **Testes:** [`tests/test_mossrail_audio_automation.py`](../../tests/test_mossrail_audio_automation.py) · [`tests/test_mossrail_audio_stage.py`](../../tests/test_mossrail_audio_stage.py) · [`tests/test_mossrail_audio_spatial.py`](../../tests/test_mossrail_audio_spatial.py) · [`tests/test_mossrail_audio_dsp.py`](../../tests/test_mossrail_audio_dsp.py) · [`tests/test_mossrail_audio_mix.py`](../../tests/test_mossrail_audio_mix.py) · [`tests/workshop.py`](../../tests/workshop.py) · `make test-spatial-audio` → 0; `python3 tools/mossrail_audio_mix.py --score fixtures/audio-mix/score.json --media-root fixtures/workshop --telemetry &lt;native-200-frame-trace&gt; --out &lt;new-dir&gt;` → 0; `build/engine --sfx demos/portable/ronda-neon/sfx/coin.json --seed 42 --out &lt;new-wav&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-62-SPATIAL-AUDIO.json": {"requirements": [{"criterio": "Áudio 2D/3D, fontes, listener, buses, volume, pan, pitch, Doppler, atenuação e obstrução", "resultado": "pass", "observacao": "Score de Ronda e os testes espaciais verificam pan, velocidade relativa e caminho direto; o WAV real contém canais distintos e grupos com medidores."}, {"criterio": "Reverb, eco, delay, chorus, distorção, EQ, compressão, limiting, filtros e sidechain", "resultado": "pass", "observacao": "Processamento estéreo medido com impulsos e tons. Ducking altera RMS do canal medido sem alterar o canal isolado, com limiter verificado por teste distinto."}, {"criterio": "Música adaptada, transições, cro…
- **Limites:** Offline USB-free rendered PCM; no actual physical device, real-time fallback, HRTF or commercial middleware.; Opt-in declarative producer; dynamic events follow observed first timestamps and fades, not live audiovisual deployment.; Temporary local synthetic voice for test verification only; no user speech or media distribution.
- **Recibos e documentação:** [`docs/evidence/BYOA-62-SPATIAL-AUDIO.json`](../../docs/evidence/BYOA-62-SPATIAL-AUDIO.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-35"></a>
## 35. Partículas e VFX

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Grafo VFX CPU com emissões, colisões, sub-emissores, presets, LOD, trilhas e preview; execução inteira verificada em Mesa e cues da arena.
- **Código/funções:** [`tools/mossrail_vfx_emit.py`](../../tools/mossrail_vfx_emit.py) · [`tools/mossrail_vfx_compute.py`](../../tools/mossrail_vfx_compute.py) · [`tools/mossrail_vfx_collision.py`](../../tools/mossrail_vfx_collision.py) · [`pick`](../../tools/mossrail_vfx_emit.py#L4), [`spawn`](../../tools/mossrail_vfx_emit.py#L8), [`acceleration`](../../tools/mossrail_vfx_emit.py#L21), [`need`](../../tools/mossrail_vfx_compute.py#L22), [`step_gpu`](../../tools/mossrail_vfx_compute.py#L26), [`require`](../../tools/mossrail_vfx_collision.py#L12), [`integer`](../../tools/mossrail_vfx_collision.py#L17), [`xyz`](../../tools/mossrail_vfx_collision.py#L21)
- **Algoritmos/mecanismos:** Emissão e integração de partículas, colisões e execução de casos em GPU.; Deterministic numeric emitter states; no art generation.; Bounded particle integer integration by actual software GL compute (SSBO).; Exact single-impact swept particle collision for technical game VFX.
- **Testes:** [`tests/test_mossrail_vfx_collision.py`](../../tests/test_mossrail_vfx_collision.py) · [`tests/test_mossrail_vfx.py`](../../tests/test_mossrail_vfx.py) · `make test-particle-vfx` → 0; `./mossrail vfx run --graph fixtures/vfx-graph/impact.json --gpu` → 0; `./mossrail vfx run --graph graph.json --track track.json --gpu` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-71-PARTICLE-VFX.json": {"requirements": [{"criterio": "Emissores em CPU, formas, burst/contínua/eventos e sub-emissores", "resultado": "pass", "observacao": "Grafo técnico com ponto, caixa e faces degeneradas; teste verifica sub-emissão em colisão e morte. Arena fornece eventos reais de impacto nos ticks apresentados 11 e 15."}, {"criterio": "Forças, turbulência, vento, gravidade, colisão e computação gráfica", "resultado": "pass", "observacao": "Varredura bate na parede fina em x10 e inverte vx de +30 para -15. Buffer Mesa executa a integração inteira de 110 passos sem colisão e confere com CPU."}, {"criterio": "Trilhas, ribbons, curvas, visualizações de luz/densidade …
- **Limites:** Structured light, volume density and flipbook metadata; no physical lighting/fluid solver or raster production art.; Mesa software compute checks collision-free integration only; collisions, emission graph and rendering integration are distinct.
- **Recibos e documentação:** [`docs/evidence/BYOA-71-PARTICLE-VFX.json`](../../docs/evidence/BYOA-71-PARTICLE-VFX.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-36"></a>
## 36. Pipeline de assets

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Importação e reimportação em lote por hash, perfis, cache e dependências, RGBA/PCM e ingestão estrutural, thumbnails, recibos por bloco e bundles verificados.
- **Código/funções:** [`tools/mossrail_asset_build.py`](../../tools/mossrail_asset_build.py) · [`tools/asset_inventory.py`](../../tools/asset_inventory.py) · [`need`](../../tools/mossrail_asset_build.py#L27), [`digest`](../../tools/mossrail_asset_build.py#L32), [`package`](../../tools/mossrail_asset_build.py#L36), [`InventoryError`](../../tools/asset_inventory.py#L39), [`fail`](../../tools/asset_inventory.py#L45), [`valid_component`](../../tools/asset_inventory.py#L49)
- **Algoritmos/mecanismos:** Inventário de assets e rebuild seletivo por referências.; Pinned offline asset build, reimport, dependency keys and chunk receipts.; Versioned, offline, read-only Mossrail asset inventory and provenance verification.
- **Testes:** [`tests/test_mossrail_asset_cache.py`](../../tests/test_mossrail_asset_cache.py) · [`tests/test_mossrail_asset_data_models.py`](../../tests/test_mossrail_asset_data_models.py) · [`tests/test_mossrail_asset_media_image.py`](../../tests/test_mossrail_asset_media_image.py) · [`tests/test_mossrail_asset_build.py`](../../tests/test_mossrail_asset_build.py) · [`tests/asset_inventory.py`](../../tests/asset_inventory.py) · [`tests/scene_bundle.py`](../../tests/scene_bundle.py) · [`tests/scene_bundle_verify.py`](../../tests/scene_bundle_verify.py) · `make test-asset-pipeline` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-65-ASSET-PIPELINE.json": {"requirements": [{"criterio": "Lote, reimportação automática, cache e dependências fixadas", "resultado": "pass", "observacao": "A CLI processa plano inteiro por ordenação determinística, valida pins e recusa dependências ausentes ou cíclicas. Após troca do pin, refaz exatamente a fonte e seu dependente. A volta do mesmo perfil com campos reordenados dá hits."}, {"criterio": "Conversão, compressão, thumbnails, metadados, memória e configurações", "resultado": "pass", "observacao": "PNG mantém todos os pixels RGBA da Clareira. JPEG/WebP/TIFF testados no decoder, thumbnails nearest e limites. Áudio real normaliza 24 kHz PCM16; cópias locais curta…
- **Limites:** Local profile and supported format subsets only; optional SVG, EXR, HDR, KTX2, FBX, USD, WOFF2 and BVH are not enabled.; Video, fonts, maps and models are bounded structural intake, not runtime decode/renderability or device proof.; Streaming refers to exported bytes, not renderer-managed live asset streaming. Provenance fields are declared, not license adjudication.
- **Recibos e documentação:** [`docs/evidence/BYOA-65-ASSET-PIPELINE.json`](../../docs/evidence/BYOA-65-ASSET-PIPELINE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-37"></a>
## 37. Produção artística

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Fluxo artístico local de recorte/atlas RGBA e intercâmbio Aseprite/OpenRaster; CSG/LOD/UV/TBN e bake amostral via Blender, ligado a módulos existentes.
- **Código/funções:** [`tools/mossrail_art_workflow.py`](../../tools/mossrail_art_workflow.py) · [`need`](../../tools/mossrail_art_workflow.py#L15), [`digest`](../../tools/mossrail_art_workflow.py#L18), [`visible`](../../tools/mossrail_art_workflow.py#L20)
- **Algoritmos/mecanismos:** Preparação verificável de sprites e malhas com rastreio de origem.; Pixel-preserving sprite interoperability and technical geometry authoring.
- **Testes:** [`tests/test_mossrail_art_ora.py`](../../tests/test_mossrail_art_ora.py) · [`tests/test_mossrail_art_workflow.py`](../../tests/test_mossrail_art_workflow.py) · [`tests/test_mossrail_art_check.py`](../../tests/test_mossrail_art_check.py) · `make test-art-workflow` → 0; `./mossrail art-workflow sprites --sheet fixtures/workshop/courier-front.png --plan fixtures/art-workflow/courier.json` → 0; `./mossrail art-workflow mesh --recipe fixtures/art-workflow/cut.json --texture fixtures/workshop/courier-front.png` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-75-OFICINA-ARTE.json": {"requirements": [{"criterio": "Edição de sprites, recortes, atlas e colisores", "resultado": "pass", "observacao": "Pega PNG existente no workshop, valida SHA e recorta sem resampling. Compare o RGBA de cada quadro, caixa alfa observada e timeline de duração/metadados."}, {"criterio": "Fluxo modular de produtores de arte e materiais", "resultado": "pass", "observacao": "Consolida contratos existentes de edição tilemap, composição, gradientes/grafos, terrenos, luz, partículas, rigs, animação e colisores sem substituir a interface. PNG gerado por ferramenta autorizada pode entrar com campos de origem; nenhum gerador foi invocado para o exemplo."}, …
- **Limites:** Krita and Aseprite interoperability is through file contracts, not running those GUI apps or native .kra/.ase binaries.; Technical sample bake, supplied PNG and geometry diagnostics only. No generation, upload or new game art was done.
- **Recibos e documentação:** [`docs/evidence/BYOA-75-OFICINA-ARTE.json`](../../docs/evidence/BYOA-75-OFICINA-ARTE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-38"></a>
## 38. Interface de jogos

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Interface declarativa Web offline, navegação e widgets acessíveis, HUD diegético, atlas bitmap/SDF, inspeção e integração no player C++/WASM.
- **Código/funções:** [`tools/ui-web-runtime.js`](../../tools/ui-web-runtime.js) · [`index`](../../tools/ui-web-runtime.js#L4), [`modalChoices`](../../tools/ui-web-runtime.js#L13), [`open`](../../tools/ui-web-runtime.js#L16)
- **Algoritmos/mecanismos:** Layout, composição de controles e transições no ambiente Web.
- **Testes:** [`tests/test_mossrail_game_ui_contract.py`](../../tests/test_mossrail_game_ui_contract.py) · [`tests/test_mossrail_game_ui.py`](../../tests/test_mossrail_game_ui.py) · `make test-game-ui` → 0; `./mossrail game-ui inspect --scene fixtures/game-ui/hud.json` → 0; `./mossrail game-ui render --scene fixtures/game-ui/hud.json` → 0; `Chromium offline portable player smoke using prior WASM and current player template` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-77-INTERFACE-JOGOS.json": {"requirements": [{"criterio": "Componentes declarativos, layout, responsividade, HUD", "resultado": "pass", "observacao": "Fixture de 24 IDs em CSS grid/flex, campos inertes e posição/hierarquia estáveis: Chromium em 360 e 1140 CSS px, sem overflow no modo toque e sem rede."}, {"criterio": "Widgets e navegação", "resultado": "pass", "observacao": "Modal com Tab/Shift+Tab e retorno de foco; abas/direcional, slider, touch tap, HTML sem dependências, e lista de 50 rotas com no máximo 16 nós residentes."}, {"criterio": "Visual, interação, tipos e inspeção", "resultado": "pass", "observacao": "Arraste por ponteiro e teclado, tema e movimento reduzi…
- **Limites:** Web/DOM backend, not native widgets. Gamepad and touch emulated, CSS safe area injected, no physical Android test.; Diegetic projection clips the camera volume, not geometry occlusion. No original game art was added.
- **Recibos e documentação:** [`docs/evidence/BYOA-77-INTERFACE-JOGOS.json`](../../docs/evidence/BYOA-77-INTERFACE-JOGOS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-39"></a>
## 39. Acessibilidade

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Player Web portátil com acessibilidade opcional, preferências, remapeamento, assistência, legendas, filtros e verificação semântica em Chromium real.
- **Código/funções:** [`tools/portable_runtime/accessibility-prefs.js`](../../tools/portable_runtime/accessibility-prefs.js) · [`tools/portable_runtime/accessibility-captions.js`](../../tools/portable_runtime/accessibility-captions.js) · [`tools/portable_runtime/package_accessibility.py`](../../tools/portable_runtime/package_accessibility.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`KeyW`](../../tools/portable_runtime/accessibility-prefs.js#L6), [`KeyE`](../../tools/portable_runtime/accessibility-prefs.js#L7), [`contrast`](../../tools/portable_runtime/accessibility-prefs.js#L10), [`step`](../../tools/portable_runtime/accessibility-captions.js#L6), [`jump`](../../tools/portable_runtime/accessibility-captions.js#L7), [`land`](../../tools/portable_runtime/accessibility-captions.js#L8), [`sha`](../../tools/portable_runtime/package_accessibility.py#L27), [`bounded`](../../tools/portable_runtime/package_accessibility.py#L31), [`verified_wasm`](../../tools/portable_runtime/package_accessibility.py#L42)
- **Algoritmos/mecanismos:** Preferências, entrada alternativa e legendas no player.; Rebuild a pinned portable game with the installed accessibility player.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_accessibility_panel.cjs`](../../tests/test_mossrail_accessibility_panel.cjs) · [`tests/test_mossrail_package_accessibility.py`](../../tests/test_mossrail_package_accessibility.py) · [`tests/test_portable_accessibility_prefs.cjs`](../../tests/test_portable_accessibility_prefs.cjs) · [`tests/test_mossrail_accessibility_captions.cjs`](../../tests/test_mossrail_accessibility_captions.cjs) · [`tests/test_mossrail_accessibility_browser.cjs`](../../tests/test_mossrail_accessibility_browser.cjs) · `make test-portable-accessibility PORTABLE_BUILD=../runtime06-web` → 0; `node tests/test_mossrail_accessibility_panel.cjs` → 0; `python3 tools/portable_runtime/package_accessibility.py ../runtime06-web --transcripts lines.json` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-50-ACCESSIBILITY.json": {"requirements": [{"criterio": "Remapeamento, múltiplos dispositivos e alternativas a ações prolongadas", "resultado": "pass", "observacao": "Entradas reais de teclado remapeado e toque sintético pelo Chromium, Gamepad API simulada, direção alternável e pausa de input na janela de ajustes."}, {"criterio": "Legendas, falantes e sons", "resultado": "pass", "observacao": "Transcrições revisadas por personagem acionadas por evento nativo, identificação de personagem, sons/objetivo anunciáveis, filtragem de spam, amostra nativa de 200 quadros."}, {"criterio": "Tamanho do texto, contraste, daltonismo, redução de movimento e flashes, vista estável", "re…
- **Limites:** Portable web player only; no editor appearance change or source release to a third party.; Real Chromium/AX backend; mobile and gamepad are emulated, no physical hardware or standalone screen reader.; No photosensitivity safety guarantee; authored subtitles are not audio transcription.
- **Recibos e documentação:** [`docs/evidence/BYOA-50-ACCESSIBILITY.json`](../../docs/evidence/BYOA-50-ACCESSIBILITY.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-40"></a>
## 40. Localização

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Catálogo e troca de idioma ao vivo no player Web portátil, auditoria de clipping/ausências, mídia localizada offline e CSV de ida e volta.
- **Código/funções:** [`core/localization_native.cpp`](../../core/localization_native.cpp) · [`tools/portable_runtime/localization-live.js`](../../tools/portable_runtime/localization-live.js) · [`tools/portable_runtime/package_localization.py`](../../tools/portable_runtime/package_localization.py) · [`pixel`](../../core/localization_native.cpp#L9), [`std`](../../core/localization_native.cpp#L11), [`std`](../../core/localization_native.cpp#L12), [`mount`](../../tools/portable_runtime/localization-live.js#L32), [`try`](../../tools/portable_runtime/localization-live.js#L61), [`target`](../../tools/portable_runtime/localization-live.js#L83), [`need`](../../tools/portable_runtime/package_localization.py#L30), [`sha`](../../tools/portable_runtime/package_localization.py#L35), [`bounded_text`](../../tools/portable_runtime/package_localization.py#L39)
- **Algoritmos/mecanismos:** Resolução de textos por idioma e fallback.; Rebuild a pinned portable game with reviewed local translations and media.
- **Testes:** [`tests/test_mossrail_localization_player.cjs`](../../tests/test_mossrail_localization_player.cjs) · [`tests/test_mossrail_accessibility_browser.cjs`](../../tests/test_mossrail_accessibility_browser.cjs) · [`tests/localization.cjs`](../../tests/localization.cjs) · [`tests/localization_cli.py`](../../tests/localization_cli.py) · [`tests/test_mossrail_localization_exchange.py`](../../tests/test_mossrail_localization_exchange.py) · [`tests/test_mossrail_package_localization.py`](../../tests/test_mossrail_package_localization.py) · [`tests/test_mossrail_localization_live.cjs`](../../tests/test_mossrail_localization_live.cjs) · [`tests/test_mossrail_localization_media.cjs`](../../tests/test_mossrail_localization_media.cjs) · `make test-portable-localization PORTABLE_BUILD=../runtime06-web` → 0; `node tests/test_mossrail_localization_player.cjs ../runtime06-web` → 0; `node tests/test_mossrail_accessibility_browser.cjs ../runtime06-web` → 0; `python3 tools/portable_runtime/package_localization.py ../runtime06-web --catalog fixtures/localization-portable/catalog.json --media-root &lt;fixtures&gt; --out &lt;new-html&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-51-LOCALIZATION.json": {"requirements": [{"criterio": "Arquivos, chaves, idiomas, fallback, plurais, números, datas, moedas e Unicode", "resultado": "pass", "observacao": "Catálogo versionado e auditado pelo motor; Chromium usa Intl com argumentos tipados, plurais e fallback na troca de idiomas."}, {"criterio": "RTL, idiomas asiáticos, shaping e font fallback", "resultado": "pass", "observacao": "Arábico e japonês na interface real do Chromium, direção e controles independentes, shaping e fontes de fallback do host."}, {"criterio": "Imagens, áudio, vídeo e troca em runtime", "resultado": "pass", "observacao": "PNG, WAV PCM e WebM decodificados no HTML portátil sem rede …
- **Limites:** Opt-in portable Web shell and bound UI strings, not all game content or native font shaping.; Host system fonts and browser codecs, emulated mobile viewport, no physical handset.; Only audited DOM boxes; canvas and ancestor clipping are not automatically audited.
- **Recibos e documentação:** [`docs/evidence/BYOA-51-LOCALIZATION.json`](../../docs/evidence/BYOA-51-LOCALIZATION.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-41"></a>
## 41. Cinemáticas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Sequencer offline de cena com trilho, tempo, efeitos, áudio/legendas, lip cues, escolha explícita de ramo, skip e exportação determinística.
- **Código/funções:** [`tools/mossrail_cinematic_camera.py`](../../tools/mossrail_cinematic_camera.py) · [`tools/cinema-web-runtime.js`](../../tools/cinema-web-runtime.js) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`need`](../../tools/mossrail_cinematic_camera.py#L15), [`integer`](../../tools/mossrail_cinematic_camera.py#L20), [`coordinate`](../../tools/mossrail_cinematic_camera.py#L24), [`clock`](../../tools/cinema-web-runtime.js#L4), [`play`](../../tools/cinema-web-runtime.js#L7), [`frame`](../../tools/cinema-web-runtime.js#L10), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Sequenciamento por ticks, enquadramento e estado ao pular.; Stage a native visual scene with camera-rail and optional mouth motion.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/production.py`](../../tests/production.py) · [`tests/test_mossrail_cinematic_timeline.py`](../../tests/test_mossrail_cinematic_timeline.py) · [`tests/test_mossrail_cinematic_camera.py`](../../tests/test_mossrail_cinematic_camera.py) · [`tests/test_mossrail_cinematic_sound.py`](../../tests/test_mossrail_cinematic_sound.py) · [`tests/test_mossrail_cinematic_post.py`](../../tests/test_mossrail_cinematic_post.py) · [`tests/test_mossrail_cinematic_cli.py`](../../tests/test_mossrail_cinematic_cli.py) · `make test-agent-cinematic` → 0; `python3 tests/production.py build/engine` → 0; `./mossrail cinematic render --sequence fixtures/cinematic/clareira-branches.json` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-49-CINEMATICS.json": {"requirements": [{"criterio": "Timeline, sequencer, trilhas, quadros-chave, câmeras, personagens e objetos", "resultado": "pass", "observacao": "Fonte 2D nativa com animação existente, relógio global estável, trilho de câmera interpolado, recorte temporal e prova renderizada."}, {"criterio": "Áudio, eventos, VFX, diálogos e luzes", "resultado": "pass", "observacao": "WAV existente mixado de múltiplas tomadas; marcas de eventos e diálogo/SRT; composição/exposição e fades calculados no PNG, aproveitando iluminação da cena sem criar arte."}, {"criterio": "Transições, rails, splines, foco/DOF, exposição, letterboxing, legendas e lip sync", "resultado":…
- **Limites:** Offline authored branching montage, not an installed gameplay/player or on-canvas editor.; Screen-space 2D focus approximation is not depth-based lens simulation.; Lip cue uses audio peak and an existing node, not phoneme recognition or voice synthesis.
- **Recibos e documentação:** [`docs/evidence/BYOA-49-CINEMATICS.json`](../../docs/evidence/BYOA-49-CINEMATICS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-42"></a>
## 42. Rede

- **Status:** pendente no ledger. Registro original: `pending`.
- **Escopo:** Ver especificação; sem recorte aceito registrado.
- **Código/funções:** Não mapeado.
- **Algoritmos/mecanismos:** Sem rede de gameplay integral comprovada; simulações locais não equivalem.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Rede de gameplay autoritativa, replicação, criptografia e teste de perda de pacotes.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-43"></a>
## 43. Serviços multiplayer

- **Status:** pendente no ledger. Registro original: `pending`.
- **Escopo:** Ver especificação; sem recorte aceito registrado.
- **Código/funções:** Não mapeado.
- **Algoritmos/mecanismos:** Sem serviço multiplayer integral comprovado.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Serviços multiplayer e self-hosting da engine; não confundir com jogos isolados.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-44"></a>
## 44. Persistência

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Slots nativos e SQLite com migração v1→v2, fila assíncrona, uso incremental por chunks, backups explícitos e sincronização autorizada, separação dos dados locais e do servidor.
- **Código/funções:** [`core/checkpoint.cpp`](../../core/checkpoint.cpp) · [`core/scene_checkpoint.cpp`](../../core/scene_checkpoint.cpp) · [`game/framework_checkpoint.cpp`](../../game/framework_checkpoint.cpp) · [`tools/mossrail_save.py`](../../tools/mossrail_save.py) · [`pixel`](../../core/checkpoint.cpp#L16), [`std`](../../core/checkpoint.cpp#L19), [`fault`](../../core/checkpoint.cpp#L23), [`pixel`](../../core/scene_checkpoint.cpp#L8), [`malformed`](../../core/scene_checkpoint.cpp#L10), [`std`](../../core/scene_checkpoint.cpp#L11), [`pixel`](../../game/framework_checkpoint.cpp#L6), [`check`](../../game/framework_checkpoint.cpp#L9), [`Checkpoints`](../../game/framework_checkpoint.cpp#L16)
- **Algoritmos/mecanismos:** Serialização de snapshots, versionamento e recuperação.; Versioned local Mossrail saves and optional explicit private backup sync.
- **Testes:** [`tests/native_checkpoints.py`](../../tests/native_checkpoints.py) · [`tests/test_mossrail_save_cli.py`](../../tests/test_mossrail_save_cli.py) · [`tests/test_mossrail_save_model.py`](../../tests/test_mossrail_save_model.py) · [`tests/test_mossrail_save_store.py`](../../tests/test_mossrail_save_store.py) · [`tests/test_mossrail_save_async.py`](../../tests/test_mossrail_save_async.py) · [`tests/test_mossrail_save_server.py`](../../tests/test_mossrail_save_server.py) · [`tests/test_mossrail_save_https.py`](../../tests/test_mossrail_save_https.py) · [`tests/test_mossrail_save_service.py`](../../tests/test_mossrail_save_service.py) · `make test-versioned-save` → 0; `python3 tests/native_checkpoints.py build/engine` → 0; `python3 tests/test_mossrail_save_cli.py build/engine` → 0; `python3 tools/mossrail_save.py --db &lt;private&gt; capture-native --checkpoint &lt;native-save&gt; --ecs &lt;typed-world&gt;` → 0; `python3 tools/mossrail_save.py --db &lt;private&gt; extract-native --out &lt;new-native-save&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-56-VERSIONED-PERSISTENCE.json": {"requirements": [{"criterio": "Save/load, autosave, slots, checkpoints, escrita incremental e assíncrona", "resultado": "pass", "observacao": "Checkpoints e autosaves do motor em três gêneros; persistência SQLite com reutilização de chunks e fila real FIFO validada, recebimento de commits e erros observável."}, {"criterio": "Serialização de entidades, componentes, mundos; migração, versões e integridade", "resultado": "pass", "observacao": "O CLI preserva bytes do envelope nativo e ECS, migra preferências v1→v2, autentica integridade de estado/chunks e reproduz 100+100 ticks idênticos aos 200 contínuos."}, {"criterio": "Recuperação, back…
- **Limites:** Native headless Linux checkpoints; SQLite stores opted-in profiles/world data rather than auto-saving every GUI or Web application.; Cloud-capable optional client against authorized HTTPS; only local TLS server tested. No cloud provider deployed or account used.; Multiplayer storage namespace separation, not network game/server logic or account provisioning.; Historical recovery is read-only and disk-level backups are separate. No hardware crash/electrical durability guarantee.
- **Recibos e documentação:** [`docs/evidence/BYOA-56-VERSIONED-PERSISTENCE.json`](../../docs/evidence/BYOA-56-VERSIONED-PERSISTENCE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-45"></a>
## 45. Scripting

- **Status:** parcial. Registro original: `partial`.
- **Escopo:** Interpretador declarativo restrito para eventos, sinais, tipos e aritmética via CLI. O player Web opt-in executa o interpretador do grafo sobre eventos de cada quadro C++/WASM. Interpretador C++ v1 integra os mesmos bindings ao loop nativo por flag explícita, sem scripts arbitrários.
- **Código/funções:** [`game/visual_graph.cpp`](../../game/visual_graph.cpp) · [`tools/mossrail_visual_script_runtime.js`](../../tools/mossrail_visual_script_runtime.js) · [`pixel`](../../game/visual_graph.cpp#L13), [`fail`](../../game/visual_graph.cpp#L19), [`keys`](../../game/visual_graph.cpp#L23), [`Error`](../../tools/mossrail_visual_script_runtime.js#L7), [`exact`](../../tools/mossrail_visual_script_runtime.js#L13), [`scalar`](../../tools/mossrail_visual_script_runtime.js#L15)
- **Algoritmos/mecanismos:** Interpretador declarativo restrito e processamento de eventos; não é runtime geral de scripts.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Linguagem/bindings de outros runtimes, depuração com breakpoint/watch/LSP, SDK, módulos externos, corrotinas e recarga.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-46"></a>
## 46. Visual scripting

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Eventos nativos e perfis de grafos tipados para animação, material, VFX, comportamento e shaders, com avaliação, edição/diff e prova real dos adaptadores.
- **Código/funções:** [`game/visual_graph.cpp`](../../game/visual_graph.cpp) · [`tools/mossrail_visual_script_runtime.js`](../../tools/mossrail_visual_script_runtime.js) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`pixel`](../../game/visual_graph.cpp#L13), [`fail`](../../game/visual_graph.cpp#L19), [`keys`](../../game/visual_graph.cpp#L23), [`Error`](../../tools/mossrail_visual_script_runtime.js#L7), [`exact`](../../tools/mossrail_visual_script_runtime.js#L13), [`scalar`](../../tools/mossrail_visual_script_runtime.js#L15), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Interpretador de grafo com validação de tipos e execução por evento.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_visual_script.py`](../../tests/test_mossrail_visual_script.py) · [`tests/test_visual_graph_native.py`](../../tests/test_visual_graph_native.py) · [`tests/test_native_visual_graph_integration.py`](../../tests/test_native_visual_graph_integration.py) · [`tests/test_mossrail_visual_profile_graph.py`](../../tests/test_mossrail_visual_profile_graph.py) · [`tests/test_mossrail_visual_profile_scene.py`](../../tests/test_mossrail_visual_profile_scene.py) · [`tests/test_mossrail_visual_profile_effects.py`](../../tests/test_mossrail_visual_profile_effects.py) · [`tests/test_mossrail_visual_profile_shader.py`](../../tests/test_mossrail_visual_profile_shader.py) · [`tests/test_mossrail_visual_profile_cli.py`](../../tests/test_mossrail_visual_profile_cli.py) · [`tests/test_mossrail_visual_profile_domains.py`](../../tests/test_mossrail_visual_profile_domains.py) · `make test-agent-visual-profiles` → 0; `tests/test_mossrail_visual_script.py tests/test_visual_graph_native.py tests/test_native_visual_graph_integration.py` → 0; `./mossrail visual-script profile --plan fixtures/visual-profile/animation.json` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-48-VISUAL-SCRIPTING.json": {"requirements": [{"criterio": "Grafos de eventos, funções, comportamento e gameplay", "resultado": "pass", "observacao": "Sistema de eventos existente continua nativo e equivalente ao interpretador de referência; perfis comportamentais produzem intenções tipadas."}, {"criterio": "Animação, shaders, materiais e VFX", "resultado": "pass", "observacao": "Trilha de animação consumida pelo render real; material altera o PNG só na cópia; GLSL ES 3.00 emitido e vinculado no Mesa; efeitos mudam RGBA/PCM com telemetria igual."}, {"criterio": "Nós personalizados, subgrafos, variáveis, tipos, condições, loops e eventos", "resultado": "pass", "observacao…
- **Limites:** Typed bounded authored graphs, no arbitrary source/script injection.; GLSL shader linkage is not a GPU render or software/GPU pixel parity claim.; Profile outputs are not silently installed in a game; no changes to the visual editor.
- **Recibos e documentação:** [`docs/evidence/BYOA-48-VISUAL-SCRIPTING.json`](../../docs/evidence/BYOA-48-VISUAL-SCRIPTING.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-47"></a>
## 47. Plugins

- **Status:** pendente no ledger. Registro original: `pending`.
- **Escopo:** Ver especificação; sem recorte aceito registrado.
- **Código/funções:** Não mapeado.
- **Algoritmos/mecanismos:** Sem ABI e ciclo completo de plugins validados.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Sistema de plugins, permissões, manifests, dependências e ABI.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-48"></a>
## 48. Interface principal

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Editor offline: Cena/Prévia/Jogo executável, comandos pesquisáveis, opções de painéis, multi-edição e restauração. Interações e regressões verificadas em Chromium com build WASM real e export validado no motor.
- **Código/funções:** [`tools/scene-editor.html`](../../tools/scene-editor.html)
- **Algoritmos/mecanismos:** Workbench com painéis, estado de seleção e caminhos de edição.
- **Testes:** [`tests/test_editor_workbench.py`](../../tests/test_editor_workbench.py) · `make test-editor-workbench PORTABLE_BUILD=RondaNeonWeb` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-15-EDITOR-INTERFACE.json": {"clauses": ["O editor reúne Cena, Prévia e Game View com um build WASM executável, hierarquia, inspetor, assets e console.", "Toolbar, menus, busca, abas, paleta, atalhos e terminal de comandos do editor acionam funções reais.", "Painéis encaixam ou flutuam, com layouts, workspaces e temas recuperáveis e um espelho de Palco para outra janela.", "Multisseleção e multiedição funcionam no inspetor e na hierarquia, com drag/drop, contexto e transações reversíveis.", "Undo/redo, histórico visível, autosave validado e recuperação de dados corrompidos funcionam na interface integrada."], "integrated_report": "BYOA-15-EDITOR-WORKBENCH.json"}}
- **Limites:** Game View imports an existing local portable build; not live compilation of edited scenes; Editor command terminal is an allowlist, not an OS shell; Second window mirrors the stage read-only; no physical display hardware qualification; Mobile layout tested in Chromium emulation, not physical Android; Source artwork and original non-floating visual identity preserved
- **Recibos e documentação:** [`docs/evidence/BYOA-15-EDITOR-INTERFACE.json`](../../docs/evidence/BYOA-15-EDITOR-INTERFACE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-49"></a>
## 49. Edição de cenas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Autoria de cenas 2D e dos formatos espaciais nativos, com ferramentas e dados exercitados no editor, CLI e runtimes no escopo verificável.
- **Código/funções:** [`tools/scene-editor.html`](../../tools/scene-editor.html) · [`core/scene_graph.cpp`](../../core/scene_graph.cpp) · [`tools/scene-space-editor.html`](../../tools/scene-space-editor.html) · [`pixel`](../../core/scene_graph.cpp#L15), [`std`](../../core/scene_graph.cpp#L17), [`std`](../../core/scene_graph.cpp#L18), [`editor-scene-space.js`](../../tools/scene-space-editor.html#L3)
- **Algoritmos/mecanismos:** Edição de cena com histórico, gizmos, camadas e persistência.
- **Testes:** [`tests/test_editor_scene_authoring.py`](../../tests/test_editor_scene_authoring.py) · [`tests/test_editor_scene_effects.cjs`](../../tests/test_editor_scene_effects.cjs) · [`tests/scene_space_editor.cjs`](../../tests/scene_space_editor.cjs) · [`tests/test_editor_spatial_route.cjs`](../../tests/test_editor_spatial_route.cjs) · [`tests/test_editor_prefab_plan.cjs`](../../tests/test_editor_prefab_plan.cjs) · [`tests/test_editor_scene_animation_preview.cjs`](../../tests/test_editor_scene_animation_preview.cjs) · [`tests/runtime_scene_effects.py`](../../tests/runtime_scene_effects.py) · [`tests/runtime_scene_volumes.py`](../../tests/runtime_scene_volumes.py) · [`tests/runtime_scene_colliders.py`](../../tests/runtime_scene_colliders.py) · [`tests/native_checkpoints.py`](../../tests/native_checkpoints.py) · [`tests/test_mossrail_linked_prefabs.py`](../../tests/test_mossrail_linked_prefabs.py) · [`tests/test_mossrail_terrain3d.py`](../../tests/test_mossrail_terrain3d.py) · [`tests/portable_runtime.py`](../../tests/portable_runtime.py) · `python3 tests/test_editor_scene_authoring.py --engine build/engine` → 0; `node tests/test_editor_scene_effects.cjs tools/scene-editor.html build/engine --runtime-roundtrip` → 0; `node tests/scene_space_editor.cjs tools/scene-space-editor.html build/engine` → 0; `node tests/test_editor_spatial_route.cjs` → 0; `node tests/test_editor_prefab_plan.cjs` → 0; `node tests/test_editor_scene_animation_preview.cjs` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-17-SCENE-EDITING.json": {"clauses": ["Gizmos 2D para posição, rotação e escala locais/globais e pivô de sprite exportável; espaço 3D com pose/escala de caixas, posição de elementos e rotação de malha da maquete.", "Encaixe em grade, vértice e superfície 2D; alinhamento, distribuição, agrupamento e duplicação de ramos com refs internas preservadas.", "Instância por arquivo ou por referência local com SHA-256, materialização nativa e revisão explícita de fontes alteradas.", "Seleção por região/tipo, ocultação e isolamento de ramos e bloqueio de operações, sem alterar os bytes da cena.", "Régua mundial, splines salvas e volumes de autoria com eventos e checkpoint 2D verifi…
- **Limites:** Encaixe e a suíte completa de arranjo são ferramentas 2D; a viewport espacial edita Space3D e Maquette nos seus tipos nativos.; Heightfield é uma malha de maquete, sem física de altura nem streaming. Colisão espacial de sessão por caixas.; Vínculo de prefab resolve na validação/materialização; não atualiza objetos durante o jogo.; A prévia Canvas é aproximada; a paridade pixel/PCM é a do runtime Linux versus WebAssembly.; A autoria de cenas não conclui rig, renderizador, física geral 3D ou editores especializados dos outros tópicos.
- **Recibos e documentação:** [`docs/evidence/BYOA-17-SCENE-EDITING.json`](../../docs/evidence/BYOA-17-SCENE-EDITING.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-50"></a>
## 50. Ferramentas especializadas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Painel offline e CLI de 25 ferramentas especializadas com jobs tipados, edição não destrutiva, backends reais e inspeção de quadros, tabelas e dependências.
- **Código/funções:** [`tools/mossrail_specialized_design.py`](../../tools/mossrail_specialized_design.py)
- **Algoritmos/mecanismos:** Ferramentas especializadas de projeto com verificação de escopo.; Read-only specialized design workflows backed by the local Mossrail CLI.
- **Testes:** [`tests/test_mossrail_specialized.py`](../../tests/test_mossrail_specialized.py) · [`tests/test_editor_specialized.cjs`](../../tests/test_editor_specialized.cjs) · [`tests/test_editor_command_workbench.cjs`](../../tests/test_editor_command_workbench.cjs) · `python3 tests/test_mossrail_specialized.py` → 0; `python3 -m unittest discover -s tests -p test_mossrail_specialized_*.py` → 0; `node tests/test_editor_specialized.cjs` → 0; `node tests/test_editor_command_workbench.cjs` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-81-FERRAMENTAS-ESPECIALIZADAS.json": {"requirements": [{"criterio": "Animation Editor/Graph, Shader, Material e VFX", "resultado": "pass", "observacao": "Amostras 2D/3D nativas, skinning, RGBA Mesa, recusa e aceitação de recarga, grafo com partículas e colisões."}, {"criterio": "Audio Mixer, Terrain, Tilemap e UI", "resultado": "pass", "observacao": "192.000 frames PCM por buses em memória; carga/descarte de regiões, portal alcançado, HUD offline real."}, {"criterio": "Dialogue, Quest, Behavior Tree, Navigation, Cinematic Sequencer e Input", "resultado": "pass", "observacao": "Escolha, missão concluída, NPC chegou no tick 6, navegação custo 10.000, timeline 1.250 ms com…
- **Limites:** Editor offline com arquivos de job/recibo e cópia editável; não são 25 GUIs independentes.; Rede virtual; frame debugger por passe, não instrução GPU. Memória é RSS amostrado, não alocação por objeto.; Sem dispositivo físico, conexões externas, novas artes ou publicação.
- **Recibos e documentação:** [`docs/evidence/BYOA-81-FERRAMENTAS-ESPECIALIZADAS.json`](../../docs/evidence/BYOA-81-FERRAMENTAS-ESPECIALIZADAS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-51"></a>
## 51. Monitoramento de agentes

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Journal e painel local compartilhado por sessão/agente, observações tipadas, inspeção verificada de snapshots e monitor com cancelamento de execução nativa.
- **Código/funções:** [`tools/mossrail_monitor.py`](../../tools/mossrail_monitor.py) · [`tools/mossrail_monitor_runner.py`](../../tools/mossrail_monitor_runner.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`dispatch`](../../tools/mossrail_monitor.py#L8), [`now_ms`](../../tools/mossrail_monitor_runner.py#L29), [`elapsed_ms`](../../tools/mossrail_monitor_runner.py#L33), [`prepare`](../../tools/mossrail_monitor_runner.py#L37), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Observação de processos controlados, trilhas e cancelamento.; Shared CLI view and coordination for bounded local agent sessions.; Track one trusted native headless Mossrail run in a local monitor journal. No arbitrary commands or imported flags are accepted. The operator chooses the native engine and project. This is process monitoring, not a sand…; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_monitor_store.py`](../../tests/test_mossrail_monitor_store.py) · [`tests/test_mossrail_monitor_observations.py`](../../tests/test_mossrail_monitor_observations.py) · [`tests/test_mossrail_monitor_reports.py`](../../tests/test_mossrail_monitor_reports.py) · [`tests/test_mossrail_monitor_scene.py`](../../tests/test_mossrail_monitor_scene.py) · [`tests/test_mossrail_monitor_runner.py`](../../tests/test_mossrail_monitor_runner.py) · [`tests/test_mossrail_monitor_cli.py`](../../tests/test_mossrail_monitor_cli.py) · `make test-agent-monitor` → 0; `./mossrail monitor create/mark/run/status (120 frames native)` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-42-AGENT-MONITOR.json": {"requirements": [{"criterio": "Agentes, sessões, operações, cancelamento e logs", "resultado": "pass", "observacao": "Journal local compartilhado com estados atômicos, execução real com 120 frames e cancelamento real no teste via CLI (nenhum artefato de sessão cancelada)."}, {"criterio": "Arquivos, entidades, componentes, imports, testes, erros, propostas, alterações, diffs, aprovações e conflitos", "resultado": "pass", "observacao": "Tipos de observações restritos e históricos consultáveis; todos os 13 tipos foram testados na CLI. Observação não executa nem autentica a decisão."}, {"criterio": "Histórico, snapshots e estado compartilhado entre …
- **Limites:** Cooperating local monitors only; not a distributed scheduler, authorship proof or sandbox.; Non-lifecycle annotations are declared; their presence does not authorize an action.
- **Recibos e documentação:** [`docs/evidence/BYOA-42-AGENT-MONITOR.json`](../../docs/evidence/BYOA-42-AGENT-MONITOR.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-52"></a>
## 52. Framework de testes

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Framework QA com sete grupos locais, física por propriedades, navegador, Unix/save, estresse e gcov; suporte a recibos de hardware, sem verificação física.
- **Código/funções:** [`tools/mossrail_test_framework.py`](../../tools/mossrail_test_framework.py) · [`catalog`](../../tools/mossrail_test_framework.py#L29), [`native`](../../tools/mossrail_test_framework.py#L42), [`pixels`](../../tools/mossrail_test_framework.py#L53)
- **Algoritmos/mecanismos:** Execução ordenada de casos com coleta de códigos de saída e evidências.; One operational QA scenario across native, web, local transport and hardware evidence.
- **Testes:** Não mapeado. · `./mossrail test-framework run` Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-90-FRAMEWORK-TESTES.json": {"requirements": [{"criterio": "Unidades, integração, componentes, cenas, gameplay, física e regressão", "resultado": "pass", "observacao": "Oráculos nativos, physics batch comparado com implementação independente, replay de 200 quadros e número/compatibilidade de estado verificáveis."}, {"criterio": "Renderização, áudio, UI, localização e acessibilidade", "resultado": "pass", "observacao": "Conferidos pixels e PCM nativos, Chromium headless com locale PT/EN/AR, RTL, teclado, árvore AX, contraste e texto ampliado."}, {"criterio": "Saúde, desempenho, memória, carregamento, estresse, fuzz defensivo, determinismo e cobertura", "resultado": "pass"…
- **Limites:** Implementação aceita e sete grupos locais passaram. Nenhum Android físico foi conectado ou verificado.; Chromium emulação móvel não é prova física; o check ADB vincula recibo externo, não executa instalação/teste.; Sem hardware físico, CI remoto, outros hosts ou cobertura global comprovada.
- **Recibos e documentação:** [`docs/evidence/BYOA-90-FRAMEWORK-TESTES.json`](../../docs/evidence/BYOA-90-FRAMEWORK-TESTES.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-53"></a>
## 53. Validação de gameplay

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Suíte declarativa combina gate estático de mundo e missão, invariantes de telemetria, progressão/referências e equivalência de checkpoint/ECS.
- **Código/funções:** [`tools/mossrail_gameplay_validation.py`](../../tools/mossrail_gameplay_validation.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`require`](../../tools/mossrail_gameplay_validation.py#L15), [`parsed`](../../tools/mossrail_gameplay_validation.py#L20), [`path`](../../tools/mossrail_gameplay_validation.py#L27), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Replays, invariantes e comparação do resultado com uma suíte.; Join declared gameplay invariants, native trace checks and static mission evidence.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_level_mission.py`](../../tests/test_mossrail_level_mission.py) · [`tests/test_mossrail_gameplay_lifecycle.py`](../../tests/test_mossrail_gameplay_lifecycle.py) · [`tests/test_mossrail_gameplay_spatial.py`](../../tests/test_mossrail_gameplay_spatial.py) · [`tests/test_mossrail_gameplay_contracts.py`](../../tests/test_mossrail_gameplay_contracts.py) · [`tests/test_mossrail_gameplay_save_gate.py`](../../tests/test_mossrail_gameplay_save_gate.py) · [`tests/test_mossrail_gameplay_validation_cli.py`](../../tests/test_mossrail_gameplay_validation_cli.py) · `make test-agent-gameplay-validation` → 0; `tests/test_mossrail_level_mission.py make test-agent-level-blockout` → 0; `./mossrail gameplay validate --suite suite.json --require-pass` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-41-GAMEPLAY-VALIDATION.json": {"requirements": [{"criterio": "Níveis impossíveis, objetivos, portas, estados sem saída, missões incompletáveis e softlocks", "resultado": "pass", "observacao": "A* real e exploração finita das declarações de missão; suite agrega sucesso, falha de mundo, impossibilidade e softlock sem confundir com prova universal."}, {"criterio": "NPCs presos, limites, quedas e colisões", "resultado": "pass", "observacao": "Checks de AABB e movimento no trace nativo, permanência e queda contínua parametrizadas, colisões e testemunha com primeiro quadro; Ronda real e negações controladas."}, {"criterio": "Referências narrativas, itens inacessíveis, loops, …
- **Limites:** Native telemetry assertions depend on authored scenario, input, and evidence.; Static top-down mission search is bounded and does not disprove failures in undeclared runtime dynamics.; No general guarantee over all checkpoints, items, or game state histories.
- **Recibos e documentação:** [`docs/evidence/BYOA-41-GAMEPLAY-VALIDATION.json`](../../docs/evidence/BYOA-41-GAMEPLAY-VALIDATION.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-54"></a>
## 54. Qualidade visual

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparação PNG de referência, contratos de cenas e pixels de visibilidade, pré-voo de shaders, inspeção do editor real em três perfis e paridade de RGBA Linux/Chromium/WASM, todos em gate local integrado.
- **Código/funções:** [`tools/mossrail_art_check.py`](../../tools/mossrail_art_check.py) · [`tools/mossrail_visual_diff.py`](../../tools/mossrail_visual_diff.py) · [`ArtError`](../../tools/mossrail_art_check.py#L26), [`require`](../../tools/mossrail_art_check.py#L30), [`plain_json`](../../tools/mossrail_art_check.py#L35), [`integers`](../../tools/mossrail_visual_diff.py#L18), [`decode`](../../tools/mossrail_visual_diff.py#L23), [`metrics`](../../tools/mossrail_visual_diff.py#L49)
- **Algoritmos/mecanismos:** Diff de RGBA e validação de limites visuais.; Offline art policy gate for existing PNG files and Mossrail scene sprites.; Compare two project-local PNG snapshots without resampling or writing assets.
- **Testes:** [`tests/test_visual_quality_workflow.py`](../../tests/test_visual_quality_workflow.py) · `make test-visual-quality PORTABLE_BUILD=RondaNeonWeb` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-14-VISUAL-QUALITY.json": {"clauses": ["Renders de referência são comparados pixel a pixel, com tolerância configurável, resolução e caixa das diferenças.", "O gate de cenas detecta texturas ausentes, materiais inválidos e shaders não suportados. O pré-voo EGL/GLES detecta erros GLSL reais de compilação e link.", "A inspeção mede invisibilidade inesperada, clipping e sobreposição na cobertura real do rasterizador.", "A interface de cena e prévia é verificada em Chromium para fontes e texto, overflow, proporção, resolução, áreas seguras e alvos.", "O raster nativo e do canvas Web coincide byte a byte em quadros de referência, em desktop, retrato e paisagem."], "observed":…
- **Limites:** Physical mobile devices; GPU shader rendering inside Mossrail; New art or editor redesign; Gates reproduzíveis de qualidade visual dos formatos e saídas suportados; não é avaliação estética nem implementação de backend GPU.
- **Recibos e documentação:** [`docs/evidence/BYOA-14-VISUAL-QUALITY.json`](../../docs/evidence/BYOA-14-VISUAL-QUALITY.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-55"></a>
## 55. Profiler

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Profiler local nativo opt-in de fases, CPU/RSS/threads, raster/áudio, timer OpenGL software, timeline/flame folded e gates comparáveis.
- **Código/funções:** [`tools/mossrail_profiler.py`](../../tools/mossrail_profiler.py) · [`tools/mossrail_profiler_gpu.py`](../../tools/mossrail_profiler_gpu.py) · [`core/profile.hpp`](../../core/profile.hpp) · [`need`](../../tools/mossrail_profiler.py#L20), [`positive`](../../tools/mossrail_profiler.py#L24), [`software_timer`](../../tools/mossrail_profiler.py#L27), [`need`](../../tools/mossrail_profiler_gpu.py#L15), [`measure`](../../tools/mossrail_profiler_gpu.py#L19), [`pixel`](../../core/profile.hpp#L14), [`Capture`](../../core/profile.hpp#L19), [`Capture`](../../core/profile.hpp#L20)
- **Algoritmos/mecanismos:** Amostragem de frame time e recursos, separada por backend.; Profile a sealed native workload in an isolated staging directory.; Real desktop GL timers on software Mesa, not hardware GPU telemetry.
- **Testes:** [`tests/legacy.py`](../../tests/legacy.py) · [`tests/test_mossrail_profiler.py`](../../tests/test_mossrail_profiler.py) · [`tests/perf_budget.py`](../../tests/perf_budget.py) · `make test-runtime-profiler` → 0; `python3 tests/legacy.py build/engine` → 0; `./mossrail profiler capture --project ronda --input ronda/input.json --frames 200 --gpu` → 0; `./mossrail profiler capture --project ronda --input ronda/input.json --frames 24 --mode offscreen --gpu` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-69-PROFILER.json": {"requirements": [{"criterio": "CPU, memória, frame timing, FPS interno, pacing e tempos de subsistemas", "resultado": "pass", "observacao": "Captura opt-in mede fases nativas reais com relógio monotônico, relatórios de frame e pacing, CPU de processo via wait4, pico de RSS e amostras de RSS/threads via /proc. Informa sem confundir throughput com FPS de tela."}, {"criterio": "Render, áudio, física/input, carregamento, scripts e trabalho fora do tick", "resultado": "pass", "observacao": "Headless e offscreen confirmam presença/ausência efetiva dos spans. Render software traz sobreposição por pares de sprites observada. Os contadores de hardware ou jobs…
- **Limites:** Local instrumented 2D runtime plus a separate software OpenGL probe. No hardware GPU, VRAM, triangle or full-frame overdraw claim.; Native process main-thread spans and sampled process thread count; no sampled stack/GC/alloc or display/network/input device latency.
- **Recibos e documentação:** [`docs/evidence/BYOA-69-PROFILER.json`](../../docs/evidence/BYOA-69-PROFILER.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-56"></a>
## 56. Otimização

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparações headless de pool, culling, batching GLES, HLOD, compressão, prefetch/cache, qualidade adaptativa, sleep, redes virtuais e pruning de pacote.
- **Código/funções:** [`tools/mossrail_optimize.py`](../../tools/mossrail_optimize.py) · [`tools/mossrail_optimize_geometry.py`](../../tools/mossrail_optimize_geometry.py) · [`need`](../../tools/mossrail_optimize.py#L9), [`run`](../../tools/mossrail_optimize.py#L12), [`recommend`](../../tools/mossrail_optimize.py#L32), [`need`](../../tools/mossrail_optimize_geometry.py#L24), [`whole`](../../tools/mossrail_optimize_geometry.py#L29), [`numeric`](../../tools/mossrail_optimize_geometry.py#L33)
- **Algoritmos/mecanismos:** Transformações orientadas a orçamento e comparação após otimização.; Run explicit before/after experiments without mutating source projects.; Exact fixed-grid and IEEE delta coding for authored mesh and animation data.
- **Testes:** [`tests/test_mossrail_optimization.py`](../../tests/test_mossrail_optimization.py) · `python3 tests/test_mossrail_optimization.py` → 0; `python3 -m unittest discover -s tests -p test_optimize_*.py` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-82-OTIMIZACAO-LOCAL.json": {"requirements": [{"criterio": "Pooling, batching, instancing, culling, LOD e HLOD", "resultado": "pass", "observacao": "Pool 40 vagas para 4.320 registros baseline; 138 sprites visíveis em quatro draws Mesa; culling de clusters e HLOD 2D de 90→37 comandos com pixels idênticos."}, {"criterio": "Compressão de texturas, áudio, malha e animação", "resultado": "pass", "observacao": "Round-trip exato de RGBA, PCM16 e dados numéricos; binário e overhead do envelope relatados separadamente."}, {"criterio": "Streaming, leitura preguiçosa/assíncrona, cache e precompilação", "resultado": "pass", "observacao": "Mesma entrega SHA a SHA, 9→4 requisições de…
- **Limites:** Comparações locais em cargas declaradas, sem FPS, GPU física, Android ou modificação automática do projeto.; HLOD cobre proxy de sprites estáticos; redes são filas virtuais. Navegação/multidões e sleep são laboratório pequeno, não o solver inteiro.; Prune remove apenas membros fora do fechamento declarado do arquivo candidato, não símbolos ELF. Algumas amostras comprimidas em envelope JSON ficam maiores.
- **Recibos e documentação:** [`docs/evidence/BYOA-82-OTIMIZACAO-LOCAL.json`](../../docs/evidence/BYOA-82-OTIMIZACAO-LOCAL.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-57"></a>
## 57. Replay e bugs

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Replay nativo e portátil, inspeção offline, cursor em checkpoints, divergência, exportação mínima e registro de falhas de processo validados.
- **Código/funções:** [`tools/replay-web-runtime.mjs`](../../tools/replay-web-runtime.mjs) · [`core/checkpoint.cpp`](../../core/checkpoint.cpp) · [`tools/build_portable_runtime.py`](../../tools/build_portable_runtime.py) · [`tools/replay-inspector.html`](../../tools/replay-inspector.html) · [`verifyRoundReplay`](../../tools/replay-web-runtime.mjs#L2), [`pixel`](../../core/checkpoint.cpp#L16), [`std`](../../core/checkpoint.cpp#L19), [`fault`](../../core/checkpoint.cpp#L23), [`execute`](../../tools/build_portable_runtime.py#L26), [`objects`](../../tools/build_portable_runtime.py#L29), [`main`](../../tools/build_portable_runtime.py#L38), [`replay-inspector.js`](../../tools/replay-inspector.html#L3)
- **Algoritmos/mecanismos:** Reprodução de entrada, comparação de estado e snapshots.; Compile a validated Oficina project to a native replay and standalone WebAssembly page.
- **Testes:** [`tests/replay_capsule.py`](../../tests/replay_capsule.py) · [`tests/replay_compare.py`](../../tests/replay_compare.py) · [`tests/test_mossrail_replay_workflow.py`](../../tests/test_mossrail_replay_workflow.py) · [`tests/test_mossrail_replay_time_travel.py`](../../tests/test_mossrail_replay_time_travel.py) · [`tests/test_mossrail_replay_share.py`](../../tests/test_mossrail_replay_share.py) · [`tests/replay_crash.py`](../../tests/replay_crash.py) · [`tests/native_checkpoints.py`](../../tests/native_checkpoints.py) · [`tests/test_replay_live_recording.cjs`](../../tests/test_replay_live_recording.cjs) · [`tests/replay_inspector.cjs`](../../tests/replay_inspector.cjs) · `python3 tests/replay_capsule.py build/engine` → 0; `python3 tests/replay_compare.py build/engine` → 0; `python3 tests/test_mossrail_replay_workflow.py build/engine` → 0; `python3 tests/test_mossrail_replay_time_travel.py build/engine` → 0; `python3 tests/test_mossrail_replay_share.py build/engine` → 0; `python3 tests/replay_crash.py build/engine` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-18-REPLAY-BUGS.json": {"clauses": ["Grava controles e eventos reais, seed, estado e hashes por tick e permite reproduzir a captura.", "Inspeção de snapshots ECS e checkpoint real para andar para trás, para frente e por quadro em replay determinístico.", "Inspector offline navega, busca quadro e roda a 0,25–4×, com estado e entrada consultáveis.", "Comparação nativa e no inspector informa divergências e primeiro quadro; regressão real provocada no tick 120.", "Exportação mínima verificável recria replay com kit e binário confiáveis, sem telemetria bruta, binário nem caminhos locais.", "Captura Linux headless de exit/sinal/timeout, últimos quadros disponíveis e recibos co…
- **Limites:** Linux headless e Chromium offline; Android físico e outros sistemas não testados.; Captura falhas de processo, não extrai stack/core dump, não faz upload.; Time travel é reproduzir segmentos com checkpoints reais, não debugger de instruções C++.; O inspector lê estados e hashes. Imagem e áudio são verificados ao reexecutar o jogo, não armazenados no arquivo.
- **Recibos e documentação:** [`docs/evidence/BYOA-18-REPLAY-BUGS.json`](../../docs/evidence/BYOA-18-REPLAY-BUGS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-58"></a>
## 58. Build System

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Build nativo e cross de prova, seis perfis, cache verificável, reproducibilidade por conteúdo, pacote Ed25519 e inspeção ELF/WASM com símbolos separados.
- **Código/funções:** [`tools/mossrail_build_system.py`](../../tools/mossrail_build_system.py) · [`tools/mossrail_build_identity.py`](../../tools/mossrail_build_identity.py) · [`need`](../../tools/mossrail_build_system.py#L9), [`run`](../../tools/mossrail_build_system.py#L12), [`need`](../../tools/mossrail_build_identity.py#L15), [`encode`](../../tools/mossrail_build_identity.py#L18), [`identified`](../../tools/mossrail_build_identity.py#L21)
- **Algoritmos/mecanismos:** Perfis de build, identidade do artefato e compilação reprodutível.; Dispatch host-controlled builds, binary receipts and signed source packages.; Reproducible content IDs for explicit Mossrail build inputs and outputs.
- **Testes:** [`tests/test_mossrail_build_identity.py`](../../tests/test_mossrail_build_identity.py) · [`tests/runtime_stack.py`](../../tests/runtime_stack.py) · [`tests/test_mossrail_asset_build.py`](../../tests/test_mossrail_asset_build.py) · [`tests/test_mossrail_build_artifacts.py`](../../tests/test_mossrail_build_artifacts.py) · [`tests/test_mossrail_build_system.py`](../../tests/test_mossrail_build_system.py) · `make test-build-system` → 0; `python3 tests/test_mossrail_build_identity.py` → 0; `./mossrail build-system run --profile debug --target engine --mode full --jobs 4` → 0; `./mossrail build-system run --profile debug --target engine --mode incremental --jobs 4` → 0; `python3 tests/runtime_stack.py &lt;fresh-build&gt;` → 0; `./mossrail build-system run --profile &lt;each-of-six&gt; --target probe --mode full` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-78-SISTEMA-BUILD.json": {"requirements": [{"criterio": "Perfis, paralelismo, compilação total e incremental", "resultado": "pass", "observacao": "Seis perfis geraram e executaram um probe real. Binário de depuração completo compilado do zero pelo CLI, replay de 9 frames e build seguinte com reuso sem alterações; build headless validado pela receita Make."}, {"criterio": "Configuração por arquitetura e toolchain", "resultado": "pass", "observacao": "ELF nativo da engine e GCC i686 freestanding gerando ELF32 ET_REL real. O alvo ARM requer toolchain local; não houve execução de hardware alternativo."}, {"criterio": "Cache, identidade e reprodutibilidade", "resultado": "pas…
- **Limites:** Linux/GCC/Make/OpenSSL host. i686 validation compile-only; ARM64 compiler absent, no device or Windows/macOS claim.; Host-selected build checkout and bounded tool provenance; cache is trusted-local and keyed by input snapshot, not a hermetic or hosted distribution process.
- **Recibos e documentação:** [`docs/evidence/BYOA-78-SISTEMA-BUILD.json`](../../docs/evidence/BYOA-78-SISTEMA-BUILD.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-59"></a>
## 59. Plataformas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Matriz e rotas de entrega com ELF Linux, WASM/Canvas, WebGPU opcional, APK WebView, Vulkan CPU, handoff Apple, validação PE/ARM e OpenXR; não é certificação de portas.
- **Código/funções:** [`tools/build_portable_runtime.py`](../../tools/build_portable_runtime.py) · [`tools/build_android_test.py`](../../tools/build_android_test.py) · [`execute`](../../tools/build_portable_runtime.py#L26), [`objects`](../../tools/build_portable_runtime.py#L29), [`main`](../../tools/build_portable_runtime.py#L38), [`run`](../../tools/build_android_test.py#L24), [`unique_output`](../../tools/build_android_test.py#L32), [`build`](../../tools/build_android_test.py#L41)
- **Algoritmos/mecanismos:** Empacotamento de runtime portátil e lotes de verificação por plataforma.; Compile a validated Oficina project to a native replay and standalone WebAssembly page.; Build and verify an offline Oficina test APK using SDK Build Tools, no Gradle.
- **Testes:** [`tests/acceptance_platforms.py`](../../tests/acceptance_platforms.py) · `python3 tests/acceptance_platforms.py` Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-91-PLATAFORMAS.json": {"requirements": [{"criterio": "Linux/Windows e servidor: rotas de build, formato e pacote", "resultado": "pass", "observacao": "ELF headless x86-64 executado/empacotado; planos e checagens de formato ARM64/Windows PE, com rota Web offline no Windows. Sem jogo nativo Windows/ARM64 certificado."}, {"criterio": "Render paths Vulkan, WebGPU e fallback", "resultado": "pass", "observacao": "Vulkan software realizou transferência de 64 bytes e o WASM mostrou pixels RGBA por Canvas2D. Ponte WebGPU implementada, sem teste de GPU física ou renderer Vulkan completo."}, {"criterio": "Apple Silicon, iOS/iPadOS e Android", "resultado": "pass", "observacao": "Pr…
- **Limites:** Contabilizada a entrega da matriz, rotas locais testáveis, validação de artefatos e handoffs.; Não equivale a port completo da engine, certificação nem paridade de backends.; Não foram verificados DirectX, Windows nativo, Metal render, Apple build, hardware móvel, Steam Deck físico, headset ou consoles.; Sem publicação ou instalação em aparelhos.
- **Recibos e documentação:** [`docs/evidence/BYOA-91-PLATAFORMAS.json`](../../docs/evidence/BYOA-91-PLATAFORMAS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-60"></a>
## 60. Distribuição

- **Status:** pendente no ledger. Registro original: `pending`.
- **Escopo:** Ver especificação; sem recorte aceito registrado.
- **Código/funções:** Não mapeado.
- **Algoritmos/mecanismos:** Sem cobertura integral de distribuição em lojas, patching e integração com consentimento.
- **Testes:** Não mapeado. Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** Nenhum resultado comprobatório registrado para este tópico.
- **Limites:** Integrações de lojas, patching, consentimento, distribuição quando autorizada.
- **Recibos e documentação:** Não mapeado. · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-61"></a>
## 61. CI/CD

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Workflows GitHub sem deploy, build local isolado, validação PR e cache exato, inventário de dependências/licenças, benchmark e candidatos SemVer verificáveis.
- **Código/funções:** [`tools/mossrail_ci_inventory.py`](../../tools/mossrail_ci_inventory.py) · [`need`](../../tools/mossrail_ci_inventory.py#L28), [`read`](../../tools/mossrail_ci_inventory.py#L33), [`source_version`](../../tools/mossrail_ci_inventory.py#L74)
- **Algoritmos/mecanismos:** Checagem de inventário e execução de fluxos CI com limites de acesso.; Offline declared build inventory, scoped export policy and SBOM receipt.
- **Testes:** [`tests/acceptance_ci.py`](../../tests/acceptance_ci.py) · `python3 tests/acceptance_ci.py` Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-88-CI-CD.json": {"requirements": [{"criterio": "GitHub Actions, validação de PR, matriz e pipelines automáticos", "resultado": "pass", "observacao": "Dois workflows versionados: matriz GCC 13/14, validação PR/push com token limitado e package após os jobs em tag autorizada; política estática verificada localmente, sem execução hospedada."}, {"criterio": "Build, testes, análise estática, formatação e regressão", "resultado": "pass", "observacao": "O perfil de produção de candidato compilou a fonte em um estágio limpo, verificou sintaxe/formatação das rotas CI e confirmou três regressões nativas, incluindo Ronda Neon."}, {"criterio": "Inventário de dependências/licenças e…
- **Limites:** GitHub Actions foi preparado e validado estaticamente. A execução real foi local com GCC 14; não houve workflow hospedado, deploy ou publicação.; A revisão de licenças/SBOM ainda pode bloquear promoção. Candidato local não é release público.; Cache local administrado pela mesma pessoa/runner. Não há confiança sob atacante com mesmo UID nem cache de PR para publicações.
- **Recibos e documentação:** [`docs/evidence/BYOA-88-CI-CD.json`](../../docs/evidence/BYOA-88-CI-CD.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-62"></a>
## 62. Game Design

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Contrato de game design com análise determinística, distribuições, curvas, restrições e rastreabilidade vinculada ao CLI e a provas nativas.
- **Código/funções:** [`tools/mossrail_game_design.py`](../../tools/mossrail_game_design.py) · [`tools/mossrail_design_rules.py`](../../tools/mossrail_design_rules.py) · [`tools/mossrail_design_combat.py`](../../tools/mossrail_design_combat.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`require`](../../tools/mossrail_game_design.py#L21), [`read_plan`](../../tools/mossrail_game_design.py#L26), [`stream`](../../tools/mossrail_game_design.py#L42), [`require`](../../tools/mossrail_design_rules.py#L26), [`is_id`](../../tools/mossrail_design_rules.py#L31), [`is_summary`](../../tools/mossrail_design_rules.py#L35), [`validate`](../../tools/mossrail_design_combat.py#L17), [`sample`](../../tools/mossrail_design_combat.py#L29), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28)
- **Algoritmos/mecanismos:** Simulação semeada de design, traço de regras e checagem de restrições.; Read and simulate a versioned game design specification without writing or executing linked files.; Closed, bounded game-design rules and checks against observed metrics.; Small deterministic-by-stream turn-based combat model for design metrics.
- **Testes:** [`tests/test_mossrail_design_rules.py`](../../tests/test_mossrail_design_rules.py) · [`tests/test_mossrail_design_combat.py`](../../tests/test_mossrail_design_combat.py) · [`tests/test_mossrail_design_economy.py`](../../tests/test_mossrail_design_economy.py) · [`tests/test_mossrail_design_trace.py`](../../tests/test_mossrail_design_trace.py) · [`tests/test_mossrail_design_cli.py`](../../tests/test_mossrail_design_cli.py) · [`tests/test_mossrail_design_demo.py`](../../tests/test_mossrail_design_demo.py) · [`tests/test_mossrail_metrics_usage.py`](../../tests/test_mossrail_metrics_usage.py) · [`tests/test_mossrail_metrics_times.py`](../../tests/test_mossrail_metrics_times.py) · [`tests/test_mossrail_metrics_quality.py`](../../tests/test_mossrail_metrics_quality.py) · [`tests/test_mossrail_metrics_cli.py`](../../tests/test_mossrail_metrics_cli.py) · [`tests/test_mossrail_metrics_capture.py`](../../tests/test_mossrail_metrics_capture.py) · `make test-agent-design` → 0; `./mossrail --workspace . design analyze --spec demos/portable/ronda-neon/game-design.json --seed 100 --trials 256 --require-pass` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0; `make test-agent-metrics` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-38-GAME-DESIGN.json": {"requirements": [{"criterio": "Documentos, mecânicas, regras e objetivos", "resultado": "pass", "observacao": "JSON v1 validado e legível, integrado ao CLI, com IDs e referências verificadas."}, {"criterio": "Progressão, dificuldade, tabelas e curvas", "resultado": "pass", "observacao": "Degraus XP/rank e observações por dificuldade; distribuições de frequência e percentis reproduzíveis."}, {"criterio": "Simulação de economia, combate e recompensas", "resultado": "pass", "observacao": "Modelo executável de turnos, probabilidade de acerto, recompensas ponderadas, saldo/compra, cenários com vitória e derrota medidos em ensaios."}, {"criterio": "Prob…
- **Limites:** Simulation measures declared design model, not installed balance or predictive player behavior.; Native Ronda Neon reference fixture is an independent 200-frame replay of traced navigation, dialogue and goal.
- **Recibos e documentação:** [`docs/evidence/BYOA-38-GAME-DESIGN.json`](../../docs/evidence/BYOA-38-GAME-DESIGN.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-63"></a>
## 63. Direção artística

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Perfis de direção geram render nativo 2D com presets aplicados, auditoria de arte PNG, instâncias/animadas e comparação fixada por hash.
- **Código/funções:** [`tools/mossrail_art_direction.py`](../../tools/mossrail_art_direction.py) · [`tools/mossrail_art_direction_compare.py`](../../tools/mossrail_art_direction_compare.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`require`](../../tools/mossrail_art_direction.py#L28), [`digest`](../../tools/mossrail_art_direction.py#L33), [`bounded_text`](../../tools/mossrail_art_direction.py#L37), [`compare`](../../tools/mossrail_art_direction_compare.py#L39), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Comparação de perfis artísticos em cenas fixadas.; Render a declared art-direction preset and review it at native resolution.; Compare a pinned PNG reference and a rendered PNG in exact native RGBA.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_art_check.py`](../../tests/test_mossrail_art_check.py) · [`tests/test_mossrail_visual_diff.py`](../../tests/test_mossrail_visual_diff.py) · [`tests/test_mossrail_art_direction_compare.py`](../../tests/test_mossrail_art_direction_compare.py) · [`tests/test_mossrail_art_direction_grade.py`](../../tests/test_mossrail_art_direction_grade.py) · [`tests/test_mossrail_art_direction_materials.py`](../../tests/test_mossrail_art_direction_materials.py) · [`tests/test_mossrail_art_direction_motion.py`](../../tests/test_mossrail_art_direction_motion.py) · [`tests/test_mossrail_art_direction_cli.py`](../../tests/test_mossrail_art_direction_cli.py) · `make test-agent-art-direction` → 0; `tests/test_mossrail_art_check.py tests/test_mossrail_visual_diff.py` → 0; `./mossrail art-direction render --profile fixtures/art-direction/clareira.json` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-39-ART-DIRECTION.json": {"requirements": [{"criterio": "Paletas, materiais, estilos e referências", "resultado": "pass", "observacao": "Estilo registrado, RGB por função aplicado à cópia antes da renderização, correspondências medidas; referência PNG autenticada apenas por comparação de bytes com pin local."}, {"criterio": "Proporções, composição, câmera, presets, iluminação e pós-processamento", "resultado": "pass", "observacao": "Câmera e escalas mudam o render nativo; gradação RGB, contraste e saturação aplicados sem redimensionamento, com métricas de pixels e hashes."}, {"criterio": "Partículas e animação", "resultado": "pass", "observacao": "Três instâncias 2D dete…
- **Limites:** 2D native-resolution CPU review of existing PNG assets, not 3D renderer or runtime VFX integration.; Aesthetic quality and asset ownership are not certified by hashes or pixel counts.; No new art or source-media modification; different preset is an authored diagnostic, not an automatic improvement.
- **Recibos e documentação:** [`docs/evidence/BYOA-39-ART-DIRECTION.json`](../../docs/evidence/BYOA-39-ART-DIRECTION.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-64"></a>
## 64. Level Design

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Blockout modular 2D para cena técnica nativa, rotas por pegada, visibilidade/heatmap, volumes, portais e simulação explícita de progresso.
- **Código/funções:** [`tools/mossrail_level_blockout.py`](../../tools/mossrail_level_blockout.py) · [`tools/mossrail_level_blockout_sim.py`](../../tools/mossrail_level_blockout_sim.py) · [`tools/mossrail_level_mission.py`](../../tools/mossrail_level_mission.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`need`](../../tools/mossrail_level_blockout.py#L22), [`visible_pairs`](../../tools/mossrail_level_blockout.py#L27), [`density`](../../tools/mossrail_level_blockout.py#L48), [`simulate`](../../tools/mossrail_level_blockout_sim.py#L25), [`compile_model`](../../tools/mossrail_level_mission.py#L11), [`explore`](../../tools/mossrail_level_mission.py#L57), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Validação de rotas, bloqueios, checkpoints e alcançabilidade.; Build a typed 2D greybox, measure it and replay explicit authored actions.; Deterministic execution of a technical grid-level playtest.; Bounded tile/fact state-space model for the level QA gate.
- **Testes:** [`tests/test_mossrail_level_check.py`](../../tests/test_mossrail_level_check.py) · [`tests/test_mossrail_level_mission.py`](../../tests/test_mossrail_level_mission.py) · [`tests/native_checkpoints.py`](../../tests/native_checkpoints.py) · [`tests/test_mossrail_level_blockout_grid.py`](../../tests/test_mossrail_level_blockout_grid.py) · [`tests/test_mossrail_level_blockout_features.py`](../../tests/test_mossrail_level_blockout_features.py) · [`tests/test_mossrail_level_blockout_routes.py`](../../tests/test_mossrail_level_blockout_routes.py) · [`tests/test_mossrail_level_blockout_sim.py`](../../tests/test_mossrail_level_blockout_sim.py) · [`tests/test_mossrail_level_blockout_cli.py`](../../tests/test_mossrail_level_blockout_cli.py) · `make test-agent-level-blockout` → 0; `tests/test_mossrail_level_check.py tests/test_mossrail_level_mission.py tests/native_checkpoints.py` → 0; `./mossrail level blockout --spec fixtures/level-blockout/courtyard.json --require-pass` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-40-LEVEL-BLOCKOUT.json": {"requirements": [{"criterio": "Blockout, greyboxing, módulos, grids, prefabs e templates", "resultado": "pass", "observacao": "Template versionado de composição, módulos reutilizáveis instanciados por grade; cena técnica v1 renderizada no engine nativo 272×144."}, {"criterio": "Volumes, triggers, spawn, encontros, áreas seguras, checkpoints, segredos, portais e objetivos", "resultado": "pass", "observacao": "Geometria, transições explícitas e replay abstrato verificaram entrada de volumes, retorno ao checkpoint, portal e objetivo; volumes não instalam mecânicas no projeto."}, {"criterio": "Navegação, medidas, alcançabilidade e rotas", "resultad…
- **Limites:** 2D square-cell footprint and directed graph: no continuous 3D navmesh or runtime NPC behavior.; Greybox scene only shows geometry and markers; replay is design-level and does not install gameplay triggers, saves or combat.
- **Recibos e documentação:** [`docs/evidence/BYOA-40-LEVEL-BLOCKOUT.json`](../../docs/evidence/BYOA-40-LEVEL-BLOCKOUT.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-65"></a>
## 65. Balanceamento

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Laboratório de balanceamento A/B com tabelas, curvas, Monte Carlo, combate, progressão, loot, economia, crafting, dominância por métricas, CSV e gates.
- **Código/funções:** [`tools/mossrail_balance_battle.py`](../../tools/mossrail_balance_battle.py) · [`need`](../../tools/mossrail_balance_battle.py#L10), [`integer`](../../tools/mossrail_balance_battle.py#L14), [`exact`](../../tools/mossrail_balance_battle.py#L17)
- **Algoritmos/mecanismos:** Amostragem semeada e comparação de distribuições.; Finite rank-scaled alternating fights for offline balancing.
- **Testes:** [`tests/test_mossrail_balance_lab.py`](../../tests/test_mossrail_balance_lab.py) · [`tests/test_mossrail_balance_progress_loot.py`](../../tests/test_mossrail_balance_progress_loot.py) · [`tests/test_mossrail_balance_market.py`](../../tests/test_mossrail_balance_market.py) · [`tests/test_mossrail_balance_battle.py`](../../tests/test_mossrail_balance_battle.py) · [`tests/loot_balance.py`](../../tests/loot_balance.py) · `make test-balance-lab` → 0; `python3 tests/test_mossrail_balance_lab.py` → 0; `./mossrail balance run --spec fixtures/balance-lab/baseline.json --candidate fixtures/balance-lab/candidate.json --seed 73 --trials 512 --require-pass` → 0; `./mossrail balance run --spec fixtures/balance-lab/baseline.json --candidate fixtures/balance-lab/candidate.json --seed 73 --trials 512 --format csv` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-64-BALANCE-LAB.json": {"requirements": [{"criterio": "Tabelas de dados, curvas, fórmulas, limites e validação", "resultado": "pass", "observacao": "Tabelas reais de experimento e candidato com fórmulas inteiras, interpolação por rank e limite central de dois milhões de turnos; negativos verificam orçamento, referências, ciclos e tipos."}, {"criterio": "Monte Carlo, batalhas, vitórias, tempos, progressão e loot", "resultado": "pass", "observacao": "Batalhas por turno com oráculo analítico de 50%, streams independentes, taxas, percentis e contagem explícita de censura. Odds exatas, histograma e regressão do loot nativo com 200000 sorteios e pickup do template real."}, {"c…
- **Limites:** Combat, XP and economy are offline model estimates, not native runtime timing. Only the separate loot test compares native game draws.; Pareto is based on declared outcomes, not universal dominance. Observed samples and exact theoretical item probabilities are distinguished.
- **Recibos e documentação:** [`docs/evidence/BYOA-64-BALANCE-LAB.json`](../../docs/evidence/BYOA-64-BALANCE-LAB.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-66"></a>
## 66. Produção

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Plano de produção v1 com roadmap, marcos, tarefas, dependências, decisões, problemas, riscos e qualidade. Progresso por CLI, rastreabilidade por requisito, arquivo, prova e commit Git local. Troca externa por JSON/CSV em prévia revisável.
- **Código/funções:** [`tools/mossrail_production.py`](../../tools/mossrail_production.py) · [`tools/mossrail_production_model.py`](../../tools/mossrail_production_model.py) · [`tools/mossrail_production_trace.py`](../../tools/mossrail_production_trace.py) · [`PlanError`](../../tools/mossrail_production.py#L23), [`require`](../../tools/mossrail_production.py#L29), [`read`](../../tools/mossrail_production.py#L34), [`ProductionError`](../../tools/mossrail_production_model.py#L40), [`require`](../../tools/mossrail_production_model.py#L46), [`fail_field`](../../tools/mossrail_production_model.py#L51), [`TraceError`](../../tools/mossrail_production_trace.py#L34), [`need`](../../tools/mossrail_production_trace.py#L40), [`conforms`](../../tools/mossrail_production_trace.py#L45)
- **Algoritmos/mecanismos:** Grafo de dependências de produção, estados e vínculos de rastreabilidade.; Local production roadmap, traceability, exchange and revision-checked task transitions.; Validate Mossrail production plans as bounded, non-executable data.; Read-only integrity and impact report for a Mossrail production plan.
- **Testes:** [`tests/test_mossrail_production_model.py`](../../tests/test_mossrail_production_model.py) · [`tests/test_mossrail_production_trace.py`](../../tests/test_mossrail_production_trace.py) · [`tests/test_mossrail_production_exchange.py`](../../tests/test_mossrail_production_exchange.py) · [`tests/test_mossrail_production.py`](../../tests/test_mossrail_production.py) · `python3 tests/test_mossrail_production_model.py` → 0; `python3 tests/test_mossrail_production_trace.py` → 0; `python3 tests/test_mossrail_production_exchange.py` → 0; `python3 tests/test_mossrail_production.py` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-13-PRODUCTION.json": {"clauses": ["Planos versionados descrevem roadmap, marcos e tarefas com dependências, progresso verificável e atualização com revisão.", "Decisões, problemas, riscos, qualidade e regressões são registrados e reportados; uma regressão aberta ou prova alterada impede conclusão indevida.", "Tarefas ligam requisitos oficiais, arquivos, commits Git locais, testes, assets e cenas; inconsistências retornam diagnóstico e impacto em dependentes.", "Troca externa local em JSON e CSV é determinística; propostas são verificadas e comparadas sem autoaplicar dados de fora."], "observed": {"roadmaps": 1, "milestones": 2, "tasks": 5, "records": ["decision", "issue…
- **Limites:** Hosted collaboration; Network API connectors; Execution or authenticity of arbitrary proof data; Planejamento, status, qualidade e rastreabilidade de produção local, não hospedagem ou publicação.
- **Recibos e documentação:** [`docs/evidence/BYOA-13-PRODUCTION.json`](../../docs/evidence/BYOA-13-PRODUCTION.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-67"></a>
## 67. Analytics e playtesting

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Playtest local opcional e consentido, captura de eventos/células, avaliação e comparação agregada A/B com supressão de baixa cobertura, exportação JSON e CSV.
- **Código/funções:** [`tools/mossrail_playtest_cohorts.py`](../../tools/mossrail_playtest_cohorts.py) · [`tools/portable_runtime/playtest-session.js`](../../tools/portable_runtime/playtest-session.js) · [`tools/portable_runtime/package_playtest.py`](../../tools/portable_runtime/package_playtest.py) · [`need`](../../tools/mossrail_playtest_cohorts.py#L37), [`integer`](../../tools/mossrail_playtest_cohorts.py#L42), [`point`](../../tools/mossrail_playtest_cohorts.py#L46), [`cell`](../../tools/portable_runtime/playtest-session.js#L21), [`adjacent`](../../tools/portable_runtime/playtest-session.js#L28), [`create`](../../tools/portable_runtime/playtest-session.js#L32), [`package`](../../tools/portable_runtime/package_playtest.py#L21), [`main`](../../tools/portable_runtime/package_playtest.py#L44)
- **Algoritmos/mecanismos:** Agregação por coorte consentida, replays e comparação entre grupos.; Offline, consent-acknowledged aggregation of bounded portable playtest reports.; Rebuild a pinned portable WASM game with the installed local playtest UI.
- **Testes:** [`tests/test_mossrail_package_playtest.py`](../../tests/test_mossrail_package_playtest.py) · [`tests/test_mossrail_playtest_native.py`](../../tests/test_mossrail_playtest_native.py) · [`tests/test_mossrail_playtest_cohorts.py`](../../tests/test_mossrail_playtest_cohorts.py) · [`tests/test_mossrail_playtest_session.cjs`](../../tests/test_mossrail_playtest_session.cjs) · [`tests/test_mossrail_playtest_panel.cjs`](../../tests/test_mossrail_playtest_panel.cjs) · [`tests/test_mossrail_playtest_player.cjs`](../../tests/test_mossrail_playtest_player.cjs) · `make test-portable-playtest PORTABLE_BUILD=../runtime06-web` → 0; `python3 tools/mossrail_playtest_cohorts.py --ack-consent --out &lt;json&gt; --csv &lt;csv&gt; &lt;six-native-sessions&gt;` → 0; `python3 tools/portable_runtime/package_playtest.py ../runtime06-web --out &lt;new-html&gt;` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-54-PLAYTEST-ANALYTICS.json": {"requirements": [{"criterio": "Sessões, tempo, conclusão, abandono e eventos por partida e nível", "resultado": "pass", "observacao": "Player portátil real: experiência A usa teclado e abandono explícito; experiência B chega ao objetivo nativo de Ronda Neon. Parar e abandonar têm resultados distintos."}, {"criterio": "Mortes, habilidades e itens", "resultado": "pass", "observacao": "Converte sinais reais do Gameplay Framework de derrota/respawn e habilidade usada/recusada; contadores de eventos como coleta usam categorias permitidas, sem payload."}, {"criterio": "Mapas de calor, caminhos, desempenho, estabilidade e feedback", "resultado": "…
- **Limites:** Offline; one local scene and player. No human data, attribution or causal conclusions.; A/B changes the advisory text, not the underlying simulation. Browser cadence is not hardware performance.; Explicit abandonment only; no request to submit private data, and k=3 is not an anonymity guarantee.
- **Recibos e documentação:** [`docs/evidence/BYOA-54-PLAYTEST-ANALYTICS.json`](../../docs/evidence/BYOA-54-PLAYTEST-ANALYTICS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-68"></a>
## 68. Templates por gênero

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Catálogo de 40 starters 2D/3D/estratégia/veículos/multiplayer, regras editáveis, replay Space3D e sessão local persistente.
- **Código/funções:** [`templates/platformer.cpp`](../../templates/platformer.cpp) · [`templates/topdown.cpp`](../../templates/topdown.cpp) · [`templates/roguelike.cpp`](../../templates/roguelike.cpp) · [`pixel`](../../templates/platformer.cpp#L4), [`skyline`](../../templates/platformer.cpp#L6), [`std`](../../templates/platformer.cpp#L8), [`pixel`](../../templates/topdown.cpp#L3), [`topdown`](../../templates/topdown.cpp#L4), [`std`](../../templates/topdown.cpp#L13), [`pixel`](../../templates/roguelike.cpp#L8), [`walk`](../../templates/roguelike.cpp#L10), [`offsets`](../../templates/roguelike.cpp#L11)
- **Algoritmos/mecanismos:** Geração de projetos iniciais por gênero com scaffold de runtime.
- **Testes:** [`tests/acceptance_genres.py`](../../tests/acceptance_genres.py) · `python3 tests/acceptance_genres.py` Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-89-TEMPLATES-GENEROS.json": {"requirements": [{"criterio": "Dez templates 2D incluindo plataformas, RPG, puzzle e narrativa", "resultado": "pass", "observacao": "Sete vitórias das novas regras 2D e três projetos nativos criados, validados e reproduzidos por 120 ticks."}, {"criterio": "Dez templates 3D, de ação até exploração e mundo aberto", "resultado": "pass", "observacao": "Dez demos venceram; cada sequência foi também reproduzida no Space3D nativo com frames e posição. Mundo aberto usa o terreno procedural Mossrail."}, {"criterio": "Oito templates de estratégia, economia e gestão", "resultado": "pass", "observacao": "Oito demonstrações com regras distintas de tempo,…
- **Limites:** Starters técnicos, não jogos comerciais. Não foram geradas novas artes.; A lógica dos dez starters 3D continua nos módulos de regras; a mesma sequência de comandos tem replay espacial nativo.; Dois peers locais via AF_UNIX, sem servidor público ou teste físico.
- **Recibos e documentação:** [`docs/evidence/BYOA-89-TEMPLATES-GENEROS.json`](../../docs/evidence/BYOA-89-TEMPLATES-GENEROS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-69"></a>
## 69. Componentes reutilizáveis

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** 28 componentes locais opcionais com transações, composição e extensão declarativas, checkpoint, integração de câmera e transporte local de quadros.
- **Código/funções:** [`core/ecs.cpp`](../../core/ecs.cpp) · [`core/runtime_ecs.hpp`](../../core/runtime_ecs.hpp) · [`pixel`](../../core/ecs.cpp#L12), [`std`](../../core/ecs.cpp#L15), [`std`](../../core/ecs.cpp#L16), [`pixel`](../../core/runtime_ecs.hpp#L12), [`std`](../../core/runtime_ecs.hpp#L16), [`Slot`](../../core/runtime_ecs.hpp#L17)
- **Algoritmos/mecanismos:** Instanciação por composição e catálogo de componentes.
- **Testes:** [`tests/test_mossrail_components.py`](../../tests/test_mossrail_components.py) · [`tests/test_mossrail_component_compositions.py`](../../tests/test_mossrail_component_compositions.py) · `python3 tests/test_mossrail_components.py &lt;native-engine&gt;` → 0; `python3 tests/test_mossrail_component_compositions.py` → 0; `./mossrail components catalog` → 0; `./mossrail components run --plan fixtures/reusable-components/beacon.json --local-transport` → 0; `./mossrail components run --plan fixtures/reusable-components/courier.json` → 0; `./mossrail components run --plan fixtures/reusable-components/native.json --native-check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-79-COMPONENTES.json": {"requirements": [{"criterio": "Atores, veículos, câmeras, combate fictício, habilidades, equipamento e interação", "resultado": "pass", "observacao": "Ações reais nos 28 tipos, estado isolado, veículo move e câmera acompanha; nove amostras reais da engine atualizam personagem/câmera; treino consome carga e não altera alvo."}, {"criterio": "Inventário, crafting, construção, economia, coleta, agricultura e sobrevivência", "resultado": "pass", "observacao": "Receita consome estoque, sítio de construção é ocupado, clima e recursos avançam; depósito/colheita geram recibos, inventário rejeita reaproveitamento; mercado/sobrevivência atualizam valores."},…
- **Limites:** Headless component layer, not ECS replacement. Native bridge is the pinned runtime-check workflow, not a generic editor node binding.; Stealth, spawn and climate are logical components, not rendered/VFX subsystems. Local socket transport is not remote multiplayer service or authentication.; No new art, external network or publication.
- **Recibos e documentação:** [`docs/evidence/BYOA-79-COMPONENTES.json`](../../docs/evidence/BYOA-79-COMPONENTES.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-70"></a>
## 70. Estrutura da engine

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Sete documentos e 20 namespaces canônicos do repositório, com fontes e limites descobríveis e compatibilidade dos caminhos antigos. Pacote extraído verificado, com fontes nativas e build equivalentes e execução validada.
- **Código/funções:** [`tools/mossrail_architecture_build.py`](../../tools/mossrail_architecture_build.py) · [`engine.layout.json`](../../engine.layout.json) · [`run`](../../tools/mossrail_architecture_build.py#L34)
- **Algoritmos/mecanismos:** Mapeamento de módulos canônicos e checagem estrutural.; Inspect a local Mossrail portable/editor distribution, without executing it.
- **Testes:** [`tests/test_engine_layout.py`](../../tests/test_engine_layout.py) · [`tests/test_engine_layout_cli.py`](../../tests/test_engine_layout_cli.py) · [`tests/test_engine_layout_bootstrap.py`](../../tests/test_engine_layout_bootstrap.py) · `python3 tests/test_engine_layout.py --source-release` → 0; `python3 tests/test_engine_layout_cli.py` → 0; `python3 tests/test_engine_layout_bootstrap.py --compiled-reference ../Mossrail_BYOA_11_Checkpoint_Fonte.tar.gz build/engine` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-12-ENGINE-STRUCTURE.json": {"clauses": ["Os sete documentos e vinte namespaces da seção 70 estão presentes no checkout e no pacote extraído.", "O catálogo canônico aponta para arquivos e entradas reais, preserva caminhos legados e identifica fronteiras reservadas.", "O pacote passa a verificação SHA-256, preserva o plano de build e as fontes nativas verificadas, inicia MCP pelos caminhos novo e legado e executa o replay nativo de 200 quadros."]}}
- **Limites:** plugins namespace is reserved, not an implemented plugin manager; layout does not imply all subsystem feature requirements are complete; tested local source package, not marketplace distribution or hosted CI; Estrutura adaptável de repositório da seção 70; não certifica a funcionalidade interna de todos os namespaces.
- **Recibos e documentação:** [`docs/evidence/BYOA-12-ENGINE-STRUCTURE.json`](../../docs/evidence/BYOA-12-ENGINE-STRUCTURE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-71"></a>
## 71. Estrutura dos jogos

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Kit cria ou migra o layout normativo, arquivos de design e categorias de assets; sela fontes sem alterações; CLI nativa abre o manifesto ou raiz e preserva a compatibilidade com projetos legados.
- **Código/funções:** [`tools/mossrail_project_kit.py`](../../tools/mossrail_project_kit.py) · [`tools/mossrail_project_index.py`](../../tools/mossrail_project_index.py) · [`ProjectError`](../../tools/mossrail_project_kit.py#L52), [`require`](../../tools/mossrail_project_kit.py#L58), [`allowed_path`](../../tools/mossrail_project_kit.py#L63), [`IndexErrorReport`](../../tools/mossrail_project_index.py#L31), [`require`](../../tools/mossrail_project_index.py#L37), [`symbolic`](../../tools/mossrail_project_index.py#L42)
- **Algoritmos/mecanismos:** Descoberta de projeto, esquemas de manifesto e compatibilidade.; Offline metadata migration and integrity locks for Mossrail game projects.; Bounded, revisioned semantic index for explicitly selected Mossrail project documents.
- **Testes:** [`tests/test_mossrail_project_kit.py`](../../tests/test_mossrail_project_kit.py) · [`tests/native_project_manifest.py`](../../tests/native_project_manifest.py) · `python3 tests/test_mossrail_project_kit.py build/engine` → 0; `python3 tests/native_project_manifest.py build/engine` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-10-PROJECT-STRUCTURE.json": {"clauses": ["Estrutura de topo, arquivos de design e categorias de assets da seção 71 presentes na migração e na inicialização.", "Manifesto e lock funcionais: normalizar, criar de uma semente selada, verificar drift e preservar documentos existentes.", "Integração com ponto de entrada nativo: validar e reproduzir 200 quadros pelo manifesto e manter formatos legados."], "observations": {"top_level_paths_checked": 23, "design_files_checked": 5, "asset_categories_checked": 9, "normalized_existing_and_initialized_new": true, "legacy_files_preserved": true, "sources_from_a_verified_seed": true, "native_replay_frames_exact": 200, "native_ecs_fina…
- **Limites:** automatic runtime verification of the lock; OS distribution; cloud dependency resolution; save migration; hostile concurrent file mutations
- **Recibos e documentação:** [`docs/evidence/BYOA-10-PROJECT-STRUCTURE.json`](../../docs/evidence/BYOA-10-PROJECT-STRUCTURE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-72"></a>
## 72. Ciclo completo

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Ciclo fechado verificável de produção e correção em jogo real, com importação local, inspeção, replay, pacote Linux otimizado e exportação sob digest explícito.
- **Código/funções:** [`tools/mossrail_cycle_runtime.py`](../../tools/mossrail_cycle_runtime.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`need`](../../tools/mossrail_cycle_runtime.py#L19), [`read`](../../tools/mossrail_cycle_runtime.py#L24), [`digest`](../../tools/mossrail_cycle_runtime.py#L33), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Execução de etapas, replays e verificação de artefatos.; Execute a bounded native before/after production review in private staging.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_cycle_stage.py`](../../tests/test_mossrail_cycle_stage.py) · [`tests/test_mossrail_cycle_runtime.py`](../../tests/test_mossrail_cycle_runtime.py) · [`tests/test_mossrail_cycle_package.py`](../../tests/test_mossrail_cycle_package.py) · [`tests/test_mossrail_cycle_delivery.py`](../../tests/test_mossrail_cycle_delivery.py) · [`tests/test_mossrail_cycle_cli.py`](../../tests/test_mossrail_cycle_cli.py) · `make test-agent-cycle` → 0; `./mossrail cycle review --recipe fixtures/production-cycle/ronda-neon.json` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-44-PRODUCTION-CYCLE.json": {"requirements": [{"criterio": "Brief, instalação, compreensão, planejamento e arquitetura", "resultado": "pass", "observacao": "Fluxo explícito de recipe/guia; explicação, requisitos e arquitetura versionados, primeira validação nativa e instalação local do bundle executada do tar extraído."}, {"criterio": "Implementação, assets, nível e interface", "resultado": "pass", "observacao": "Cópias em staging, importação de 17 arquivos de fontes existentes, alteração real do objetivo e diálogo e captura de render demonstrando diferença."}, {"criterio": "Simulação, inspeção, correção e polimento", "resultado": "pass", "observacao": "Mesmo roteiro nat…
- **Limites:** Real bounded local 2D production iteration on an existing game; not an arbitrary game generator.; Optimization demonstrated on packaged size, not native runtime performance.; Export approved locally by exact SHA; no commercial/public deployment.
- **Recibos e documentação:** [`docs/evidence/BYOA-44-PRODUCTION-CYCLE.json`](../../docs/evidence/BYOA-44-PRODUCTION-CYCLE.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-73"></a>
## 73. Métricas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** CLI de eventos agrega as métricas do §73 por tarefa; coleta real fixa de build e simulação nativa headless no Linux.
- **Código/funções:** [`tools/mossrail_profiler_report.py`](../../tools/mossrail_profiler_report.py) · [`tools/mossrail_cli_output.py`](../../tools/mossrail_cli_output.py) · [`tools/mossrail_agent_reference.py`](../../tools/mossrail_agent_reference.py) · [`need`](../../tools/mossrail_profiler_report.py#L10), [`whole`](../../tools/mossrail_profiler_report.py#L14), [`name`](../../tools/mossrail_profiler_report.py#L17), [`require`](../../tools/mossrail_cli_output.py#L19), [`clean_text`](../../tools/mossrail_cli_output.py#L24), [`diagnostic`](../../tools/mossrail_cli_output.py#L30), [`ReferenceError`](../../tools/mossrail_agent_reference.py#L28), [`need`](../../tools/mossrail_agent_reference.py#L32), [`output`](../../tools/mossrail_agent_reference.py#L37)
- **Algoritmos/mecanismos:** Coleta de medidas e exportação estruturada por tarefa.; Summarize measured scope walls, timeline and folded exclusive time.; Bounded machine and readable views for Mossrail CLI batch reports.; Generate deterministic command references from the running local interfaces.
- **Testes:** [`tests/test_mossrail_managed_session.py`](../../tests/test_mossrail_managed_session.py) · [`tests/test_mossrail_context_gather.py`](../../tests/test_mossrail_context_gather.py) · [`tests/test_mossrail_metrics_usage.py`](../../tests/test_mossrail_metrics_usage.py) · [`tests/test_mossrail_metrics_times.py`](../../tests/test_mossrail_metrics_times.py) · [`tests/test_mossrail_metrics_quality.py`](../../tests/test_mossrail_metrics_quality.py) · [`tests/test_mossrail_metrics_cli.py`](../../tests/test_mossrail_metrics_cli.py) · [`tests/test_mossrail_metrics_capture.py`](../../tests/test_mossrail_metrics_capture.py) · `make test-agent-metrics` → 0; `python3 tools/mossrail_agent_reference.py --check` → 0; `./mossrail docs index --check` → 0; `tests/test_mossrail_managed_session.py tests/test_mossrail_context_gather.py` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-37-METRICS.json": {"requirements": [{"criterio": "Tokens por tarefa; chamadas, erros, sucesso, correções e intervenções humanas", "resultado": "pass", "observacao": "CLI e agregador de uso validados com tipos exatos, ausência explícita e tarefas intercaladas. Dados de provedor são fornecidos pelo operador."}, {"criterio": "Tempo até primeiro jogo e tempo de implementação", "resultado": "pass", "observacao": "Cronologia por tarefa e marcos validados pelo CLI; tempo até jogável também observado em replay real até o objetivo."}, {"criterio": "Regressões, requisitos atendidos, consistência visual e bugs", "resultado": "pass", "observacao": "Contagem por chave e tarefa e méd…
- **Limites:** explicit trusted input, not billing or provider integration; Linux native build and headless simulation; no rendered FPS/GPU claim
- **Recibos e documentação:** [`docs/evidence/BYOA-37-METRICS.json`](../../docs/evidence/BYOA-37-METRICS.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-74"></a>
## 74. Mossrail Agent Benchmark

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Protocolo de benchmark com nove cenários, identidade e orçamento, baselines reais Mossrail/Godot e comparação de recibos equivalentes; sem métricas inventadas de Unity/Unreal.
- **Código/funções:** [`tools/mossrail_agent_benchmark.py`](../../tools/mossrail_agent_benchmark.py) · [`tools/mossrail_agent_benchmark_compare.py`](../../tools/mossrail_agent_benchmark_compare.py) · [`need`](../../tools/mossrail_agent_benchmark.py#L20), [`digest`](../../tools/mossrail_agent_benchmark.py#L24), [`label`](../../tools/mossrail_agent_benchmark.py#L28), [`need`](../../tools/mossrail_agent_benchmark_compare.py#L22), [`label`](../../tools/mossrail_agent_benchmark_compare.py#L27), [`pin`](../../tools/mossrail_agent_benchmark_compare.py#L32)
- **Algoritmos/mecanismos:** Benchmark controlado com comparadores e orçamento.; Offline benchmark plan and measured local baselines; never fabricate competitor receipts.; Inert, reproducible comparison of declared external agent-benchmark receipts.
- **Testes:** [`tests/acceptance_agent_benchmark.py`](../../tests/acceptance_agent_benchmark.py) · `python3 tests/acceptance_agent_benchmark.py` Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-92-BENCHMARK-AGENTES.json": {"requirements": [{"criterio": "Nove requisitos comuns e identidade de agente, modelo, orçamento e hardware", "resultado": "pass", "observacao": "Plano fixa cargas e requisitos por SHA, identidade de agente/modelo/host e limites. Comparador recusa divergência, diferencia ausência de zero e não calcula delta para orçamento sem medição."}, {"criterio": "Sete baselines de jogo e correção controlada", "resultado": "pass", "observacao": "Plataforma, metroidvania, RPG3D, FPS com arena local separada, mundo aberto, estratégia e correção/replay. Demos funcionais, não jogos completos por equipes/IA."}, {"criterio": "Polimento e exportação", "resultado…
- **Limites:** Entrega do protocolo e baselines locais, não uma comparação de produção real nos quatro motores.; Unity/Unreal sem rodada e nenhuma rodada equivalente com o mesmo agente/modelo nos quatro motores.; Comparativo Godot restrito à navegação; tempos incluem cold start/JSON. Sem publicação externa.
- **Recibos e documentação:** [`docs/evidence/BYOA-92-BENCHMARK-AGENTES.json`](../../docs/evidence/BYOA-92-BENCHMARK-AGENTES.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-75"></a>
## 75. Regras de arquitetura

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Gate local de 15 regras com provas da API/CLI/Editor, inspeção seletiva, transações, runtime e distribuição WebAssembly revalidada.
- **Código/funções:** [`tools/mossrail_architecture_runtime.py`](../../tools/mossrail_architecture_runtime.py) · [`tools/mossrail_architecture_build.py`](../../tools/mossrail_architecture_build.py) · [`need`](../../tools/mossrail_architecture_runtime.py#L16), [`diagnostics`](../../tools/mossrail_architecture_runtime.py#L32), [`optional`](../../tools/mossrail_architecture_runtime.py#L59), [`run`](../../tools/mossrail_architecture_build.py#L34)
- **Algoritmos/mecanismos:** Verificação declarativa de contratos, fronteiras e regras de arquitetura.; Architectural evidence from local CLI contracts and real headless timings.; Inspect a local Mossrail portable/editor distribution, without executing it.
- **Testes:** Não mapeado. · `all-unit.log` → 0; `wasi.log` → 0; `contract.json` → 0; `distribution.json` → 0; `build-runtime.json` → 0; `terrain-editor.log` → 0 Comandos/nomes dos logs históricos no recibo; este gerador não os executa.
- **Resultados:** {"docs/evidence/BYOA-84-ARQUITETURA-VERIFICAVEL.json": {"requirements": [{"criterio": "equivalente programático para autoria visual", "resultado": "pass", "observacao": "visual"}, {"criterio": "artefatos gerados inspecionáveis", "resultado": "pass", "observacao": "inspection"}, {"criterio": "diagnósticos estruturados", "resultado": "pass", "observacao": "runtime"}, {"criterio": "validação de alterações", "resultado": "pass", "observacao": "transactions"}, {"criterio": "proteção e reversão", "resultado": "pass", "observacao": "transactions"}, {"criterio": "contratos verificáveis e documentados", "resultado": "pass", "observacao": "contracts"}, {"criterio": "extensões e módulos descobríveis",…
- **Limites:** Evidence for supported product paths and recorded contracts; not universal equivalence for untested operations.; No graphical editor interaction required for headless authoring/export; Chromium ran real local Game View to verify distribution.; Native plugins are still reserved, platform coverage and template/multiplayer parity are independent requirements. No external hosting or hardware test.
- **Recibos e documentação:** [`docs/evidence/BYOA-84-ARQUITETURA-VERIFICAVEL.json`](../../docs/evidence/BYOA-84-ARQUITETURA-VERIFICAVEL.json) · [`MOSSRAIL_SPECIFICATION.md`](../../MOSSRAIL_SPECIFICATION.md)

<a id="topico-76"></a>
## 76. Direção criativa e visão do jogo

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Detectar divergências entre requisitos, cenas e mecânicas; revisar uma vertical slice contra os pilares aprovados.
- **Código/funções:** [`tools/mossrail_studio_vision.py`](../../tools/mossrail_studio_vision.py) · [`need`](../../tools/mossrail_studio_vision.py#L7), [`sha`](../../tools/mossrail_studio_vision.py#L9), [`validate`](../../tools/mossrail_studio_vision.py#L10)
- **Algoritmos/mecanismos:** Check pinned creative requirements against a real Ronda Neon slice.
- **Testes:** [`tests/acceptance_studio_vision.py`](../../tests/acceptance_studio_vision.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-76-RECOVERY.json": {"requirements": {"orientacao": ["interact"], "ronda-curta": ["goal"]}, "observed": true, "metricas_ou_flags_do_recibo": {"recovered": true, "observed": true, "goal_frame": 178, "passed": true}}, "contagem_clausulas_declaradas": {"validated": 10}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-76-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-76-RECOVERY.json) · [`docs/STUDIO-VISION.md`](../../docs/STUDIO-VISION.md)

<a id="topico-77"></a>
## 77. Bíblia artística e identidade visual

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar assets novos com referências aprovadas e registrar exceções justificadas; revisão visual pelo agente.
- **Código/funções:** [`tools/mossrail_studio_art_bible.py`](../../tools/mossrail_studio_art_bible.py) · [`require`](../../tools/mossrail_studio_art_bible.py#L23), [`words`](../../tools/mossrail_studio_art_bible.py#L28), [`keys`](../../tools/mossrail_studio_art_bible.py#L32)
- **Algoritmos/mecanismos:** Author, version, and review an art bible against pinned native PNGs.
- **Testes:** [`tests/acceptance_studio_art_bible.py`](../../tests/acceptance_studio_art_bible.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-77-RECOVERY.json": {"campos_do_recibo": {"validated": {"valid": true, "style_version": 1, "bible_sha256": "e32405599136559ecd6de30d03879ef54ed452ed52e3d7614ad6d3a72c68167b", "profiles": ["guardiao", "rua-noturna", "viajante"]}, "v2_parent": "e32405599136559ecd6de30d03879ef54ed452ed52e3d7614ad6d3a72c68167b", "stale_signoff": {"code": "MR_ART_BIBLE_INVALID", "severity": "error", "message": "Visual review is not tied to this candidate, art-bible version and profile."}}}, "contagem_clausulas_declaradas": {"validated": 12}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-77-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-77-RECOVERY.json) · [`docs/STUDIO-ART-BIBLE.md`](../../docs/STUDIO-ART-BIBLE.md) · [`fixtures/studio-grade/art-bible-viajante-concept-imagegen.png`](../../fixtures/studio-grade/art-bible-viajante-concept-imagegen.png)

<a id="topico-78"></a>
## 78. Concept art e geração de imagens

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Gerar e importar candidatos reais, manter consistência entre vistas e preservar áreas não editadas.
- **Código/funções:** [`tools/mossrail_studio_concept.py`](../../tools/mossrail_studio_concept.py) · [`note`](../../tools/mossrail_studio_concept.py#L19), [`pinned`](../../tools/mossrail_studio_concept.py#L23), [`job`](../../tools/mossrail_studio_concept.py#L31)
- **Algoritmos/mecanismos:** Portable, credential-free concept-art handoff and review for Mossrail agents.
- **Testes:** [`tests/acceptance_studio_concept.py`](../../tests/acceptance_studio_concept.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-78-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"panel_rgba_exact": true, "native_sprite_readiness": false}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** O adaptador prepara entrega/importação; a geração é externa, não uma capacidade própria do motor.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-78-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-78-RECOVERY.json) · [`docs/STUDIO-CONCEPT-ART.md`](../../docs/STUDIO-CONCEPT-ART.md) · [`fixtures/studio-grade/concept/sheet-a-imagegen.png`](../../fixtures/studio-grade/concept/sheet-a-imagegen.png)

<a id="topico-79"></a>
## 79. Pixel art profissional

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Validar pixels fora da paleta, alinhamento, transparência e ausência de alterações fora da máscara; capturar em escala nativa e ampliada.
- **Código/funções:** [`tools/mossrail_studio_pixel.py`](../../tools/mossrail_studio_pixel.py) · [`image`](../../tools/mossrail_studio_pixel.py#L21), [`mask`](../../tools/mossrail_studio_pixel.py#L28), [`atlased`](../../tools/mossrail_studio_pixel.py#L38)
- **Algoritmos/mecanismos:** Native pixel-art editing/review for an explicitly pinned local asset pack.
- **Testes:** [`tests/acceptance_studio_pixel.py`](../../tests/acceptance_studio_pixel.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-79-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"gutter_corruption_detected": true, "production_asset_unchanged": true}}, "contagem_clausulas_declaradas": {"validated": 16}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-79-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-79-RECOVERY.json) · [`docs/STUDIO-PIXEL-ART.md`](../../docs/STUDIO-PIXEL-ART.md)

<a id="topico-80"></a>
## 80. Sprites e animação quadro a quadro

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Reproduzir ciclos no cenário real, medir deslizamento dos pés, saltos de pivô e continuidade de loop.
- **Código/funções:** [`tools/mossrail_studio_sprite_replay.py`](../../tools/mossrail_studio_sprite_replay.py) · [`source`](../../tools/mossrail_studio_sprite_replay.py#L21), [`lift`](../../tools/mossrail_studio_sprite_replay.py#L28), [`native`](../../tools/mossrail_studio_sprite_replay.py#L36)
- **Algoritmos/mecanismos:** Reproduce marked frame animations on native Ronda Neon render/telemetry.
- **Testes:** [`tests/acceptance_studio_sprite_replay.py`](../../tests/acceptance_studio_sprite_replay.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-80-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"native_replay": true, "max_support_residual_px": 2, "max_pivot_y_error_px": 0, "max_correction_x_px": 4}}, "contagem_clausulas_declaradas": {"validated": 14}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-80-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-80-RECOVERY.json) · [`docs/STUDIO-SPRITE-REPLAY.md`](../../docs/STUDIO-SPRITE-REPLAY.md) · [`fixtures/studio-grade/sprite-replay/cels-imagegen.png`](../../fixtures/studio-grade/sprite-replay/cels-imagegen.png)

<a id="topico-81"></a>
## 81. Tilesets e composição 2D/2.5D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testar passagem sob copas e telhados, colisões de portas, costuras entre tiles e consistência de escala com avatar.
- **Código/funções:** [`tools/mossrail_studio_tiles.py`](../../tools/mossrail_studio_tiles.py) · [`source`](../../tools/mossrail_studio_tiles.py#L23), [`stitch`](../../tools/mossrail_studio_tiles.py#L30), [`render`](../../tools/mossrail_studio_tiles.py#L53)
- **Algoritmos/mecanismos:** Shared-coordinate 2D/2.5D terrain build, walk audit and layered render.
- **Testes:** [`tests/acceptance_studio_tiles.py`](../../tests/acceptance_studio_tiles.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-81-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"atlas_layers": 17}}, "contagem_clausulas_declaradas": {"validated": 17}}
- **Limites:** Headless logical-grid preview using Ronda Neon ImageGen assets; does not replace native Ronda Neon scene/player.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-81-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-81-RECOVERY.json) · [`docs/STUDIO-TILE-COMPOSITION.md`](../../docs/STUDIO-TILE-COMPOSITION.md) · [`fixtures/studio-grade/tiles/props-imagegen.png`](../../fixtures/studio-grade/tiles/props-imagegen.png)

<a id="topico-82"></a>
## 82. Modelagem 3D e geometria

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Validar malhas, UVs e orçamento de triângulos; renderizar turntable e testar importação em runtime.
- **Código/funções:** [`tools/mossrail_studio_geometry.py`](../../tools/mossrail_studio_geometry.py) · [`vec`](../../tools/mossrail_studio_geometry.py#L26), [`blockout`](../../tools/mossrail_studio_geometry.py#L30), [`gltf`](../../tools/mossrail_studio_geometry.py#L60)
- **Algoritmos/mecanismos:** Block out, audit, and import modular geometry through the native engine.
- **Testes:** [`tests/acceptance_studio_geometry.py`](../../tests/acceptance_studio_geometry.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-82-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"source_units_to_m": 0.01, "negative_non_manifold_detected": true}}, "contagem_clausulas_declaradas": {"validated": 16}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-82-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-82-RECOVERY.json) · [`docs/STUDIO-GEOMETRY.md`](../../docs/STUDIO-GEOMETRY.md)

<a id="topico-83"></a>
## 83. Personagens 3D e rigging

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testar poses extremas, deformação, interpenetração e consistência entre LODs; revisão de silhueta.
- **Código/funções:** [`tools/mossrail_studio_rig.py`](../../tools/mossrail_studio_rig.py) · [`quat`](../../tools/mossrail_studio_rig.py#L27), [`make_clip`](../../tools/mossrail_studio_rig.py#L32), [`deformation`](../../tools/mossrail_studio_rig.py#L65)
- **Algoritmos/mecanismos:** Rig authoring, native skinning and joint/LOD review for headless agents.
- **Testes:** [`tests/acceptance_studio_rig.py`](../../tests/acceptance_studio_rig.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-83-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"retarget_scale": 1.15}}, "contagem_clausulas_declaradas": {"validated": 15}}
- **Limites:** Technical character blockout; reported crossings reject the extreme poses as production-ready.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-83-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-83-RECOVERY.json) · [`docs/STUDIO-CHARACTER-RIG.md`](../../docs/STUDIO-CHARACTER-RIG.md)

<a id="topico-84"></a>
## 84. Materiais, texturas e superfícies

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar materiais sob várias luzes; detectar costuras, mapas inválidos e perda excessiva de detalhe.
- **Código/funções:** [`tools/mossrail_studio_material.py`](../../tools/mossrail_studio_material.py) · [`u8`](../../tools/mossrail_studio_material.py#L21), [`normalize`](../../tools/mossrail_studio_material.py#L25), [`source`](../../tools/mossrail_studio_material.py#L30)
- **Algoritmos/mecanismos:** Texture prep and cross-light reference renders for headless material agents.
- **Testes:** [`tests/acceptance_studio_material.py`](../../tests/acceptance_studio_material.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-84-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"stage_meters": 2, "bad_normal_detected": true, "invalid_roughness_channel_detected": true}}, "contagem_clausulas_declaradas": {"validated": 12}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-84-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-84-RECOVERY.json) · [`docs/STUDIO-MATERIALS.md`](../../docs/STUDIO-MATERIALS.md) · [`fixtures/studio-grade/material/materials-imagegen.png`](../../fixtures/studio-grade/material/materials-imagegen.png)

<a id="topico-85"></a>
## 85. Animação corporal avançada

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Medir foot sliding, penetração, alcance, continuidade de velocidade e revisar clipes em contexto de gameplay.
- **Código/funções:** [`tools/mossrail_studio_motion.py`](../../tools/mossrail_studio_motion.py) · [`qz`](../../tools/mossrail_studio_motion.py#L25), [`point`](../../tools/mossrail_studio_motion.py#L30), [`take_asset`](../../tools/mossrail_studio_motion.py#L34)
- **Algoritmos/mecanismos:** Author and replay a contact-aware body motion through native FK and skin.
- **Testes:** [`tests/acceptance_studio_motion.py`](../../tests/acceptance_studio_motion.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-85-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"sample_count": 24, "fps": 24}}, "contagem_clausulas_declaradas": {"validated": 16}}
- **Limites:** technical courtyard pickup replay on native FK and skin, not a shipped gameplay controller
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-85-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-85-RECOVERY.json) · [`docs/STUDIO-BODY-MOTION.md`](../../docs/STUDIO-BODY-MOTION.md)

<a id="topico-86"></a>
## 86. Atuação facial e personagens expressivos

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Revisar sincronização audiovisual, continuidade emocional e deformações em close-up.
- **Código/funções:** [`tools/mossrail_studio_face.py`](../../tools/mossrail_studio_face.py) · [`spans`](../../tools/mossrail_studio_face.py#L29), [`draw`](../../tools/mossrail_studio_face.py#L51), [`run`](../../tools/mossrail_studio_face.py#L78)
- **Algoritmos/mecanismos:** Render a directed close-up from real local speech timing and native skin.
- **Testes:** [`tests/acceptance_studio_face.py`](../../tests/acceptance_studio_face.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-86-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"frames": 38, "fps": 24, "max_quantization_ms": 20.083333333333258, "media_drift_ms": 0.6669999999999732}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Synthetic English dialogue from actual offline Flite segments, not a forced aligner for recordings.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-86-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-86-RECOVERY.json) · [`docs/STUDIO-FACIAL-PERFORMANCE.md`](../../docs/STUDIO-FACIAL-PERFORMANCE.md)

<a id="topico-87"></a>
## 87. Vestuário, cabelo e simulação secundária

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Executar movimentos extremos e verificar clipping, explosões numéricas e custo por personagem.
- **Código/funções:** [`tools/mossrail_studio_secondary.py`](../../tools/mossrail_studio_secondary.py) · [`offset`](../../tools/mossrail_studio_secondary.py#L22), [`pack`](../../tools/mossrail_studio_secondary.py#L26), [`extras`](../../tools/mossrail_studio_secondary.py#L42)
- **Algoritmos/mecanismos:** Bake bounded cape, hair and accessory motion on native character poses.
- **Testes:** [`tests/acceptance_studio_secondary.py`](../../tests/acceptance_studio_secondary.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-87-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"fps": 60, "ticks": 34}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Cloth uses torso/head spheres, not garment self-collision; mobile is rigid socket-follow, not device QA.; Fixed-step point constraints, sphere clipping checks; not self-collision, swept cape or device benchmarking.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-87-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-87-RECOVERY.json) · [`docs/STUDIO-SECONDARY-MOTION.md`](../../docs/STUDIO-SECONDARY-MOTION.md)

<a id="topico-88"></a>
## 88. Direção de iluminação e composição

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Capturar cenas em horários e câmeras diferentes; verificar legibilidade, exposição e continuidade visual.
- **Código/funções:** [`tools/mossrail_studio_light.py`](../../tools/mossrail_studio_light.py) · [`numeric`](../../tools/mossrail_studio_light.py#L23), [`vec`](../../tools/mossrail_studio_light.py#L27), [`dot`](../../tools/mossrail_studio_light.py#L31)
- **Algoritmos/mecanismos:** Direct native scene lighting across cameras, hours and atmospheric presets.
- **Testes:** [`tests/acceptance_studio_light.py`](../../tests/acceptance_studio_light.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-88-RECOVERY.json": {"campos_do_recibo": {"backend": {"kind": "egl-opengl", "egl_version": "1.5", "vendor": "Mesa", "renderer": "llvmpipe (LLVM 19.1.7, 256 bits)", "gl_version": "4.5 (Core Profile) Mesa 25.0.7-2+deb13u1", "shading_language_version": "4.50"}, "materials": "authored architectural blockout, not a shipped map", "volume_kind": "homogeneous bounded integrate with native depth", "scope": "Reference capture via llvmpipe; not physical-monitor validation or production lighting approval."}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Reference capture via llvmpipe; not physical-monitor validation or production lighting approval.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-88-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-88-RECOVERY.json) · [`docs/STUDIO-LIGHT-DIRECTION.md`](../../docs/STUDIO-LIGHT-DIRECTION.md)

<a id="topico-89"></a>
## 89. VFX e linguagem de efeitos

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Testar efeitos em combate real, visibilidade de ameaças, acessibilidade e orçamento GPU.
- **Código/funções:** [`tools/mossrail_studio_vfx_combat.py`](../../tools/mossrail_studio_vfx_combat.py) · [`source`](../../tools/mossrail_studio_vfx_combat.py#L17), [`emitters`](../../tools/mossrail_studio_vfx_combat.py#L22), [`png`](../../tools/mossrail_studio_vfx_combat.py#L27)
- **Algoritmos/mecanismos:** Bind artistic VFX sprites to actual fictional arena events and audit presentation.
- **Testes:** [`tests/acceptance_studio_vfx_combat.py`](../../tests/acceptance_studio_vfx_combat.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-89-RECOVERY.json": {"campos_do_recibo": {"actions": [{"frame": 2, "type": "impact", "target": "ash", "id": "cue-0", "presets": ["impact", "smoke", "fire"], "tier": "critical"}, {"frame": 17, "type": "heal", "target": "ash", "id": "cue-1", "presets": ["water"], "tier": "support"}, {"frame": 22, "type": "launched", "target": "ash", "id": "cue-2", "presets": ["magic"], "tier": "support"}, {"frame": 23, "type": "impact", "target": "ash", "id": "cue-3", "presets": ["impact", "smoke"], "tier": "contact"}, {"frame": 29, "type": "impact", "target": "ash", "id": "cue-4", "presets": ["impact", "smoke"], "tier": "contact"}, {"frame": 29, "type": "impact", "target": "moss",…
- **Limites:** A evidência não cobre o desempenho em toda a variedade de hardware ou todos os perfis de acessibilidade.; real local videogame simulation; effects in a stationary arena preview; software compute parity, no physical GPU timing or photosensitivity certification
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-89-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-89-RECOVERY.json) · [`docs/STUDIO-COMBAT-VFX.md`](../../docs/STUDIO-COMBAT-VFX.md) · [`fixtures/studio-grade/vfx/effects-imagegen.png`](../../fixtures/studio-grade/vfx/effects-imagegen.png)

<a id="topico-90"></a>
## 90. Game feel e responsividade

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Medir latência input-to-action e consistência de comandos; comparar variantes por playtest.
- **Código/funções:** [`tools/mossrail_studio_feel.py`](../../tools/mossrail_studio_feel.py) · [`preview`](../../tools/mossrail_studio_feel.py#L18), [`main`](../../tools/mossrail_studio_feel.py#L63)
- **Algoritmos/mecanismos:** Compare control variants on identical input, then verify synchronized feedback.
- **Testes:** [`tests/acceptance_studio_feel.py`](../../tests/acceptance_studio_feel.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-90-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"pair_source_identical": true}}, "contagem_clausulas_declaradas": {"validated": 12}}
- **Limites:** A medição automatizada não equivale a avaliação humana de sensação de jogo.; simulation tick latency, scripted A/B not human playtest, haptics tested with injected browser function only
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-90-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-90-RECOVERY.json) · [`docs/STUDIO-GAME-FEEL.md`](../../docs/STUDIO-GAME-FEEL.md)

<a id="topico-91"></a>
## 91. Design de combate e encontros

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Simular estratégias e testar encontros com perfis variados; verificar ataques inevitáveis e estratégias dominantes conforme regras do jogo.
- **Código/funções:** [`tools/mossrail_studio_encounter.py`](../../tools/mossrail_studio_encounter.py) · [`run`](../../tools/mossrail_studio_encounter.py#L14), [`main`](../../tools/mossrail_studio_encounter.py#L67)
- **Algoritmos/mecanismos:** Compile boss encounter plans and evaluate only real fictional arena outcomes.
- **Testes:** [`tests/acceptance_studio_encounter.py`](../../tests/acceptance_studio_encounter.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-91-RECOVERY.json": {"campos_do_recibo": {"design": {"boss": "thorn-warden", "hero": "courier", "archetypes": {"mobile-courier": "counterattacks after an opening", "warden": "beam, delayed area and projectile with staged pressure", "healer": "restores boss health at phase break"}, "arena": {"id": "wet-grove", "bounds": [[-5, -2, -8], [23, 2, 23]], "archetype_slots": {"courier": "mobile-courier", "thorn-warden": "warden", "bud-sprite": "healer"}}, "phases": [{"id": "probe", "start": 0, "end": 34}, {"id": "enrage", "start": 34, "end": 72}], "ticks": 72}, "scope": "Matched deterministic script probes in fantasy game; cannot certify all strategies or human reaction w…
- **Limites:** Matched deterministic script probes in fantasy game; cannot certify all strategies or human reaction windows.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-91-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-91-RECOVERY.json) · [`docs/STUDIO-ENCOUNTERS.md`](../../docs/STUDIO-ENCOUNTERS.md)

<a id="topico-92"></a>
## 92. Level design e ritmo

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testar alcançabilidade, duração, rotas alternativas e distribuição de encontros; revisar ritmo com sessões reais.
- **Código/funções:** [`tools/mossrail_studio_pacing.py`](../../tools/mossrail_studio_pacing.py) · [`run`](../../tools/mossrail_studio_pacing.py#L10), [`main`](../../tools/mossrail_studio_pacing.py#L55)
- **Algoritmos/mecanismos:** Separate authored blockout from measured native route and pacing evidence.
- **Testes:** [`tests/acceptance_studio_pacing.py`](../../tests/acceptance_studio_pacing.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-92-RECOVERY.json": {"campos_do_recibo": {"scope": "Two native scripted Ronda Neon sessions; separate stand-alone blockout demo. Zones are design annotations, not added game content."}}, "contagem_clausulas_declaradas": {"validated": 12}}
- **Limites:** Two native scripted Ronda Neon sessions; separate stand-alone blockout demo. Zones are design annotations, not added game content.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-92-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-92-RECOVERY.json) · [`docs/STUDIO-LEVEL-PACING.md`](../../docs/STUDIO-LEVEL-PACING.md)

<a id="topico-93"></a>
## 93. Construção de mundos e storytelling ambiental

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Verificar coerência de escala, regras ambientais, transições de biomas e estabilidade em percursos longos.
- **Código/funções:** [`tools/mossrail_studio_world_story.py`](../../tools/mossrail_studio_world_story.py) · [`run`](../../tools/mossrail_studio_world_story.py#L13), [`main`](../../tools/mossrail_studio_world_story.py#L66)
- **Algoritmos/mecanismos:** Ecologically authored regions, streamed traversal and a persistent site clue.
- **Testes:** [`tests/acceptance_studio_world_story.py`](../../tests/acceptance_studio_world_story.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-93-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"traversal_steps": 255}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** authored side-trail along one axis, separate 3D terrain streaming probe, mockup composition not a published open world
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-93-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-93-RECOVERY.json) · [`docs/STUDIO-ENVIRONMENT-STORY.md`](../../docs/STUDIO-ENVIRONMENT-STORY.md)

<a id="topico-94"></a>
## 94. Narrativa e construção de universo

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Detectar contradições de flags e cronologia; testar caminhos narrativos e revisar coerência literária.
- **Código/funções:** [`tools/mossrail_studio_narrative.py`](../../tools/mossrail_studio_narrative.py) · [`catalog`](../../tools/mossrail_studio_narrative.py#L12), [`path`](../../tools/mossrail_studio_narrative.py#L20), [`native`](../../tools/mossrail_studio_narrative.py#L42)
- **Algoritmos/mecanismos:** Validate, compare, localize, and replay a narrative bible with causal state.
- **Testes:** [`tests/acceptance_studio_narrative.py`](../../tests/acceptance_studio_narrative.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-94-RECOVERY.json": {"campos_do_recibo": {"validation": {"schema": "mossrail.studio-narrative-validate/v1", "passed": true, "diagnostics": [], "reachable_nodes": ["bilhete", "entrada", "relato", "silencio"], "reachable_choices": [{"node": "bilhete", "choice": "tell"}, {"node": "bilhete", "choice": "withhold"}, {"node": "entrada", "choice": "inspect"}], "explored_states": 4, "transition_checks": 3, "arc_scope": "reachable-nodes-and-observed-edges-not-one-joint-run"}, "localization": {"catalog_sha256": "49cb89e53e111166ddf947bbd68bca15ef18b191bfd01bd905bcb3bf2bc3cfda", "strings_per_language": 7, "native_validation": "{\"valid\":true,\"version\":1}", "native_opening…
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-94-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-94-RECOVERY.json) · [`docs/STUDIO-NARRATIVE-BIBLE.md`](../../docs/STUDIO-NARRATIVE-BIBLE.md)

<a id="topico-95"></a>
## 95. Design de progressão e economia

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testar progressão completa, inflação, recursos insuficientes e recompensas duplicadas; comparar distribuições.
- **Código/funções:** [`tools/mossrail_studio_economy.py`](../../tools/mossrail_studio_economy.py) · [`roll`](../../tools/mossrail_studio_economy.py#L9), [`native`](../../tools/mossrail_studio_economy.py#L11), [`run`](../../tools/mossrail_studio_economy.py#L19)
- **Algoritmos/mecanismos:** Run full crafting probes and a matched-seed economy sample.
- **Testes:** [`tests/acceptance_studio_economy.py`](../../tests/acceptance_studio_economy.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-95-RECOVERY.json": {"campos_do_recibo": {"progression_runtime": {"native_sha256": "93ec77ef9cb99311c4e4afcfb093913691037498fa6e83a41c0b77e73f179f7c", "result": {"faction": "watch", "level": 3, "perks": ["bright-light", "night-patrol"], "relationships": {"keeper": 3}, "reputation": {"watch": 5}, "skill_points": 1, "skills": ["focus"], "team": "east-watch", "xp": 30}, "rules": {"checkpoint": false, "elapsed": 178, "life_state": "alive", "lives": 3, "mode": "objective", "objectives": {"exit": {"complete": true, "count": 1, "required": 1}}, "phase": "won", "respawn": false, "respawn_in": null, "score": 0, "timer_remaining": null}, "signals": [{"frame": 19, "signals"…
- **Limites:** Offline design test, authored rates, no real user telemetry or pricing market.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-95-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-95-RECOVERY.json) · [`docs/STUDIO-ECONOMY.md`](../../docs/STUDIO-ECONOMY.md)

<a id="topico-96"></a>
## 96. UI/UX e design system

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Comparar implementação com mockups, testar todas as interações e resoluções; verificar contraste e texto cortado.
- **Código/funções:** [`tools/mossrail_studio_ui_benchmark.py`](../../tools/mossrail_studio_ui_benchmark.py) · [`run`](../../tools/mossrail_studio_ui_benchmark.py#L8)
- **Algoritmos/mecanismos:** Turn the offline browser receipts into a mockup/contrast design gate.
- **Testes:** [`tests/acceptance_studio_ui.cjs`](../../tests/acceptance_studio_ui.cjs) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-96-RECOVERY.json": {"campos_do_recibo": {"scope": "Geometry comparison to image-derived visual target; no pixel identity or physical phone/controller proof."}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** A fixture inclui emulação de viewport/toque; não é auditoria universal de interação e acessibilidade.; Geometry comparison to image-derived visual target; no pixel identity or physical phone/controller proof.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-96-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-96-RECOVERY.json) · [`docs/STUDIO-RONDA-UI.md`](../../docs/STUDIO-RONDA-UI.md) · [`fixtures/studio-grade/interface/posto-preview.png`](../../fixtures/studio-grade/interface/posto-preview.png)

<a id="topico-97"></a>
## 97. Onboarding e experiência do jogador

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Testar primeira sessão sem conhecimento prévio; medir abandono, compreensão e tempo até primeira ação significativa.
- **Código/funções:** [`tools/mossrail_studio_onboarding.py`](../../tools/mossrail_studio_onboarding.py) · [`replay`](../../tools/mossrail_studio_onboarding.py#L8), [`split`](../../tools/mossrail_studio_onboarding.py#L18), [`observe`](../../tools/mossrail_studio_onboarding.py#L24)
- **Algoritmos/mecanismos:** Contextual first-run flow over authoritative native replay and save/resume.
- **Testes:** [`tests/acceptance_studio_onboarding.py`](../../tests/acceptance_studio_onboarding.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-97-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"resumed_native_frame": 95, "first_context_action_tick": 29}}, "contagem_clausulas_declaradas": {"validated": 9}}
- **Limites:** Primeira sessão automatizada não mede abandono real ou compreensão humana.; Scripted naïve input and actual native resume; objective comprehension is an observable proxy, not human usability.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-97-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-97-RECOVERY.json) · [`docs/STUDIO-FIRST-SESSION.md`](../../docs/STUDIO-FIRST-SESSION.md)

<a id="topico-98"></a>
## 98. Composição musical e chiptune

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Renderizar offline sem placa de som; testar loops sem cliques, transições e variedade musical; revisão auditiva externa.
- **Código/funções:** [`tools/mossrail_studio_chiptune.py`](../../tools/mossrail_studio_chiptune.py) · [`tone`](../../tools/mossrail_studio_chiptune.py#L9), [`wav`](../../tools/mossrail_studio_chiptune.py#L15), [`performance`](../../tools/mossrail_studio_chiptune.py#L21)
- **Algoritmos/mecanismos:** Offline score, chiptune synthesis and reproducible adaptive game music.
- **Testes:** [`tests/acceptance_studio_music.py`](../../tests/acceptance_studio_music.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-98-RECOVERY.json": {"campos_do_recibo": {"runtime_ticks": {"interact": 19, "goal": 178}, "adaptive_bars": {"0": 0, "1": 2, "2": 1}, "voices": {"lead": {"wave": "pulse", "duty": 0.25, "attack_ms": 8, "release_ms": 34, "gain": 0.19, "pan": 0.18, "program": 80}, "bass": {"wave": "triangle", "duty": 0.5, "attack_ms": 12, "release_ms": 30, "gain": 0.18, "pan": -0.2, "program": 38}, "glint": {"wave": "sine", "duty": 0.5, "attack_ms": 14, "release_ms": 28, "gain": 0.12, "pan": 0.6, "program": 81}, "dust": {"wave": "noise", "duty": 0.5, "attack_ms": 3, "release_ms": 20, "gain": 0.055, "pan": -0.4, "program": 116}}, "wave": {"samples_per_channel": 192000, "rate": 24000, …
- **Limites:** Offline synthesized audio; no hardware or outside listener acceptance asserted.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-98-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-98-RECOVERY.json) · [`docs/STUDIO-CHIPTUNE.md`](../../docs/STUDIO-CHIPTUNE.md)

<a id="topico-99"></a>
## 99. Sound design e síntese procedural

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Renderizar amostras e espectrogramas; testar repetição, clipping e correspondência entre ação e som.
- **Código/funções:** [`tools/mossrail_studio_sfx.py`](../../tools/mossrail_studio_sfx.py) · [`render`](../../tools/mossrail_studio_sfx.py#L9), [`main`](../../tools/mossrail_studio_sfx.py#L83)
- **Algoritmos/mecanismos:** Render a local event sound bank and spatial stereo proof from game telemetry.
- **Testes:** [`tests/acceptance_studio_sfx.py`](../../tests/acceptance_studio_sfx.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-99-RECOVERY.json": {"campos_do_recibo": {"scope": "Software-only measurements; imported Foley-style waveform is a prior game file, no live field recording or subjective audio certification."}}, "contagem_clausulas_declaradas": {"validated": 13}}
- **Limites:** Software-only measurements; imported Foley-style waveform is a prior game file, no live field recording or subjective audio certification.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-99-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-99-RECOVERY.json) · [`docs/STUDIO-SOUND-DESIGN.md`](../../docs/STUDIO-SOUND-DESIGN.md)

<a id="topico-100"></a>
## 100. Mixagem, voz e acessibilidade sonora

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Medir picos e loudness conforme perfil do projeto; verificar inteligibilidade e ausência de clipping em cenas densas.
- **Código/funções:** [`tools/mossrail_studio_mix.py`](../../tools/mossrail_studio_mix.py) · [`loudness`](../../tools/mossrail_studio_mix.py#L10), [`run`](../../tools/mossrail_studio_mix.py#L19), [`main`](../../tools/mossrail_studio_mix.py#L97)
- **Algoritmos/mecanismos:** Device-specific offline mix profiles, loudness and localized audio captions.
- **Testes:** [`tests/acceptance_studio_mix.py`](../../tests/acceptance_studio_mix.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-100-RECOVERY.json": {"campos_do_recibo": {"native_events": {"goal": 178, "step": 10, "interact": 19}, "caption_sources": [{"id": "guard", "key": "guard", "start_sample": 15200, "end_sample": 82160, "kind": "dialogue", "priority": 100, "direction": "center"}, {"id": "gate", "key": "gate", "start_sample": 15200, "end_sample": 32000, "kind": "sfx", "priority": 75, "direction": "right"}, {"id": "steps", "key": "steps", "start_sample": 8000, "end_sample": 13040, "kind": "sfx", "priority": 25, "direction": "left"}, {"id": "exit", "key": "exit", "start_sample": 142400, "end_sample": 156320, "kind": "sfx", "priority": 70, "direction": "right"}], "scope": "Offline device…
- **Limites:** Offline device profiles, actual FLITE English voice with bilingual captions. No intelligibility panel, measured level does not prove comprehension.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-100-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-100-RECOVERY.json) · [`docs/STUDIO-AUDIO-ACCESS.md`](../../docs/STUDIO-AUDIO-ACCESS.md)

<a id="topico-101"></a>
## 101. Cinematografia e cutscenes

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Renderizar animatic e sequência final; validar continuidade, sincronização e estado do jogo após pular cena.
- **Código/funções:** [`tools/mossrail_studio_cinema.py`](../../tools/mossrail_studio_cinema.py) · [`ff`](../../tools/mossrail_studio_cinema.py#L10), [`movie`](../../tools/mossrail_studio_cinema.py#L13), [`commit`](../../tools/mossrail_studio_cinema.py#L18)
- **Algoritmos/mecanismos:** Storyboard animatic and native Ronda Neon cinematic with safe skip commits.
- **Testes:** [`tests/acceptance_studio_cinema.py`](../../tests/acceptance_studio_cinema.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-101-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"duration_ms": 3750, "skip_rendered_frames": 0}}, "contagem_clausulas_declaradas": {"validated": 15}}
- **Limites:** Local standalone cinematic uses original generated sprites; state commit is a portable demo receipt, not injected into existing game saves.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-101-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-101-RECOVERY.json) · [`docs/STUDIO-CINEMA.md`](../../docs/STUDIO-CINEMA.md) · [`fixtures/studio-grade/cinema/ronda-storyboard-imagegen.png`](../../fixtures/studio-grade/cinema/ronda-storyboard-imagegen.png)

<a id="topico-102"></a>
## 102. Trailers e apresentação comercial

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Verificar que trailer representa gameplay real; testar codecs, proporções, áudio e legibilidade.
- **Código/funções:** [`tools/mossrail_studio_store_trailer.py`](../../tools/mossrail_studio_store_trailer.py) · [`run`](../../tools/mossrail_studio_store_trailer.py#L10), [`main`](../../tools/mossrail_studio_store_trailer.py#L73)
- **Algoritmos/mecanismos:** Truthful gameplay trailer with beat-aligned native captures and store presets.
- **Testes:** [`tests/acceptance_studio_store_trailer.py`](../../tests/acceptance_studio_store_trailer.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-102-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "native_frames": 120, "card_contrast_sample_pixels": 11600}}, "contagem_clausulas_declaradas": {"validated": 10}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-102-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-102-RECOVERY.json) · [`docs/STUDIO-STORE-TRAILER.md`](../../docs/STUDIO-STORE-TRAILER.md) · [`fixtures/studio-grade/trailer/title-imagegen.png`](../../fixtures/studio-grade/trailer/title-imagegen.png)

<a id="topico-103"></a>
## 103. Pipeline de assets em escala

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Importar lote grande, modificar um asset e verificar rebuild seletivo, referências estáveis e rastreabilidade.
- **Código/funções:** [`tools/mossrail_studio_asset_pipeline.py`](../../tools/mossrail_studio_asset_pipeline.py) · [`pipeline`](../../tools/mossrail_studio_asset_pipeline.py#L11)
- **Algoritmos/mecanismos:** Studio asset catalog with pinned recipes, offline search and approved export.
- **Testes:** [`tests/acceptance_studio_asset_pipeline.py`](../../tests/acceptance_studio_asset_pipeline.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-103-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"passed": true, "reconstructed_on_verified_original_base": true, "assets": 192, "warm_hits": 192, "stable_ids": 192, "unique_bundle_objects": 191, "approval_waits_for_new_source_pin": true}}, "contagem_clausulas_declaradas": {"validated": 13}}
- **Limites:** declared licenses, not independent rights verification
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-103-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-103-RECOVERY.json) · [`docs/STUDIO-ASSET-PIPELINE.md`](../../docs/STUDIO-ASSET-PIPELINE.md)

<a id="topico-104"></a>
## 104. Revisão artística e correção localizada

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Corrigir defeito localizado sem alterar regiões protegidas; guardar evidências antes/depois e revisão do agente.
- **Código/funções:** [`tools/mossrail_studio_local_review.py`](../../tools/mossrail_studio_local_review.py) · [`need`](../../tools/mossrail_studio_local_review.py#L18), [`png`](../../tools/mossrail_studio_local_review.py#L21), [`select`](../../tools/mossrail_studio_local_review.py#L24)
- **Algoritmos/mecanismos:** Review a native-size masked correction with independently protected pixels.
- **Testes:** [`tests/acceptance_studio_local_review.py`](../../tests/acceptance_studio_local_review.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-104-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "changed": 48, "immutable": 91641, "explicitly_protected": 9, "matches_original_rgba": true, "silhouette_changed": 0}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-104-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-104-RECOVERY.json) · [`docs/STUDIO-LOCAL-ART-REVIEW.md`](../../docs/STUDIO-LOCAL-ART-REVIEW.md) · [`fixtures/studio-grade/local-review/before.png`](../../fixtures/studio-grade/local-review/before.png) · [`fixtures/studio-grade/local-review/proposal.png`](../../fixtures/studio-grade/local-review/proposal.png)

<a id="topico-105"></a>
## 105. Consistência entre agentes e produção paralela

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Executar tarefas paralelas em cenas e assets compartilhados; detectar conflitos e restaurar alterações sem perder trabalho válido.
- **Código/funções:** [`tools/mossrail_studio_parallel.py`](../../tools/mossrail_studio_parallel.py) · [`Rejected`](../../tools/mossrail_studio_parallel.py#L18), [`check`](../../tools/mossrail_studio_parallel.py#L19), [`ident`](../../tools/mossrail_studio_parallel.py#L21)
- **Algoritmos/mecanismos:** Local transaction queue for parallel scene and content-addressed asset reviews.
- **Testes:** [`tests/acceptance_studio_parallel.py`](../../tests/acceptance_studio_parallel.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-105-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "parallel_workers": 2, "locks_at_peak": 4, "budget_at_peak": 2, "rollback_preserved_keeper": true, "native_frames": 3}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-105-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-105-RECOVERY.json) · [`docs/STUDIO-PARALLEL-PRODUCTION.md`](../../docs/STUDIO-PARALLEL-PRODUCTION.md)

<a id="topico-106"></a>
## 106. Playtesting avançado

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Reproduzir falhas por seed/input; comparar perfis; distinguir métricas de diversão de avaliações subjetivas.
- **Código/funções:** [`tools/mossrail_studio_playtest.py`](../../tools/mossrail_studio_playtest.py) · [`need`](../../tools/mossrail_studio_playtest.py#L18), [`native`](../../tools/mossrail_studio_playtest.py#L20), [`shape`](../../tools/mossrail_studio_playtest.py#L29)
- **Algoritmos/mecanismos:** Offline rule bots, seeded exploration, and bounded search in the native runtime.
- **Testes:** [`tests/acceptance_studio_playtest.py`](../../tests/acceptance_studio_playtest.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-106-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "native_trials": 11, "search_success": 5, "search_total": 6, "rule_goal_tick": 178, "adversarial_blocked_ticks": 32, "human_sessions": 0}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-106-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-106-RECOVERY.json) · [`docs/STUDIO-ADVANCED-PLAYTEST.md`](../../docs/STUDIO-ADVANCED-PLAYTEST.md)

<a id="topico-107"></a>
## 107. QA multidisciplinar

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Executar suíte em builds reais; impedir aprovação com falhas críticas abertas e registrar exceções.
- **Código/funções:** [`tools/mossrail_studio_qa.py`](../../tools/mossrail_studio_qa.py) · [`need`](../../tools/mossrail_studio_qa.py#L30), [`pinned`](../../tools/mossrail_studio_qa.py#L32), [`replay_path`](../../tools/mossrail_studio_qa.py#L34)
- **Algoritmos/mecanismos:** Run the Studio QA matrix on a pinned local build, then triage release blockers.
- **Testes:** [`tests/acceptance_studio_qa.py`](../../tests/acceptance_studio_qa.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-107-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "passed_disciplines": 9, "native_soak_ticks": 2400, "critical_ignored_exception": true, "probed_exception_expiry": true}}, "contagem_clausulas_declaradas": {"validated": 13}}
- **Limites:** A integração com CI não é certificação de todos os builds/plataformas.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-107-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-107-RECOVERY.json) · [`docs/STUDIO-MULTIDISCIPLINARY-QA.md`](../../docs/STUDIO-MULTIDISCIPLINARY-QA.md)

<a id="topico-108"></a>
## 108. Performance de produção

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Medir p50/p95/p99 de frame time em hardware definido; validar limites do projeto e regressões.
- **Código/funções:** [`tools/mossrail_studio_perf.py`](../../tools/mossrail_studio_perf.py) · [`need`](../../tools/mossrail_studio_perf.py#L21), [`precise`](../../tools/mossrail_studio_perf.py#L23), [`digest`](../../tools/mossrail_studio_perf.py#L24)
- **Algoritmos/mecanismos:** Compare actual native build profiles and enforce declared resource budgets.
- **Testes:** [`tests/acceptance_studio_perf.py`](../../tests/acceptance_studio_perf.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-108-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "frames_per_build": 228, "p95_ns": 307567, "p99_ns": 2170485, "stress_p95_ns": 8287116, "reference_p95_ns": 999846, "same_scene_and_telemetry": true, "physical_gpu_measured": false, "pinned_cpu": 0}}, "contagem_clausulas_declaradas": {"validated": 9}}
- **Limites:** Medições do ambiente histórico não são limites garantidos de outros dispositivos.; Recibo registra physical_gpu_measured=false.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-108-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-108-RECOVERY.json) · [`docs/STUDIO-PRODUCTION-PERFORMANCE.md`](../../docs/STUDIO-PRODUCTION-PERFORMANCE.md)

<a id="topico-109"></a>
## 109. Manutenção, mods e conteúdo pós-lançamento

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Atualizar build anterior com saves e mods de referência; verificar integridade e recuperação após falha.
- **Código/funções:** [`tools/mossrail_studio_maintenance.py`](../../tools/mossrail_studio_maintenance.py) · [`need`](../../tools/mossrail_studio_maintenance.py#L23), [`exact`](../../tools/mossrail_studio_maintenance.py#L25), [`ident`](../../tools/mossrail_studio_maintenance.py#L26)
- **Algoritmos/mecanismos:** Local versioned content releases with declarative mods and atomic rollback.
- **Testes:** [`tests/acceptance_studio_maintenance.py`](../../tests/acceptance_studio_maintenance.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-109-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "bad_mod_and_dlc_rejected": true, "stage_recovered": true, "mod_preserved": true, "native_goal_tick": 178, "old_save_restored": true}}, "contagem_clausulas_declaradas": {"validated": 9}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-109-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-109-RECOVERY.json) · [`docs/STUDIO-POST-LAUNCH-MAINTENANCE.md`](../../docs/STUDIO-POST-LAUNCH-MAINTENANCE.md)

<a id="topico-110"></a>
## 110. Operação comercial e serviços online

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Simular indisponibilidade, reconexão, restauração e rollback de release; validar permissões e dados sensíveis.
- **Código/funções:** [`tools/mossrail_studio_online.py`](../../tools/mossrail_studio_online.py) · [`Denied`](../../tools/mossrail_studio_online.py#L26), [`watch`](../../tools/mossrail_studio_online.py#L28), [`ident`](../../tools/mossrail_studio_online.py#L30)
- **Algoritmos/mecanismos:** Private dedicated operations worker with inherited socket, scoped roles and local recovery.
- **Testes:** [`tests/acceptance_studio_online.py`](../../tests/acceptance_studio_online.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-110-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "worker_killed_and_reconnected": true, "staged_rollout_percent": 25, "no_auth_material_in_backup": true, "consent_revoked_and_honored": true, "ticket_isolated": true, "real_store_submission": false}}, "contagem_clausulas_declaradas": {"validated": 12}}
- **Limites:** Transporte local AF_UNIX e rollback demonstrados; sem submissão real a loja/serviço de produção.; Recibo registra real_store_submission=false.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-110-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-110-RECOVERY.json) · [`docs/STUDIO-ONLINE-OPERATIONS.md`](../../docs/STUDIO-ONLINE-OPERATIONS.md)

<a id="topico-111"></a>
## 111. Ecossistema e ferramentas externas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Instalar extensão em projeto limpo, executar sem GUI e verificar que falhas do plugin não corrompem o projeto.
- **Código/funções:** [`tools/mossrail_studio_extension.py`](../../tools/mossrail_studio_extension.py) · [`need`](../../tools/mossrail_studio_extension.py#L25), [`exact`](../../tools/mossrail_studio_extension.py#L27), [`word`](../../tools/mossrail_studio_extension.py#L28)
- **Algoritmos/mecanismos:** Versioned declarative extensions with verified offline import adapters.
- **Testes:** [`tests/acceptance_studio_extension.py`](../../tests/acceptance_studio_extension.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-111-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "imported_triangles": 32, "audio_24khz_mono": true, "generated_image_unmodified": true, "plugin_failure_git_clean": true, "artifact_pinned_after_failed_reinstall": true, "git_mutates_no_tracked_files": true}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-111-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-111-RECOVERY.json) · [`docs/STUDIO-ECOSYSTEM-EXTENSIONS.md`](../../docs/STUDIO-ECOSYSTEM-EXTENSIONS.md)

<a id="topico-112"></a>
## 112. Produção e governança de estúdio

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Gerar relatório verificável de requisitos com links para código, testes e artefatos; não contar stubs como entregas.
- **Código/funções:** [`tools/mossrail_studio_governance.py`](../../tools/mossrail_studio_governance.py) · [`need`](../../tools/mossrail_studio_governance.py#L15), [`shape`](../../tools/mossrail_studio_governance.py#L17), [`ident`](../../tools/mossrail_studio_governance.py#L18)
- **Algoritmos/mecanismos:** Trace a bounded Studio release scope to pinned, non-stub evidence.
- **Testes:** [`tests/acceptance_studio_governance.py`](../../tests/acceptance_studio_governance.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-112-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "accepted_scoped_claims": 8, "pending": 1, "pinned_links": 24, "stub_rejected": true, "unsupported_claim_rejected": true, "unapproved_scope_change_rejected": true}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** 1
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-112-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-112-RECOVERY.json) · [`docs/STUDIO-PRODUCTION-GOVERNANCE.md`](../../docs/STUDIO-PRODUCTION-GOVERNANCE.md)

<a id="topico-113"></a>
## 113. Validação comparativa e certificação Studio Grade

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Comparar projetos equivalentes com mesmas restrições e registrar metodologia, resultados brutos e limitações.
- **Código/funções:** [`tools/mossrail_studio_certification.py`](../../tools/mossrail_studio_certification.py) · [`need`](../../tools/mossrail_studio_certification.py#L19), [`zip_result`](../../tools/mossrail_studio_certification.py#L21), [`copy_image`](../../tools/mossrail_studio_certification.py#L26)
- **Algoritmos/mecanismos:** Paired native project benchmarks and an optional blinded review packet.
- **Testes:** [`tests/acceptance_studio_certification.py`](../../tests/acceptance_studio_certification.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-113-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "paired_projects": 2, "native_replays": 8, "blind_art_cards": 4, "same_native_telemetry": true, "same_last_frame_pixels": true, "human_ratings_collected": false, "spent_tokens_measured": false, "external_certification": false}}, "contagem_clausulas_declaradas": {"validated": 11}}
- **Limites:** Comparação de dois projetos e revisão cega sem notas humanas, custo completo ou certificação externa.; Recibo registra human_ratings_collected=false.; Recibo registra spent_tokens_measured=false.; Recibo registra external_certification=false.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-113-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-113-RECOVERY.json) · [`docs/STUDIO-CONTROLLED-CERTIFICATION.md`](../../docs/STUDIO-CONTROLLED-CERTIFICATION.md)

<a id="topico-114"></a>
## 114. Arquitetura do Creative Studio

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Editar o mesmo documento por CLI e GUI e comparar estado serializado e render.
- **Código/funções:** [`tools/creative-studio/cli.cjs`](../../tools/creative-studio/cli.cjs) · [`tools/creative-studio/core.js`](../../tools/creative-studio/core.js) · [`tools/creative-studio/workbench.js`](../../tools/creative-studio/workbench.js) · [`tools/creative-studio/reference-controls.js`](../../tools/creative-studio/reference-controls.js) · [`canonical`](../../tools/creative-studio/core.js#L13), [`plane3d`](../../tools/creative-studio/core.js#L20), [`nodeShape`](../../tools/creative-studio/core.js#L22), [`selectNode`](../../tools/creative-studio/workbench.js#L15), [`const`](../../tools/creative-studio/workbench.js#L16), [`projection`](../../tools/creative-studio/workbench.js#L23), [`treeFilter`](../../tools/creative-studio/reference-controls.js#L6), [`assetFilterNow`](../../tools/creative-studio/reference-controls.js#L10), [`const`](../../tools/creative-studio/reference-controls.js#L22)
- **Algoritmos/mecanismos:** Documento canônico com mutações transacionais, serialização e renderização partilhados.
- **Testes:** [`tests/acceptance_creative_core.cjs`](../../tests/acceptance_creative_core.cjs) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-114-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "invalid_batch_atomic": true, "undo_redo_snapshot": true}}, "contagem_clausulas_declaradas": {"validated": 7}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-114-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-114-RECOVERY.json) · [`docs/CREATIVE-CORE-ARCHITECTURE.md`](../../docs/CREATIVE-CORE-ARCHITECTURE.md)

<a id="topico-115"></a>
## 115. Editor unificado

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Executar fluxos completos em cada workspace e verificar interação, acessibilidade e fidelidade visual.
- **Código/funções:** [`tools/creative-studio/workbench.html`](../../tools/creative-studio/workbench.html) · [`tools/creative-studio/core.js`](../../tools/creative-studio/core.js) · [`tools/creative-studio/workbench.js`](../../tools/creative-studio/workbench.js) · [`tools/creative-studio/reference-controls.js`](../../tools/creative-studio/reference-controls.js) · [`core.js`](../../tools/creative-studio/workbench.html#L60), [`canonical`](../../tools/creative-studio/core.js#L13), [`plane3d`](../../tools/creative-studio/core.js#L20), [`nodeShape`](../../tools/creative-studio/core.js#L22), [`selectNode`](../../tools/creative-studio/workbench.js#L15), [`const`](../../tools/creative-studio/workbench.js#L16), [`projection`](../../tools/creative-studio/workbench.js#L23), [`treeFilter`](../../tools/creative-studio/reference-controls.js#L6), [`assetFilterNow`](../../tools/creative-studio/reference-controls.js#L10)
- **Algoritmos/mecanismos:** Estado local do documento, seleção hierárquica, câmera/gizmo e timeline de revisões; edição e renderização por controladores explícitos.
- **Testes:** [`tests/acceptance_creative_editor.cjs`](../../tests/acceptance_creative_editor.cjs) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-115-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "independent_documents": 2, "detached_window_synced": true, "physical_monitors_tested": false, "focus_enabled": true, "disabled_and_hover_verified": true, "scene_gizmo_moved": true, "timeline_restored": true, "captured_errors": 0}}, "contagem_clausulas_declaradas": {"validated": 7}}
- **Limites:** O teste depende de uma referência privada e não pode ser repetido integralmente pela árvore pública.; Recibo registra physical_monitors_tested=false.; Um ou mais arquivos vinculados estão ausentes nesta edição; veja o inventário de links.; Referências privadas e arquivos fechados de evidência (.zip) não são distribuídos nesta edição.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-115-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-115-RECOVERY.json) · [`docs/CREATIVE-UNIFIED-EDITOR.md`](../../docs/CREATIVE-UNIFIED-EDITOR.md) · `fixtures/studio-grade/unified-editor/user-reference.png` (ausente) · [`tools/creative-studio/reference-forest.png`](../../tools/creative-studio/reference-forest.png)

<a id="topico-116"></a>
## 116. Canvas raster e camadas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar composição com fixtures analíticas, preservar camadas ao salvar e reabrir.
- **Código/funções:** [`tools/mossrail_creative_raster.py`](../../tools/mossrail_creative_raster.py) · [`need`](../../tools/mossrail_creative_raster.py#L21), [`exact`](../../tools/mossrail_creative_raster.py#L23), [`measure`](../../tools/mossrail_creative_raster.py#L24)
- **Algoritmos/mecanismos:** Sparse copy-on-write linear raster layers with bounded local persistence.
- **Testes:** [`tests/acceptance_creative_raster.py`](../../tests/acceptance_creative_raster.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-116-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "porter_duff_and_blend_math_verified": true, "mask_clip_alpha_lock_adjust_reference": true, "moss_canvas_preview_bridge": true}}, "contagem_clausulas_declaradas": {"validated": 7}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-116-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-116-RECOVERY.json) · [`docs/CREATIVE-SPARSE-RASTER.md`](../../docs/CREATIVE-SPARSE-RASTER.md)

<a id="topico-117"></a>
## 117. Motor de pincéis MossBrush

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Reproduzir traços gravados, medir latência e verificar limites de memória em telas grandes.
- **Código/funções:** [`tools/mossrail_creative_brush.py`](../../tools/mossrail_creative_brush.py) · [`need`](../../tools/mossrail_creative_brush.py#L20), [`ints`](../../tools/mossrail_creative_brush.py#L22), [`exact`](../../tools/mossrail_creative_brush.py#L23)
- **Algoritmos/mecanismos:** MossBrush: reproducible pressure/tilt replay on a bounded sparse raster.
- **Testes:** [`tests/acceptance_creative_brush.py`](../../tests/acceptance_creative_brush.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-117-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "presets": 5, "deterministic_replay": true, "sparse_tile_bytes": 36864, "max_p99_dab_ns": 2541973, "resident_budget_rejection": true, "eraser_lowered_alpha": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-117-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-117-RECOVERY.json) · [`docs/CREATIVE-MOSSBRUSH.md`](../../docs/CREATIVE-MOSSBRUSH.md)

<a id="topico-118"></a>
## 118. Pixel art MossPixel

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Validar cada pixel de fixtures e impedir alterações fora da seleção.
- **Código/funções:** [`tools/mossrail_creative_pixel.py`](../../tools/mossrail_creative_pixel.py) · [`need`](../../tools/mossrail_creative_pixel.py#L16), [`integer`](../../tools/mossrail_creative_pixel.py#L18), [`shape`](../../tools/mossrail_creative_pixel.py#L19)
- **Algoritmos/mecanismos:** Integer-grid pixel tools with selection-safe writes and exact audit receipts.
- **Testes:** [`tests/acceptance_creative_pixel.py`](../../tests/acceptance_creative_pixel.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-118-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "fixture_operators": 11, "protected_pixels": 6, "all_analytical_pixels_matched": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-118-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-118-RECOVERY.json) · [`docs/CREATIVE-MOSSPIXEL.md`](../../docs/CREATIVE-MOSSPIXEL.md)

<a id="topico-119"></a>
## 119. Paletas MossColor

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Verificar round-trip de índices, tolerância de cor e ausência de cores proibidas.
- **Código/funções:** [`tools/mossrail_creative_color.py`](../../tools/mossrail_creative_color.py) · [`need`](../../tools/mossrail_creative_color.py#L11), [`exact`](../../tools/mossrail_creative_color.py#L13), [`integer`](../../tools/mossrail_creative_color.py#L14)
- **Algoritmos/mecanismos:** MossColor: bounded indexed PNGs, perceptual palette quantization and profiles.
- **Testes:** [`tests/acceptance_creative_color.py`](../../tests/acceptance_creative_color.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-119-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "png_index_roundtrip": true, "icc_transform": true, "gamut_clip_reported": true, "contrast_black_white": 21, "forbidden_colors_emitted": 0, "locked_slots_preserved": true, "alpha_index_zero_preserved": true}}, "contagem_clausulas_declaradas": {"validated": 5}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-119-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-119-RECOVERY.json) · [`docs/CREATIVE-MOSSCOLOR.md`](../../docs/CREATIVE-MOSSCOLOR.md)

<a id="topico-120"></a>
## 120. Seleções e transformações

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testar bordas, alpha, reversibilidade e preservação de pixels fora da região.
- **Código/funções:** [`tools/mossrail_creative_selection.py`](../../tools/mossrail_creative_selection.py) · [`need`](../../tools/mossrail_creative_selection.py#L11), [`num`](../../tools/mossrail_creative_selection.py#L13), [`integer`](../../tools/mossrail_creative_selection.py#L14)
- **Algoritmos/mecanismos:** MossSelection: soft selections and inverse resampled edits with byte protection.
- **Testes:** [`tests/acceptance_creative_selection.py`](../../tests/acceptance_creative_selection.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-120-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "analytical_kernels": 5, "rotation_90_inverse_byte_exact": true, "protected_pixels": 9, "soft_destination_pixels": 70, "perspective_warp_liquify_sampled": true, "no_hidden_rgb_bleed": true}}, "contagem_clausulas_declaradas": {"validated": 6}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-120-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-120-RECOVERY.json) · [`docs/CREATIVE-MOSSSELECTION.md`](../../docs/CREATIVE-MOSSSELECTION.md)

<a id="topico-121"></a>
## 121. Pintura e filtros MossPaint

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar kernels com resultados de referência e preservar fonte editável.
- **Código/funções:** [`tools/mossrail_creative_paint.py`](../../tools/mossrail_creative_paint.py) · [`need`](../../tools/mossrail_creative_paint.py#L12), [`shape`](../../tools/mossrail_creative_paint.py#L14), [`num`](../../tools/mossrail_creative_paint.py#L15)
- **Algoritmos/mecanismos:** MossPaint: non-destructive linear filters, localized repair and HDR soft proof.
- **Testes:** [`tests/acceptance_creative_paint.py`](../../tests/acceptance_creative_paint.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-121-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "reference_kernel_matched": true, "source_byte_identical": true, "protected_pixels": 24, "layers_in_editable_stack": 9, "local_patch_verified": true, "hdr_peak": 20.566370400348337, "soft_proof_alpha_preserved": true}}, "contagem_clausulas_declaradas": {"validated": 5}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-121-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-121-RECOVERY.json) · [`docs/CREATIVE-MOSSPAINT.md`](../../docs/CREATIVE-MOSSPAINT.md)

<a id="topico-122"></a>
## 122. Arte vetorial MossVector

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Validar curvas, winding, interseções e exportação; usar vetor como ferramenta técnica, não substituto improvisado de arte gerada.
- **Código/funções:** [`tools/mossrail_creative_vector.py`](../../tools/mossrail_creative_vector.py) · [`need`](../../tools/mossrail_creative_vector.py#L14), [`shape`](../../tools/mossrail_creative_vector.py#L16), [`ident`](../../tools/mossrail_creative_vector.py#L17)
- **Algoritmos/mecanismos:** MossVector: audited technical paths, GEOS topology and restricted SVG interchange.
- **Testes:** [`tests/acceptance_creative_vector.py`](../../tests/acceptance_creative_vector.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-122-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "bezier_segments": 16, "self_intersection_faces": 2, "winding_hole_exact": true, "intersection_area": 176.0, "antialiased_pixels": 2101, "text_glyphs": 7, "bezier_handle_edited": true, "svg_roundtrip_same_preview": true}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-122-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-122-RECOVERY.json) · [`docs/CREATIVE-MOSSVECTOR.md`](../../docs/CREATIVE-MOSSVECTOR.md)

<a id="topico-123"></a>
## 123. Animação raster 2D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Exportar animação com tempos corretos e verificar continuidade e frames compartilhados.
- **Código/funções:** [`tools/mossrail_creative_animation.py`](../../tools/mossrail_creative_animation.py) · [`need`](../../tools/mossrail_creative_animation.py#L12), [`keys`](../../tools/mossrail_creative_animation.py#L14), [`integer`](../../tools/mossrail_creative_animation.py#L15)
- **Algoritmos/mecanismos:** Raster animation with linked generated cels and a millisecond timeline.
- **Testes:** [`tests/acceptance_creative_animation.py`](../../tests/acceptance_creative_animation.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-123-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "frames": 8, "linked_cels": 4, "duration_ms": 740, "audio_cues_sample_exact": 4, "gif_apng_times_honored": true, "spritesheet_frames_exact": true, "verified_workbench_playback": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-123-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-123-RECOVERY.json) · [`docs/CREATIVE-RASTER-ANIMATION.md`](../../docs/CREATIVE-RASTER-ANIMATION.md) · [`docs/evidence/studio-123-animation/spritesheet.png`](../../docs/evidence/studio-123-animation/spritesheet.png)

<a id="topico-124"></a>
## 124. Tilesets MossTile

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Validar todas as combinações de vizinhança, seams e alinhamento de colisões.
- **Código/funções:** [`tools/mossrail_creative_tile.py`](../../tools/mossrail_creative_tile.py) · [`need`](../../tools/mossrail_creative_tile.py#L14), [`shape`](../../tools/mossrail_creative_tile.py#L16), [`integer`](../../tools/mossrail_creative_tile.py#L17)
- **Algoritmos/mecanismos:** MossTile: one projected editing plane for Wang tiles, navigation and occlusion.
- **Testes:** [`tests/acceptance_creative_tile.py`](../../tests/acceptance_creative_tile.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-124-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "original_seam_pairs": 128, "collision_projection_matches": true, "single_plane_map_and_atlas_edits": true, "navigation_closed_after_edit": true, "animated_atlas_and_depth_occlusion": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-124-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-124-RECOVERY.json) · [`docs/CREATIVE-MOSSTILE.md`](../../docs/CREATIVE-MOSSTILE.md)

<a id="topico-125"></a>
## 125. Rigging 2D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Medir deformação, deslizamento de pés, continuidade e exportação para runtime.
- **Código/funções:** [`tools/mossrail_creative_rig2d.py`](../../tools/mossrail_creative_rig2d.py) · [`need`](../../tools/mossrail_creative_rig2d.py#L9), [`keys`](../../tools/mossrail_creative_rig2d.py#L11), [`num`](../../tools/mossrail_creative_rig2d.py#L12)
- **Algoritmos/mecanismos:** Rig authoring and side-by-side FK/IK audit through Mossrail native runtime.
- **Testes:** [`tests/acceptance_creative_rig2d.py`](../../tests/acceptance_creative_rig2d.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-125-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "sample_count": 12, "native_package_replayed": true, "fk_sliding_px": 6.050000000000011, "ik_sliding_px": 2.842170943040401e-14, "mesh_max_step": 3.87726721826455, "direction_png_pair_exact": true, "pose_sprite_swap": true}}, "contagem_clausulas_declaradas": {"validated": 1}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-125-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-125-RECOVERY.json) · [`docs/CREATIVE-RIG2D.md`](../../docs/CREATIVE-RIG2D.md)

<a id="topico-126"></a>
## 126. Atlas e spritesheets

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Reconstruir sprites originais sem bleeding e comparar hashes em builds repetidos.
- **Código/funções:** [`tools/mossrail_creative_atlas.py`](../../tools/mossrail_creative_atlas.py) · [`need`](../../tools/mossrail_creative_atlas.py#L12), [`exact`](../../tools/mossrail_creative_atlas.py#L14), [`n`](../../tools/mossrail_creative_atlas.py#L15)
- **Algoritmos/mecanismos:** Deterministic MaxRects/skyline packing with reversible native crops.
- **Testes:** [`tests/acceptance_creative_atlas.py`](../../tests/acceptance_creative_atlas.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-126-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "automatic_slices": 2, "manual_slices": 2, "deterministic_rebuild": true, "recovered_hidden_rgb": true, "edge_extrusion_exact": true}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-126-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-126-RECOVERY.json) · [`docs/CREATIVE-ATLAS-PACKING.md`](../../docs/CREATIVE-ATLAS-PACKING.md)

<a id="topico-127"></a>
## 127. Modelagem MossMesh

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Verificar manifold, orientação, degenerações, UVs e invariantes após operações.
- **Código/funções:** [`tools/mossrail_creative_mesh.py`](../../tools/mossrail_creative_mesh.py) · [`need`](../../tools/mossrail_creative_mesh.py#L14), [`shape`](../../tools/mossrail_creative_mesh.py#L16), [`n`](../../tools/mossrail_creative_mesh.py#L17)
- **Algoritmos/mecanismos:** MossMesh: bounded mesh edits with independent half-edge and UV receipts.
- **Testes:** [`tests/acceptance_creative_mesh.py`](../../tests/acceptance_creative_mesh.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-127-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "operation_cases": 11, "closed_manifold_cases": 10, "uv_and_winding_preserved": true, "subdivision_faces": 24, "native_triangle_import": 12, "tested_open_boundaries": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-127-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-127-RECOVERY.json) · [`docs/CREATIVE-MOSSMESH.md`](../../docs/CREATIVE-MOSSMESH.md)

<a id="topico-128"></a>
## 128. Modificadores não destrutivos

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar avaliação incremental e completa e validar dependências sem ciclos.
- **Código/funções:** [`tools/mossrail_creative_modifiers.py`](../../tools/mossrail_creative_modifiers.py) · [`need`](../../tools/mossrail_creative_modifiers.py#L10), [`ident`](../../tools/mossrail_creative_modifiers.py#L12), [`shape`](../../tools/mossrail_creative_modifiers.py#L13)
- **Algoritmos/mecanismos:** Validated non-destructive modifier DAG with incremental evaluation and baking.
- **Testes:** [`tests/acceptance_creative_modifiers.py`](../../tests/acceptance_creative_modifiers.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-128-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "modifiers_tested": 10, "cold_and_incremental_identical": true, "bake_matches_unapplied": true, "cycle_rejected": true, "tris_before_decimate": 1728, "tris_after_decimate": 1382}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-128-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-128-RECOVERY.json) · [`docs/CREATIVE-MESH-MODIFIERS.md`](../../docs/CREATIVE-MESH-MODIFIERS.md)

<a id="topico-129"></a>
## 129. Booleanas e geometria robusta

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testar superfícies coplanares, objetos quase coincidentes e entradas degeneradas.
- **Código/funções:** [`tools/mossrail_creative_csg.py`](../../tools/mossrail_creative_csg.py) · [`need`](../../tools/mossrail_creative_csg.py#L11), [`num`](../../tools/mossrail_creative_csg.py#L13), [`ints`](../../tools/mossrail_creative_csg.py#L14)
- **Algoritmos/mecanismos:** Robust geometry checks, BVH intersection candidates, CSG and repair.
- **Testes:** [`tests/acceptance_creative_csg.py`](../../tests/acceptance_creative_csg.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-129-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "degenerate_refused": true, "coplanar_and_crossing_detected": true, "bvh_candidates": 3, "all_pair_count": 120, "weld_and_hole_fill": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-129-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-129-RECOVERY.json) · [`docs/CREATIVE-PRECISE-GEOMETRY.md`](../../docs/CREATIVE-PRECISE-GEOMETRY.md)

<a id="topico-130"></a>
## 130. Escultura MossSculpt

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Esculpir malha densa, medir memória e latência e preservar regiões mascaradas.
- **Código/funções:** [`tools/mossrail_creative_sculpt.py`](../../tools/mossrail_creative_sculpt.py) · [`need`](../../tools/mossrail_creative_sculpt.py#L13), [`shape`](../../tools/mossrail_creative_sculpt.py#L15), [`n`](../../tools/mossrail_creative_sculpt.py#L16)
- **Algoritmos/mecanismos:** MossSculpt: measured local deformation, sparse undo and mesh refinement.
- **Testes:** [`tests/acceptance_creative_sculpt.py`](../../tests/acceptance_creative_sculpt.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-130-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "triangles": 14912, "protected_vertices": 3393, "brushes": 8, "localized_undo_exact": true, "dynamic_splits": 32, "voxel_copy_closed": true, "latency_p95_stroke_ns": 6535275, "mesh_arrays_bytes": 357936, "process_peak_rss_bytes": 68468736}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-130-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-130-RECOVERY.json) · [`docs/CREATIVE-MOSSSCULPT.md`](../../docs/CREATIVE-MOSSSCULPT.md)

<a id="topico-131"></a>
## 131. Retopologia e simplificação

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Medir erro geométrico, silhueta, qualidade de triângulos e deformação em poses.
- **Código/funções:** [`tools/mossrail_creative_retopology.py`](../../tools/mossrail_creative_retopology.py) · [`need`](../../tools/mossrail_creative_retopology.py#L11), [`shape`](../../tools/mossrail_creative_retopology.py#L13), [`num`](../../tools/mossrail_creative_retopology.py#L14)
- **Algoritmos/mecanismos:** MossRetopo: guided edge-constrained quadrics and projected mesh diagnostics.
- **Testes:** [`tests/acceptance_creative_retopology.py`](../../tests/acceptance_creative_retopology.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-131-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "source_triangles": 528, "guide_loop_preserved": true, "sampled_max_deviation": 0.04589044960379163, "worst_silhouette_iou": 0.9513564078578111, "pose_p95_error": 0.004187597798727642, "projected_refinement_splits": 36}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-131-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-131-RECOVERY.json) · [`docs/CREATIVE-RETOPOLOGY.md`](../../docs/CREATIVE-RETOPOLOGY.md)

<a id="topico-132"></a>
## 132. MossUV

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Medir distorção e ocupação; garantir ausência de overlaps não autorizados.
- **Código/funções:** [`tools/mossrail_creative_uv.py`](../../tools/mossrail_creative_uv.py) · [`need`](../../tools/mossrail_creative_uv.py#L11), [`keys`](../../tools/mossrail_creative_uv.py#L13), [`n`](../../tools/mossrail_creative_uv.py#L14)
- **Algoritmos/mecanismos:** MossUV: seam-cut LSCM islands, UDIM packing and exact overlap tests.
- **Testes:** [`tests/acceptance_creative_uv.py`](../../tests/acceptance_creative_uv.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-132-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "channels": 2, "lscm_udims": 2, "lscm_occupancy": 0.371337890625, "p95_anisotropy": 1.0000000000000009, "target_density": 39, "unauthorized_in_generated": 0, "unauthorized_in_negative_audit": 2, "uv_budget_rejected": true}}, "contagem_clausulas_declaradas": {"validated": 1}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-132-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-132-RECOVERY.json) · [`docs/CREATIVE-MOSSUV.md`](../../docs/CREATIVE-MOSSUV.md)

<a id="topico-133"></a>
## 133. MossTexture

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Renderizar material sob iluminação variada e validar continuidade nas costuras.
- **Código/funções:** [`tools/mossrail_creative_texture.py`](../../tools/mossrail_creative_texture.py) · [`need`](../../tools/mossrail_creative_texture.py#L13), [`shape`](../../tools/mossrail_creative_texture.py#L15), [`n`](../../tools/mossrail_creative_texture.py#L16)
- **Algoritmos/mecanismos:** MossTexture: world-space paint, UV seam witnesses and linear PBR previews.
- **Testes:** [`tests/acceptance_creative_texture.py`](../../tests/acceptance_creative_texture.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-133-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "pbr_texture_channels": 6, "mip_levels": 3, "light_profiles": 2, "paired_seam_samples": 8, "seam_albedo_max_delta": 0.0, "generated_texture_preserved": true, "curvature_stencil_applied": true}}, "contagem_clausulas_declaradas": {"validated": 1}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-133-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-133-RECOVERY.json) · [`docs/CREATIVE-MOSSTEXTURE.md`](../../docs/CREATIVE-MOSSTEXTURE.md)

<a id="topico-134"></a>
## 134. MossBake

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar mapas em malhas de referência e verificar artefatos de projeção.
- **Código/funções:** [`tools/mossrail_creative_bake.py`](../../tools/mossrail_creative_bake.py) · [`need`](../../tools/mossrail_creative_bake.py#L12), [`keys`](../../tools/mossrail_creative_bake.py#L14), [`num`](../../tools/mossrail_creative_bake.py#L15)
- **Algoritmos/mecanismos:** MossBake: deterministic cage rays for high-to-low material maps.
- **Testes:** [`tests/acceptance_creative_bake.py`](../../tests/acceptance_creative_bake.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-134-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified": true, "maps": 7, "projection_hits": 900, "intentional_bad_cage_misses": 900, "thickness_matches_0_7": true, "occluder_reduced_ao": true, "mirrored_uv_tangent_verified": true, "bvh_tests": 3600, "all_pair_test_bound": 64800}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-134-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-134-RECOVERY.json) · [`docs/CREATIVE-MOSSBAKE.md`](../../docs/CREATIVE-MOSSBAKE.md)

<a id="topico-135"></a>
## 135. MossRig

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testar poses extremas, pesos válidos, deformação e exportação sem perda.
- **Código/funções:** [`tools/mossrail_creative_rig3d.py`](../../tools/mossrail_creative_rig3d.py) · [`check`](../../tools/mossrail_creative_rig3d.py#L10), [`vec`](../../tools/mossrail_creative_rig3d.py#L13), [`axisq`](../../tools/mossrail_creative_rig3d.py#L17)
- **Algoritmos/mecanismos:** MossRig rigid-joint authoring, CPU skinning, and reusable JSON exchange.
- **Testes:** [`tests/acceptance_creative_rig3d.py`](../../tests/acceptance_creative_rig3d.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-135-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"limited_reach_residual": 1.4975005207899326, "native_linear_error": 0.0, "twist_radius_linear": 6.123233995736766e-17, "twist_radius_dq": 1.0000000000000002, "lossless_authoring_roundtrip": true, "retarget_and_brush": true}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** rigid CPU, own JSON exchange
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-135-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-135-RECOVERY.json) · [`docs/MOSS-RIG-3D.md`](../../docs/MOSS-RIG-3D.md)

<a id="topico-136"></a>
## 136. MossMotion 3D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar poses amostradas, contato dos pés e continuidade de loops.
- **Código/funções:** [`tools/mossrail_creative_motion3d.py`](../../tools/mossrail_creative_motion3d.py) · [`capture`](../../tools/mossrail_creative_motion3d.py#L12), [`curve`](../../tools/mossrail_creative_motion3d.py#L54), [`rest`](../../tools/mossrail_creative_motion3d.py#L65)
- **Algoritmos/mecanismos:** MossMotion: authorable curves, NLA and bounded motion-capture processing.
- **Testes:** [`tests/acceptance_creative_motion3d.py`](../../tests/acceptance_creative_motion3d.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-136-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"poses": 41, "stance_drift": 0.0, "loop_delta_error": 1.8041124150158794e-16, "graph_editor_chromium": true, "events": 2, "BVH_bones": 3, "nla_bezier_slerp": true, "retarget_morph_driver": true}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-136-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-136-RECOVERY.json) · [`docs/MOSS-MOTION-3D.md`](../../docs/MOSS-MOTION-3D.md)

<a id="topico-137"></a>
## 137. MossGeometry e MossGraph

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Reproduzir cenas por seed e detectar ciclos, tipos inválidos e explosão de recursos.
- **Código/funções:** [`tools/mossrail_creative_geometry.py`](../../tools/mossrail_creative_geometry.py) · [`canonical`](../../tools/mossrail_creative_geometry.py#L24), [`ident`](../../tools/mossrail_creative_geometry.py#L25), [`num`](../../tools/mossrail_creative_geometry.py#L26)
- **Algoritmos/mecanismos:** Procedural, typed and lazy MossGeometry evaluator, no script execution.
- **Testes:** [`tests/acceptance_creative_geometry.py`](../../tests/acceptance_creative_geometry.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-137-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"seed": 21, "vertices": 3129, "triangles": 3032, "volume_samples": 4913, "incremental_hits": 5, "cold_eval_count": 10, "rejections": 4}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-137-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-137-RECOVERY.json) · [`docs/MOSS-GEOMETRY.md`](../../docs/MOSS-GEOMETRY.md)

<a id="topico-138"></a>
## 138. MossVoxel

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Medir erro de superfície, memória e consistência de fronteiras entre chunks.
- **Código/funções:** [`tools/mossrail_creative_voxel.py`](../../tools/mossrail_creative_voxel.py) · [`Grid`](../../tools/mossrail_creative_voxel.py#L17), [`Sparse`](../../tools/mossrail_creative_voxel.py#L24), [`primitive`](../../tools/mossrail_creative_voxel.py#L49)
- **Algoritmos/mecanismos:** MossVoxel: signed grid resampling, closed mesh sampling and crack-free chunk extraction.
- **Testes:** [`tests/acceptance_creative_voxel.py`](../../tests/acceptance_creative_voxel.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-138-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"coarse_error": 0.02026568621284275, "fine_error": 0.005658183033035558, "dense_bytes": 143748, "sparse_bytes": 33288, "exact_boundary_points": 96, "closed_triangles": 5332, "mesh_roundtrip": true}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-138-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-138-RECOVERY.json) · [`docs/MOSS-VOXEL.md`](../../docs/MOSS-VOXEL.md)

<a id="topico-139"></a>
## 139. MossSim

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Testar conservação aproximada, estabilidade temporal, penetração e reprodutibilidade declarada.
- **Código/funções:** [`tools/mossrail_creative_sim.py`](../../tools/mossrail_creative_sim.py) · [`ieee`](../../tools/mossrail_creative_sim.py#L9), [`integer`](../../tools/mossrail_creative_sim.py#L11), [`volume`](../../tools/mossrail_creative_sim.py#L13)
- **Algoritmos/mecanismos:** MossSim bounded deterministic CPU XPBD and periodic 2D finite-volume solver.
- **Testes:** [`tests/acceptance_creative_sim.py`](../../tests/acceptance_creative_sim.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-139-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"frames": 48, "contacts": 667, "liquid_error": 1.5286407930887459e-16, "soft_volume_error": 0.004917165081604179, "edge_error": 0.0011150616157517557, "solid_penetration": 0, "fuel_consumed": 6.669056919648874, "cache_checksum_match": true, "rigid_shape_exact_to": 1e-08}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** A prova usa casos limitados de simulação e não implica estabilidade universal ou solver de produção.; CPU XPBD 3D; Eulerian periodic 2D media
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-139-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-139-RECOVERY.json) · [`docs/MOSS-SIM.md`](../../docs/MOSS-SIM.md)

<a id="topico-140"></a>
## 140. MossRender artístico

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Comparar cenas de referência e registrar qualidade, tempo, VRAM e backend.
- **Código/funções:** [`tools/mossrail_creative_render.py`](../../tools/mossrail_creative_render.py) · [`ident`](../../tools/mossrail_creative_render.py#L7), [`n`](../../tools/mossrail_creative_render.py#L8), [`integer`](../../tools/mossrail_creative_render.py#L10)
- **Algoritmos/mecanismos:** MossRender local offscreen profile launcher.
- **Testes:** [`tests/acceptance_creative_render.py`](../../tests/acceptance_creative_render.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-140-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"shadowed_ground_pixels": 214, "reference_silhouette_iou": 0.9827315541601256, "shadow_depth_normal_ids_exported": true, "camera_change_mean": 9.32586669921875, "denoised_difference": 24.26324462890625}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** Backend e fixture medidos não equivalem a paridade em todos os renderizadores.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-140-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-140-RECOVERY.json) · [`docs/MOSS-RENDER.md`](../../docs/MOSS-RENDER.md) · [`docs/evidence/studio-140-render/refine.png`](../../docs/evidence/studio-140-render/refine.png)

<a id="topico-141"></a>
## 141. Compositor e pós-produção

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Validar passes isolados, alpha e consistência de cor entre preview e exportação.
- **Código/funções:** [`tools/mossrail_creative_compositor.py`](../../tools/mossrail_creative_compositor.py) · [`scalar`](../../tools/mossrail_creative_compositor.py#L15), [`integer`](../../tools/mossrail_creative_compositor.py#L17), [`gamut`](../../tools/mossrail_creative_compositor.py#L19)
- **Algoritmos/mecanismos:** Moss compositing: pass-typed scene-linear graph, PNG sequences and video.
- **Testes:** [`tests/acceptance_creative_compositor.py`](../../tests/acceptance_creative_compositor.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-141-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"frames": 3, "isolated_passes": 8, "preview_png_identical": true, "video_roundtrip": true, "alpha_center": 0.625, "bloom_preserved_alpha": true, "mask_ids": 256}}, "contagem_clausulas_declaradas": {"validated": 1}}
- **Limites:** scene-linear CPU compositor
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-141-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-141-RECOVERY.json) · [`docs/MOSS-COMPOSITOR.md`](../../docs/MOSS-COMPOSITOR.md)

<a id="topico-142"></a>
## 142. Studio híbrido 2.5D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Validar ordenação, passagem sob coberturas, sombras e estabilidade de pixels em movimento.
- **Código/funções:** [`tools/mossrail_creative_hybrid.py`](../../tools/mossrail_creative_hybrid.py) · [`unit`](../../tools/mossrail_creative_hybrid.py#L8), [`scalar`](../../tools/mossrail_creative_hybrid.py#L11), [`integer`](../../tools/mossrail_creative_hybrid.py#L13)
- **Algoritmos/mecanismos:** Mossrail hybrid studio: native ortho pixel grid shared by image and 3D layers.
- **Testes:** [`tests/acceptance_creative_hybrid.py`](../../tests/acceptance_creative_hybrid.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-142-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"shadowed_receiver_pixels": 190, "pixel_snap": true, "depth_map_levels": 15}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-142-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-142-RECOVERY.json) · [`docs/MOSS-HYBRID-25D.md`](../../docs/MOSS-HYBRID-25D.md) · [`docs/evidence/studio-142-hybrid.png`](../../docs/evidence/studio-142-hybrid.png)

<a id="topico-143"></a>
## 143. Conversão entre 2D e 3D

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Comparar projeções com referências, pivôs e consistência temporal; não prometer reconstrução exata de imagem única.
- **Código/funções:** [`tools/mossrail_creative_convert.py`](../../tools/mossrail_creative_convert.py) · [`projected`](../../tools/mossrail_creative_convert.py#L12), [`mask`](../../tools/mossrail_creative_convert.py#L19), [`hull`](../../tools/mossrail_creative_convert.py#L23)
- **Algoritmos/mecanismos:** Orthographic sprite bake, silhouette extrusion and bounded visual hull.
- **Testes:** [`tests/acceptance_creative_convert.py`](../../tests/acceptance_creative_convert.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-143-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"directions": 8, "temporal_frames": 3, "palette_colors": 3, "hull_voxels": 528, "extruded_voxels": 920, "hidden_hole_ambiguity": true, "loop_pose_equal": true}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-143-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-143-RECOVERY.json) · [`docs/MOSS-CONVERT.md`](../../docs/MOSS-CONVERT.md)

<a id="topico-144"></a>
## 144. MossVision e revisão localizada

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Detectar defeitos inseridos em fixtures e demonstrar que reparos não alteram áreas protegidas.
- **Código/funções:** [`tools/mossrail_creative_vision.py`](../../tools/mossrail_creative_vision.py) · [`digest`](../../tools/mossrail_creative_vision.py#L13), [`jsonbytes`](../../tools/mossrail_creative_vision.py#L14), [`imhash`](../../tools/mossrail_creative_vision.py#L15)
- **Algoritmos/mecanismos:** MossVision raster, contextual, topology/UV and articulated pose review.
- **Testes:** [`tests/acceptance_creative_vision.py`](../../tests/acceptance_creative_vision.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-144-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"protected_changes_retained_zero": true, "unaltered_pixels": 91641, "changed_pixels": 48, "winding_conflicts": 3, "uv_overlaps": 1, "detected_contact_slip": 0.14, "history_tamper_refused": true, "context_pixels": 276480}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-144-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-144-RECOVERY.json) · [`docs/MOSS-VISION.md`](../../docs/MOSS-VISION.md)

<a id="topico-145"></a>
## 145. Integração com geração de imagens

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Demonstrar pipeline de imagem gerada até asset editável e runtime; bloquear substituição silenciosa por desenho improvisado.
- **Código/funções:** [`tools/mossrail_creative_image_bridge.py`](../../tools/mossrail_creative_image_bridge.py) · [`sha`](../../tools/mossrail_creative_image_bridge.py#L13), [`canonical`](../../tools/mossrail_creative_image_bridge.py#L14), [`key`](../../tools/mossrail_creative_image_bridge.py#L15)
- **Algoritmos/mecanismos:** Portable image-agent handoff, checked import, regional edit and segmentation.
- **Testes:** [`tests/acceptance_creative_image_bridge.py`](../../tests/acceptance_creative_image_bridge.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-145-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"accepted_asset_kinds": 7, "turnaround_views": 3, "outside_edit_changes_blocked": 403371, "originals_preserved": 8, "providers_called_this_run": 0, "tampered_png_refused": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Há evidência de importação e adulteração recusada, não de nova chamada a provedor neste teste.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-145-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-145-RECOVERY.json) · [`docs/MOSS-IMAGE-BRIDGE.md`](../../docs/MOSS-IMAGE-BRIDGE.md)

<a id="topico-146"></a>
## 146. Formatos nativos e interoperabilidade

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Round-trip com fixtures, relatório explícito de perdas e recuperação após interrupção.
- **Código/funções:** [`tools/mossrail_creative_document.py`](../../tools/mossrail_creative_document.py) · [`sha`](../../tools/mossrail_creative_document.py#L18), [`data`](../../tools/mossrail_creative_document.py#L19), [`atomic`](../../tools/mossrail_creative_document.py#L20)
- **Algoritmos/mecanismos:** Document CAS, migrations, atomic revisions and bounded interchange adapters.
- **Testes:** [`tests/acceptance_creative_document.py`](../../tests/acceptance_creative_document.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-146-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"native_sections": 7, "layers_roundtripped": 3, "migrated_from": 1, "single_writer_won": true, "corrupt_revision_refused": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-146-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-146-RECOVERY.json) · [`docs/MOSS-DOCUMENT.md`](../../docs/MOSS-DOCUMENT.md)

<a id="topico-147"></a>
## 147. API artística para agentes

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Criar e editar assets sem GUI, testar conflitos e rollback e verificar paridade com editor.
- **Código/funções:** [`tools/mossrail_creative_api.py`](../../tools/mossrail_creative_api.py) · [`err`](../../tools/mossrail_creative_api.py#L17), [`stable`](../../tools/mossrail_creative_api.py#L19), [`color`](../../tools/mossrail_creative_api.py#L21)
- **Algoritmos/mecanismos:** Headless agent SDK for creative edits, spatial queries and revision control.
- **Testes:** [`tests/acceptance_creative_api.py`](../../tests/acceptance_creative_api.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-147-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"stable_id_edits": 10, "workbench_rgba_parity": true, "atomic_failed_batch": true, "conflict": true, "dry_run_no_blobs": true}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-147-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-147-RECOVERY.json) · [`docs/MOSS-ART-API.md`](../../docs/MOSS-ART-API.md)

<a id="topico-148"></a>
## 148. Algoritmos e bibliotecas nativas

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Testes unitários, propriedades, fuzzing, benchmarks e revisão de licenças por biblioteca; evitar dependência obrigatória dos quatro editores.
- **Código/funções:** [`tools/mossrail_creative_native.py`](../../tools/mossrail_creative_native.py) · [`repair`](../../tools/mossrail_creative_native.py#L5)
- **Algoritmos/mecanismos:** Optional native runtime for exact pixel repair; NumPy is the portable fallback.
- **Testes:** [`tests/acceptance_creative_native.py`](../../tests/acceptance_creative_native.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-148-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"module_count": 20, "property_fuzz_cases": 160}}, "contagem_clausulas_declaradas": {"validated": 3}}
- **Limites:** software WebGL, CPU SIMD if available; no proprietary editor dependency or GPU parity claim for every tool
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-148-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-148-RECOVERY.json) · [`docs/MOSS-NATIVE-MODULES.md`](../../docs/MOSS-NATIVE-MODULES.md)

<a id="topico-149"></a>
## 149. Integração direta com jogos

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Modificar asset no Studio e observar atualização no jogo sem perder referências ou saves.
- **Código/funções:** [`tools/mossrail_creative_game_link.py`](../../tools/mossrail_creative_game_link.py) · [`project_read`](../../tools/mossrail_creative_game_link.py#L12), [`encode`](../../tools/mossrail_creative_game_link.py#L15), [`sync`](../../tools/mossrail_creative_game_link.py#L27)
- **Algoritmos/mecanismos:** Bake Studio layers to native game sprite IDs with content-pinned dependencies.
- **Testes:** [`tests/acceptance_creative_game_link.py`](../../tests/acceptance_creative_game_link.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-149-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"reload_tick": 8, "changed_screen_pixels": 40, "gameplay_telemetry_equal": true, "save_restored_at": 8, "collision_and_ids_stable": true, "binary_shader_not_reloaded": true}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-149-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-149-RECOVERY.json) · [`docs/MOSS-GAME-LINK.md`](../../docs/MOSS-GAME-LINK.md)

<a id="topico-150"></a>
## 150. Desempenho e documentos grandes

- **Status:** recorte com evidencia. Registro original: `complete`.
- **Escopo:** Medir tempo, RAM, VRAM e latência em documentos raster grandes, animações longas e malhas densas.
- **Código/funções:** [`tools/mossrail_creative_perf.py`](../../tools/mossrail_creative_perf.py) · [`LRU`](../../tools/mossrail_creative_perf.py#L9), [`q`](../../tools/mossrail_creative_perf.py#L21), [`run`](../../tools/mossrail_creative_perf.py#L23)
- **Algoritmos/mecanismos:** Bounded sparse document streaming with resumable parallel work receipts.
- **Testes:** [`tests/acceptance_creative_perf.py`](../../tests/acceptance_creative_perf.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-150-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"cancel_checkpoint_tiles": 384, "observed_peak_rss_bytes": 104591360}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-150-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-150-RECOVERY.json) · [`docs/MOSS-LARGE-PROFILES.md`](../../docs/MOSS-LARGE-PROFILES.md)

<a id="topico-151"></a>
## 151. Paridade com quatro referências

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Executar tarefas equivalentes em versões declaradas e publicar resultados sem afirmar paridade por contagem de botões.
- **Código/funções:** [`tools/mossrail_creative_ase.py`](../../tools/mossrail_creative_ase.py) · [`read`](../../tools/mossrail_creative_ase.py#L10), [`write`](../../tools/mossrail_creative_ase.py#L57)
- **Algoritmos/mecanismos:** Mossrail native ASE interchange profile: flat RGBA layers and linked cels.
- **Testes:** [`tests/acceptance_creative_parity.py`](../../tests/acceptance_creative_parity.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-151-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"externally_validated": 4}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Matriz de compatibilidade/testes selecionados não prova paridade com ferramentas externas.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-151-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-151-RECOVERY.json) · [`docs/MOSS-REFERENCE-PARITY.md`](../../docs/MOSS-REFERENCE-PARITY.md)

<a id="topico-152"></a>
## 152. Validação de produção Creative Studio

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Agente externo conclui cada projeto em ambiente limpo, exporta para jogo e registra intervenções, qualidade, tempo e falhas.
- **Código/funções:** [`tools/studio_production_gate.py`](../../tools/studio_production_gate.py) · [`need`](../../tools/studio_production_gate.py#L6), [`blob`](../../tools/studio_production_gate.py#L8), [`audit`](../../tools/studio_production_gate.py#L14)
- **Algoritmos/mecanismos:** Verify the six Studio production reference lanes and optionally rerun recipes.
- **Testes:** [`tools/studio_production_gate.py`](../../tools/studio_production_gate.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-152-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"verified_game_exports": 6, "replayed_here": true}}, "contagem_clausulas_declaradas": {"validated": 2}}
- **Limites:** Exportações das lanes verificadas não são provas de autoria independente para todo o pipeline amplo.; technical acceptance; no human rating, production-art parity or physical hardware claim
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-152-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-152-RECOVERY.json) · [`docs/MOSS-PRODUCTION-REFERENCES.md`](../../docs/MOSS-PRODUCTION-REFERENCES.md) · [`docs/evidence/studio-152-projects/procedural/seed110.png`](../../docs/evidence/studio-152-projects/procedural/seed110.png) · [`docs/evidence/studio-152-projects/textured-rig/courier-frame-20.png`](../../docs/evidence/studio-152-projects/textured-rig/courier-frame-20.png)

<a id="topico-153"></a>
## 153. Governança e entrega do Creative Studio

- **Status:** parcial com evidencia. Registro original: `complete`.
- **Escopo:** Nenhum requisito validado sem código real, teste reproduzível, API acessível, documentação e evidência visual quando pertinente.
- **Código/funções:** [`tools/studio_source_bundle.py`](../../tools/studio_source_bundle.py) · [`require`](../../tools/studio_source_bundle.py#L6), [`digest`](../../tools/studio_source_bundle.py#L8), [`sha`](../../tools/studio_source_bundle.py#L9)
- **Algoritmos/mecanismos:** Build or verify a portable Mossrail source delivery from three pinned layers.
- **Testes:** [`tools/studio_delivery_check.py`](../../tools/studio_delivery_check.py) Teste apontado no índice e resultado histórico no recibo; execução integral nesta edição não presumida.
- **Resultados:** {"docs/evidence/STUDIO-GRADE-153-RECOVERY.json": {"metricas_ou_flags_do_recibo": {"chapters_indexed": 78, "requirements_indexed": 593, "visual_reference_files": 18, "roadmap_phases": 10, "previous_chapters_validated": 77, "final_ledger_verified": false}}, "contagem_clausulas_declaradas": {"validated": 4}}
- **Limites:** Índice e gates são evidência de entrega auditada, não validação integral das 193 seções.
- **Recibos e documentação:** [`docs/evidence/STUDIO-GRADE-153-RECOVERY.json`](../../docs/evidence/STUDIO-GRADE-153-RECOVERY.json) · [`docs/MOSS-STUDIO-DELIVERY.md`](../../docs/MOSS-STUDIO-DELIVERY.md)

<a id="topico-154"></a>
## 154. Reconstrução de pixel art verdadeira

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_grid.py`](../../tools/mossrail_art_grid.py) · [`need`](../../tools/mossrail_art_grid.py#L8), [`sha`](../../tools/mossrail_art_grid.py#L10), [`png`](../../tools/mossrail_art_grid.py#L11)
- **Algoritmos/mecanismos:** Autocorrelação de bordas pré-multiplicadas e encaixe de fase; reconstrução da célula por cobertura e mediana.; Art Intelligence: bounded, evidence-based pixel-grid reconstruction.
- **Testes:** [`tests/acceptance_art_grid.py`](../../tests/acceptance_art_grid.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/154.json": {"metricas_ou_flags_do_recibo": {"jpeg_quality90_grid_recovered": 7, "ambiguous_cases_refused": 2, "native_rgba_exact": true, "workbench_core_rgba_exact": true, "original_preserved_and_stale_revision_refused": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/154.json`](../../docs/evidence/art-intelligence/154.json) · [`docs/MOSS-ART-GRID.md`](../../docs/MOSS-ART-GRID.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-155"></a>
## 155. Detecção de grades inconsistentes

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_grid_drift.py`](../../tools/mossrail_art_grid_drift.py) · [`i`](../../tools/mossrail_art_grid_drift.py#L8), [`distance`](../../tools/mossrail_art_grid_drift.py#L9), [`scan`](../../tools/mossrail_art_grid_drift.py#L12)
- **Algoritmos/mecanismos:** Resíduo de bordas e fase por janela para achar deslocamentos locais de grade.; Art Intelligence §155: locate off-lattice edge residuals and local drift.
- **Testes:** [`tests/acceptance_art_grid_drift.py`](../../tests/acceptance_art_grid_drift.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/155.json": {"metricas_ou_flags_do_recibo": {"clean_off_grid": 0, "valid_fixture_edges": 7592, "phase_shift_px": 1, "phase_violation_pixels": 760, "size_violation_pixels": 806, "detected_regions": 14}}}
- **Limites:** strong RGBA edges; phase windows are diagnostics
- **Recibos e documentação:** [`docs/evidence/art-intelligence/155.json`](../../docs/evidence/art-intelligence/155.json) · [`docs/MOSS-ART-GRID.md`](../../docs/MOSS-ART-GRID.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-156"></a>
## 156. Normalização da resolução nativa

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_native_resolution.py`](../../tools/mossrail_art_native_resolution.py) · [`dims`](../../tools/mossrail_art_native_resolution.py#L8), [`normalize`](../../tools/mossrail_art_native_resolution.py#L10), [`main`](../../tools/mossrail_art_native_resolution.py#L33)
- **Algoritmos/mecanismos:** Mapeamento de origem e pivôs; ampliação nearest-neighbor com escala inteira.; Art Intelligence §156: native pixels, exact integer preview and pivot.
- **Testes:** [`tests/acceptance_art_native_resolution.py`](../../tests/acceptance_art_native_resolution.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/156.json": {"metricas_ou_flags_do_recibo": {"nearest_preview_scale": 6, "exact_pixel_and_reconstructed_control": true, "off_grid_pivot_rejected": true, "original_revision_preserved": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/156.json`](../../docs/evidence/art-intelligence/156.json) · [`docs/MOSS-ART-GRID.md`](../../docs/MOSS-ART-GRID.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-157"></a>
## 157. Análise de clusters de pixels

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_clusters.py`](../../tools/mossrail_art_clusters.py) · [`cluster`](../../tools/mossrail_art_clusters.py#L9), [`read`](../../tools/mossrail_art_clusters.py#L53), [`main`](../../tools/mossrail_art_clusters.py#L58)
- **Algoritmos/mecanismos:** Componentes conexos 4/8, perímetro, buracos e contatos por cor.; §157: connected color components, contour segments and neighborhood graph.
- **Testes:** [`tests/acceptance_art_clusters.py`](../../tests/acceptance_art_clusters.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/157.json": {"metricas_ou_flags_do_recibo": {"ring_area_px": 16, "ring_perimeter_segments": 32, "ring_holes": 1, "clusters_connect4": 4, "clusters_connect8": 3, "shared_edges": 2}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/157.json`](../../docs/evidence/art-intelligence/157.json) · [`docs/MOSS-ART-CLUSTERS.md`](../../docs/MOSS-ART-CLUSTERS.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-158"></a>
## 158. Correção de pixels isolados

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_isolated.py`](../../tools/mossrail_art_isolated.py) · [`proposals`](../../tools/mossrail_art_isolated.py#L9), [`execute`](../../tools/mossrail_art_isolated.py#L40), [`main`](../../tools/mossrail_art_isolated.py#L51)
- **Algoritmos/mecanismos:** Detecção de outliers locais em cor e reparo por patch com máscara protegida.; §158: propose isolated-color repairs without changing protected details.
- **Testes:** [`tests/acceptance_art_isolated.py`](../../tests/acceptance_art_isolated.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/158.json": {"metricas_ou_flags_do_recibo": {"corrected_pixels": 1, "protected_pixels": 3, "dry_run_separate": true, "exact_rgba_undo": true, "source_unmodified": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/158.json`](../../docs/evidence/art-intelligence/158.json) · [`docs/MOSS-ART-CLUSTERS.md`](../../docs/MOSS-ART-CLUSTERS.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-159"></a>
## 159. Controle de antialiasing artístico

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_aa.py`](../../tools/mossrail_art_aa.py) · [`px`](../../tools/mossrail_art_aa.py#L8), [`analyze`](../../tools/mossrail_art_aa.py#L11), [`propose`](../../tools/mossrail_art_aa.py#L50)
- **Algoritmos/mecanismos:** Teste da largura e cores da rampa de antialias e patch reversível.; §159: approved pixel-art AA ramps, explicit manual edit gate.
- **Testes:** [`tests/acceptance_art_aa.py`](../../tests/acceptance_art_aa.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/159.json": {"metricas_ou_flags_do_recibo": {"no_aa_diagonal_clean": true, "approved_alpha_diagonal": true, "opaque_ramp_approved": true, "off_ramp_interior_cases_rejected": 2, "strict_profile_refused": true, "undo_exact": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/159.json`](../../docs/evidence/art-intelligence/159.json) · [`docs/MOSS-ART-CLUSTERS.md`](../../docs/MOSS-ART-CLUSTERS.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-160"></a>
## 160. Controle de dithering

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_dither.py`](../../tools/mossrail_art_dither.py) · [`metrics`](../../tools/mossrail_art_dither.py#L10), [`dither`](../../tools/mossrail_art_dither.py#L35), [`main`](../../tools/mossrail_art_dither.py#L63)
- **Algoritmos/mecanismos:** Bayer e difusão de erro isolada por material.; §160: diagnose periodic dithering and diffuse only within material IDs.
- **Testes:** [`tests/acceptance_art_dither.py`](../../tests/acceptance_art_dither.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/160.json": {"metricas_ou_flags_do_recibo": {"pattern_half_density_4x4": true, "materials_tested": 2, "neighbor_material_independent": true, "inactive_and_original_intact": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/160.json`](../../docs/evidence/art-intelligence/160.json) · [`docs/MOSS-ART-CLUSTERS.md`](../../docs/MOSS-ART-CLUSTERS.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-161"></a>
## 161. Ciência das cores

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_colorimetry.py`](../../tools/mossrail_art_colorimetry.py) · [`finite`](../../tools/mossrail_art_colorimetry.py#L13), [`decode`](../../tools/mossrail_art_colorimetry.py#L17), [`encode`](../../tools/mossrail_art_colorimetry.py#L20)
- **Algoritmos/mecanismos:** Transformações sRGB/lineares, OKLab e conversão ICC com preservação de alpha.; §161: scene colorimetry, gamut reports and contrast with alpha.
- **Testes:** [`tests/acceptance_art_colorimetry.py`](../../tests/acceptance_art_colorimetry.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/161.json": {"metricas_ou_flags_do_recibo": {"roundtrip_samples": 41, "max_srgb_roundtrip_float_error": 1.437044927499187e-14, "relative_luminance_red": 0.2126, "contrast_black_white": 21, "half_alpha_over_black_contrast": 11, "p3_green_outside_srgb": true, "icc_and_alpha_preserved": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/161.json`](../../docs/evidence/art-intelligence/161.json) · [`docs/MOSS-ART-COLOR.md`](../../docs/MOSS-ART-COLOR.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-162"></a>
## 162. Paleta global compartilhada

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_palette_registry.py`](../../tools/mossrail_art_palette_registry.py) · [`canonical`](../../tools/mossrail_art_palette_registry.py#L11), [`rgba`](../../tools/mossrail_art_palette_registry.py#L12), [`name`](../../tools/mossrail_art_palette_registry.py#L15)
- **Algoritmos/mecanismos:** Quantização perceptual ponderada por paleta e papéis; locks e exceções regionais.; §162: versioned global palette, semantic locks and bounded exceptions.
- **Testes:** [`tests/acceptance_art_palette_registry.py`](../../tests/acceptance_art_palette_registry.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/162.json": {"metricas_ou_flags_do_recibo": {"real_rgba_count": 4, "locked_pixels_preserved": 2, "semantic_assignment_pixels": 2, "scoped_exception_pixels": 2, "outside_palette_pixels": 6, "locked_revision_change_refused": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/162.json`](../../docs/evidence/art-intelligence/162.json) · [`docs/MOSS-ART-COLOR.md`](../../docs/MOSS-ART-COLOR.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-163"></a>
## 163. Rampas de cores e hue shifting

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_ramps.py`](../../tools/mossrail_art_ramps.py) · [`lab`](../../tools/mossrail_art_ramps.py#L10), [`ratio`](../../tools/mossrail_art_ramps.py#L11), [`analyze`](../../tools/mossrail_art_ramps.py#L15)
- **Algoritmos/mecanismos:** Detecção de ordenação/contraste da rampa e rotação seletiva de matiz em OKLab.; §163: lightness-ordered ramps and selective, gamut-safe hue rotation.
- **Testes:** [`tests/acceptance_art_ramps.py`](../../tests/acceptance_art_ramps.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/163.json": {"metricas_ou_flags_do_recibo": {"out_of_order_detected": 3, "locked_slot_preserved": true, "remapped_material_pixels": 2, "endpoint_contrast_after": 11.665797806750819, "excess_contrast_floor_refused": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/163.json`](../../docs/evidence/art-intelligence/163.json) · [`docs/MOSS-ART-COLOR.md`](../../docs/MOSS-ART-COLOR.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-164"></a>
## 164. Consistência de materiais

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_material_consistency.py`](../../tools/mossrail_art_material_consistency.py) · [`box`](../../tools/mossrail_art_material_consistency.py#L11), [`signature`](../../tools/mossrail_art_material_consistency.py#L18), [`panel`](../../tools/mossrail_art_material_consistency.py#L40)
- **Algoritmos/mecanismos:** Gradientes, densidade de textura, contraste e normalização regional por material.; §164: compare declared material regions under labeled lighting.
- **Testes:** [`tests/acceptance_art_materials.py`](../../tests/acceptance_art_materials.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/164.json": {"campos_do_recibo": {"declared_material_profiles": {"metal": {"same_material_moved_exact": true, "flagged_features": ["luma_p90", "lit_delta"]}, "skin": {"same_material_moved_exact": true, "flagged_features": ["luma_p90", "lit_delta"]}, "stone": {"same_material_moved_exact": true, "flagged_features": ["luma_p50", "luma_p90", "lit_delta"]}, "water": {"same_material_moved_exact": true, "flagged_features": ["luma_p50", "luma_p90", "lit_delta", "shadow_delta"]}, "wood": {"same_material_moved_exact": true, "flagged_features": ["luma_p10", "luma_p50", "luma_p90", "lit_delta", "shadow_delta"]}}, "scope": "controlled equivalents, label-driven; not semant…
- **Limites:** controlled equivalents, label-driven; not semantic image classification
- **Recibos e documentação:** [`docs/evidence/art-intelligence/164.json`](../../docs/evidence/art-intelligence/164.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-165"></a>
## 165. Consistência de escala

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_scale.py`](../../tools/mossrail_art_scale.py) · [`numeric`](../../tools/mossrail_art_scale.py#L11), [`record`](../../tools/mossrail_art_scale.py#L12), [`comp`](../../tools/mossrail_art_scale.py#L28)
- **Algoritmos/mecanismos:** Conversão para unidades de mundo por pixels por unidade, altura e pivôs.; §165: compare sprite dimensions and anchors in shared world units.
- **Testes:** [`tests/acceptance_art_scale.py`](../../tests/acceptance_art_scale.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/165.json": {"metricas_ou_flags_do_recibo": {"shared_world_scale_objects": 4, "avatar_clearance_passed": true, "enemy_clearance_refused": true, "double_height_ppu_error_detected": true, "world_height_error": 1.875}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/165.json`](../../docs/evidence/art-intelligence/165.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-166"></a>
## 166. Consistência de perspectiva

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_perspective.py`](../../tools/mossrail_art_perspective.py) · [`vec`](../../tools/mossrail_art_perspective.py#L10), [`unit`](../../tools/mossrail_art_perspective.py#L14), [`project`](../../tools/mossrail_art_perspective.py#L17)
- **Algoritmos/mecanismos:** Projeção de marcos por câmera anotada, distância de contato e desvio angular.; §166: check declared projection axes and ground contacts against observations.
- **Testes:** [`tests/acceptance_art_perspective.py`](../../tests/acceptance_art_perspective.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/166.json": {"metricas_ou_flags_do_recibo": {"foot_plane_violation_detected": true, "edge_angular_violation_detected": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/166.json`](../../docs/evidence/art-intelligence/166.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-167"></a>
## 167. Consistência de iluminação

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_lighting.py`](../../tools/mossrail_art_lighting.py) · [`unit`](../../tools/mossrail_art_lighting.py#L10), [`fraction`](../../tools/mossrail_art_lighting.py#L13), [`witness`](../../tools/mossrail_art_lighting.py#L14)
- **Algoritmos/mecanismos:** Comparação de direção anotada, intensidade e dominante com exceções de emissão.; §167: directional lighting checks using authored normals and regions.
- **Testes:** [`tests/acceptance_art_lighting.py`](../../tests/acceptance_art_lighting.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/167.json": {"metricas_ou_flags_do_recibo": {"expected_direction_passed": true, "inversion_detected": true, "intensity_and_warm_cool_detected": true, "emissive_exempt": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/167.json`](../../docs/evidence/art-intelligence/167.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-168"></a>
## 168. Preservação da identidade

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_identity.py`](../../tools/mossrail_art_identity.py) · [`image`](../../tools/mossrail_art_identity.py#L10), [`aligned`](../../tools/mossrail_art_identity.py#L13), [`bounds`](../../tools/mossrail_art_identity.py#L23)
- **Algoritmos/mecanismos:** Alinhamento por pivô, área de silhueta e comparação de marcos marcados.; §168: versioned character identity, registered pose references and markers.
- **Testes:** [`tests/acceptance_art_identity.py`](../../tests/acceptance_art_identity.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/168.json": {"metricas_ou_flags_do_recibo": {"pose_specific_reference": true, "translated_valid_pose_iou": 1.0, "changed_accessory_detected_with_identical_silhouette": true, "marker_pixels_in_reference": 8}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/168.json`](../../docs/evidence/art-intelligence/168.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-169"></a>
## 169. Preservação anatômica

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_anatomy.py`](../../tools/mossrail_art_anatomy.py) · [`vec`](../../tools/mossrail_art_anatomy.py#L10), [`lim`](../../tools/mossrail_art_anatomy.py#L12), [`verify`](../../tools/mossrail_art_anatomy.py#L15)
- **Algoritmos/mecanismos:** Anatomia anotada: proporções, ângulos, membros e exceções registradas.; §169: species-specific landmark, bone, angle and proportion validation.
- **Testes:** [`tests/acceptance_art_anatomy.py`](../../tests/acceptance_art_anatomy.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/169.json": {"metricas_ou_flags_do_recibo": {"valid_pose_passed": true, "missing_and_duplicate_detected": true, "stylized_proportions_require_explicit_override": true, "ambiguous_routes_to_review": true, "joint_angle_checked": 90.0}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/169.json`](../../docs/evidence/art-intelligence/169.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-170"></a>
## 170. Análise de silhuetas

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_silhouette.py`](../../tools/mossrail_art_silhouette.py) · [`luminance`](../../tools/mossrail_art_silhouette.py#L12), [`profile`](../../tools/mossrail_art_silhouette.py#L17), [`measure`](../../tools/mossrail_art_silhouette.py#L25)
- **Algoritmos/mecanismos:** Máscara luminosa, contorno e distância de Chamfer para comparar silhuetas.; §170: silhouette discrimination and pure native-resolution background probes.
- **Testes:** [`tests/acceptance_art_silhouette.py`](../../tests/acceptance_art_silhouette.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/170.json": {"metricas_ou_flags_do_recibo": {"existing_imagegen_action_frames": 8, "backgrounds": 3, "min_silhouette_dissimilarity": 0.4672897196261683, "same_shape_control_rejected": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/170.json`](../../docs/evidence/art-intelligence/170.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-171"></a>
## 171. Legibilidade em resolução nativa

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_readability.py`](../../tools/mossrail_art_readability.py) · [`review`](../../tools/mossrail_art_readability.py#L12), [`main`](../../tools/mossrail_art_readability.py#L46)
- **Algoritmos/mecanismos:** Contraste de componentes críticos em escala nativa sobre fundos escolhidos.; §171: native-resolution marker contrast across pinned real backgrounds.
- **Testes:** [`tests/acceptance_art_readability.py`](../../tests/acceptance_art_readability.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/171.json": {"metricas_ou_flags_do_recibo": {"real_imagegen_backgrounds": 2, "pixel_zoom": 1, "markers": 4, "low_contrast_eye_detected": true, "normal_eye_contrast": 14.567367001065747, "low_contrast_eye": 1.0134579785528053}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/171.json`](../../docs/evidence/art-intelligence/171.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-172"></a>
## 172. Economia de detalhes

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_detail.py`](../../tools/mossrail_art_detail.py) · [`measure`](../../tools/mossrail_art_detail.py#L11), [`simplify`](../../tools/mossrail_art_detail.py#L33), [`compare`](../../tools/mossrail_art_detail.py#L46)
- **Algoritmos/mecanismos:** Densidade de borda, entropia e frequência espacial por região protegida.; §172: local edge density, entropy and high-frequency detail budget.
- **Testes:** [`tests/acceptance_art_detail.py`](../../tests/acceptance_art_detail.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/172.json": {"metricas_ou_flags_do_recibo": {"edge_density_before": 0.07258064516129033, "edge_density_after": 0.0020161290322580645, "luma_entropy_before": 0.2196248780687649, "luma_entropy_after": 0.011173818721219527, "hf_measured_both_variants": true, "simplified_pixels": 35, "focus_mark_preserved": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/172.json`](../../docs/evidence/art-intelligence/172.json) · [`docs/MOSS-ART-CONSISTENCY.md`](../../docs/MOSS-ART-CONSISTENCY.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-173"></a>
## 173. Intenção artística

- **Status:** parcial com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_intent.py`](../../tools/mossrail_art_intent.py) · [`validate_intent`](../../tools/mossrail_art_intent.py#L9), [`verify`](../../tools/mossrail_art_intent.py#L21), [`main`](../../tools/mossrail_art_intent.py#L36)
- **Algoritmos/mecanismos:** Ficha de intenção com critérios e revisão externa estruturada.; §173: versioned artistic intent and independent review envelope.
- **Testes:** [`tests/acceptance_art_intent.py`](../../tests/acceptance_art_intent.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/173.json": {"metricas_ou_flags_do_recibo": {"separate_reviewer_and_pinned_intent": true, "metrics_only_stale_self_review_and_incomplete_rejected": true}}}
- **Limites:** Revisão independente observacional por agente; não é teste perceptual humano em movimento.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/173.json`](../../docs/evidence/art-intelligence/173.json) · [`docs/MOSS-ART-INTENT.md`](../../docs/MOSS-ART-INTENT.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-174"></a>
## 174. Hierarquia visual

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_hierarchy.py`](../../tools/mossrail_art_hierarchy.py) · [`hierarchy`](../../tools/mossrail_art_hierarchy.py#L12), [`main`](../../tools/mossrail_art_hierarchy.py#L41)
- **Algoritmos/mecanismos:** Heurísticas de prioridade por contraste, área, posição e textura.; §174: visual salience proxy against declared interactive priorities.
- **Testes:** [`tests/acceptance_art_hierarchy.py`](../../tests/acceptance_art_hierarchy.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/174.json": {"metricas_ou_flags_do_recibo": {"priority_inversion_control_detected": true}}}
- **Limites:** measured roles on real captures, not an eye-tracking or human playtest
- **Recibos e documentação:** [`docs/evidence/art-intelligence/174.json`](../../docs/evidence/art-intelligence/174.json) · [`docs/MOSS-ART-INTENT.md`](../../docs/MOSS-ART-INTENT.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-175"></a>
## 175. Composição e enquadramento

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_composition.py`](../../tools/mossrail_art_composition.py) · [`measure`](../../tools/mossrail_art_composition.py#L11), [`main`](../../tools/mossrail_art_composition.py#L36)
- **Algoritmos/mecanismos:** Composição por massa e quadrantes normalizados; recorte de regiões focais.; §175: compare composition and framing across known camera states.
- **Testes:** [`tests/acceptance_art_composition.py`](../../tests/acceptance_art_composition.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/175.json": {"metricas_ou_flags_do_recibo": {"real_views": 5, "cropped_control_visible_fraction": 0.5, "mass_is_local_proxy_not_art_rating": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/175.json`](../../docs/evidence/art-intelligence/175.json) · [`docs/MOSS-ART-INTENT.md`](../../docs/MOSS-ART-INTENT.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-176"></a>
## 176. Espaços negativos e respiro

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_space.py`](../../tools/mossrail_art_space.py) · [`bounds`](../../tools/mossrail_art_space.py#L9), [`route`](../../tools/mossrail_art_space.py#L12), [`evaluate`](../../tools/mossrail_art_space.py#L28)
- **Algoritmos/mecanismos:** Busca de rota 4-conexa com transformada de distância e áreas reservadas.; §176: occupancy, protected negative space and clearance-aware route.
- **Testes:** [`tests/acceptance_art_space.py`](../../tests/acceptance_art_space.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/176.json": {"metricas_ou_flags_do_recibo": {"ui_overlap_detected": true, "point_path_open_but_body_blocked": true, "widened_route_restored": true, "separate_visual_and_collision_masks": true, "spacing_in_pixels": 26.1725046566048}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/176.json`](../../docs/evidence/art-intelligence/176.json) · [`docs/MOSS-ART-INTENT.md`](../../docs/MOSS-ART-INTENT.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-177"></a>
## 177. Continuidade temporal

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_temporal.py`](../../tools/mossrail_art_temporal.py) · [`evaluate`](../../tools/mossrail_art_temporal.py#L11)
- **Algoritmos/mecanismos:** Alinhamento temporal por pivô, médias de luminância e deslocamento de marcos.; §177: pivot/landmark alignment and flicker or motion discontinuities.
- **Testes:** [`tests/acceptance_art_temporal.py`](../../tests/acceptance_art_temporal.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/177.json": {"metricas_ou_flags_do_recibo": {"intentional_smear_ignored": 5, "native_aligned_translation_control": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/177.json`](../../docs/evidence/art-intelligence/177.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-178"></a>
## 178. Preservação de volumes

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_volume.py`](../../tools/mossrail_art_volume.py) · [`evaluate`](../../tools/mossrail_art_volume.py#L10), [`run`](../../tools/mossrail_art_volume.py#L38)
- **Algoritmos/mecanismos:** Área projetada e proporções de segmentos por quadro; preservação e exceções.; Art 178: inspect projected area and annotated body segments per pose.
- **Testes:** [`tests/acceptance_art_volume.py`](../../tests/acceptance_art_volume.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/178.json": {"metricas_ou_flags_do_recibo": {"missing_art_rationale_rejected": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/178.json`](../../docs/evidence/art-intelligence/178.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-179"></a>
## 179. Avaliação de peso e movimento

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_motion_weight.py`](../../tools/mossrail_art_motion_weight.py) · [`evaluate`](../../tools/mossrail_art_motion_weight.py#L10), [`run`](../../tools/mossrail_art_motion_weight.py#L66)
- **Algoritmos/mecanismos:** Análise de apoios, trajetória e distribuição temporal do movimento.; Art 179: measure projected mass trajectory, foot plants and action timing.
- **Testes:** [`tests/acceptance_art_motion_weight.py`](../../tests/acceptance_art_motion_weight.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/179.json": {"metricas_ou_flags_do_recibo": {"max_attack_speed_px_s": 75.0}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/179.json`](../../docs/evidence/art-intelligence/179.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-180"></a>
## 180. Prevenção de deformações

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_deformation.py`](../../tools/mossrail_art_deformation.py) · [`evaluate`](../../tools/mossrail_art_deformation.py#L12), [`run`](../../tools/mossrail_art_deformation.py#L67)
- **Algoritmos/mecanismos:** Validação de marcos e limites geométricos para flag de deformações.; Art 180: detect annotated anatomical distortions and raster discontinuities.
- **Testes:** [`tests/acceptance_art_deformation.py`](../../tests/acceptance_art_deformation.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/180.json": {"metricas_ou_flags_do_recibo": {"flagged_before_exception": 5, "unresolved_after": 4, "self_review_rejected": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/180.json`](../../docs/evidence/art-intelligence/180.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-181"></a>
## 181. Validação de spritesheets

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_spritesheet.py`](../../tools/mossrail_art_spritesheet.py) · [`pair`](../../tools/mossrail_art_spritesheet.py#L10), [`playback`](../../tools/mossrail_art_spritesheet.py#L13), [`render`](../../tools/mossrail_art_spritesheet.py#L20)
- **Algoritmos/mecanismos:** Fatiamento e validação de spritesheets por grade, ordem, intervalos e transparência.; Art 181: extract pinned spritesheets with explicit cells and timeline.
- **Testes:** [`tests/acceptance_art_spritesheet.py`](../../tests/acceptance_art_spritesheet.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/181.json": {"metricas_ou_flags_do_recibo": {"exact_crops": 3, "label_excluded": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/181.json`](../../docs/evidence/art-intelligence/181.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-182"></a>
## 182. Validação de tilesets

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_tileset.py`](../../tools/mossrail_art_tileset.py) · [`edge`](../../tools/mossrail_art_tileset.py#L11), [`run`](../../tools/mossrail_art_tileset.py#L13)
- **Algoritmos/mecanismos:** Comparação de vizinhança, bordas e colisões de conjuntos de tiles.; Art 182: verify declared tile combinations, pixel seams and physical edges.
- **Testes:** [`tests/acceptance_art_tileset.py`](../../tests/acceptance_art_tileset.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/182.json": {"metricas_ou_flags_do_recibo": {"valid_pairs": 4, "bad_cases": 6}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/182.json`](../../docs/evidence/art-intelligence/182.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-183"></a>
## 183. Correção de transições ambientais

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_transition.py`](../../tools/mossrail_art_transition.py) · [`apply`](../../tools/mossrail_art_transition.py#L9), [`run`](../../tools/mossrail_art_transition.py#L51)
- **Algoritmos/mecanismos:** Auditoria de conectividade e transições ambientais com máscaras e limites.; Art 183: patch terrain art, navigation and occlusion as one reviewed unit.
- **Testes:** [`tests/acceptance_art_transition.py`](../../tests/acceptance_art_transition.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/183.json": {"metricas_ou_flags_do_recibo": {"rollback_exact": true, "art_only_edit_rejected": true}}}
- **Limites:** headless Studio terrain/renderer replay with existing authorized ImageGen props
- **Recibos e documentação:** [`docs/evidence/art-intelligence/183.json`](../../docs/evidence/art-intelligence/183.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-184"></a>
## 184. Revisão artística contextual

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_context_review.py`](../../tools/mossrail_art_context_review.py) · [`path`](../../tools/mossrail_art_context_review.py#L10), [`capture`](../../tools/mossrail_art_context_review.py#L14), [`run`](../../tools/mossrail_art_context_review.py#L21)
- **Algoritmos/mecanismos:** Comparação de arte em múltiplos contextos com contraste e sobreposição.; Art 184: capture an actual engine run and compare pinned contextual regions.
- **Testes:** [`tests/acceptance_art_context_review.py`](../../tests/acceptance_art_context_review.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/184.json": {"campos_do_recibo": {"operation": "art.184", "reference_scope": "deterministic technical captures and two injected fixture defects, not independent artistic approval"}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/184.json`](../../docs/evidence/art-intelligence/184.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-185"></a>
## 185. Correção regional não destrutiva

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_region_patch.py`](../../tools/mossrail_art_region_patch.py) · [`mask`](../../tools/mossrail_art_region_patch.py#L9), [`build`](../../tools/mossrail_art_region_patch.py#L13), [`execute`](../../tools/mossrail_art_region_patch.py#L31)
- **Algoritmos/mecanismos:** Delta local por coordenadas e RGBA com máscara e operações reversíveis.; Art 185: reviewed multilayer masks with atomic output and exact rollback.
- **Testes:** [`tests/acceptance_art_region_patch.py`](../../tests/acceptance_art_region_patch.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/185.json": {"metricas_ou_flags_do_recibo": {"outside_mask_exact": true, "protected_pixels_exact": true, "original_png_bytes_restored": true, "stale_review_rejected": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/185.json`](../../docs/evidence/art-intelligence/185.json) · [`docs/MOSS-ART-TEMPORAL.md`](../../docs/MOSS-ART-TEMPORAL.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-186"></a>
## 186. Memória artística persistente

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_memory.py`](../../tools/mossrail_art_memory.py) · [`pinned`](../../tools/mossrail_art_memory.py#L8), [`validate`](../../tools/mossrail_art_memory.py#L14), [`append`](../../tools/mossrail_art_memory.py#L29)
- **Algoritmos/mecanismos:** Memória estruturada de decisões, artefatos e regras com hashes e consulta.; Art 186: append-only, dependency-pinned artistic decisions and lookups.
- **Testes:** [`tests/acceptance_art_memory.py`](../../tests/acceptance_art_memory.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/186.json": {"metricas_ou_flags_do_recibo": {"historic_version": 1, "current_version": 2, "bad_chain_and_stale_write_rejected": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/186.json`](../../docs/evidence/art-intelligence/186.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-187"></a>
## 187. Aprendizado por referências autorizadas

- **Status:** parcial com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_reference_learning.py`](../../tools/mossrail_art_reference_learning.py) · [`features`](../../tools/mossrail_art_reference_learning.py#L12), [`fit`](../../tools/mossrail_art_reference_learning.py#L22), [`assess`](../../tools/mossrail_art_reference_learning.py#L43)
- **Algoritmos/mecanismos:** Aprendizado de referência restrito por autorização e escopo rastreável.; Art 187: infer coarse rules only from locally authorized references.
- **Testes:** [`tests/acceptance_art_reference_learning.py`](../../tests/acceptance_art_reference_learning.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/187.json": {"metricas_ou_flags_do_recibo": {"coarse_rules": 7, "distinct_candidate_passed": true, "denied_before_read": true, "reference_reuse_rejected": true, "raster_exported": false}}}
- **Limites:** Aprendizado limitado às referências declaradas; não valida novas fontes de origem desconhecida.; synthetic diagnostic rights fixtures
- **Recibos e documentação:** [`docs/evidence/art-intelligence/187.json`](../../docs/evidence/art-intelligence/187.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-188"></a>
## 188. Revisão independente entre agentes

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_peer_review.py`](../../tools/mossrail_art_peer_review.py) · [`replay`](../../tools/mossrail_art_peer_review.py#L10), [`run`](../../tools/mossrail_art_peer_review.py#L58)
- **Algoritmos/mecanismos:** Separação de criação e revisão com verificação de independência declarada.; Art 188: signed, session-separated artistic review, conflicts and handoffs.
- **Testes:** [`tests/acceptance_art_peer_review.py`](../../tests/acceptance_art_peer_review.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/188.json": {"metricas_ou_flags_do_recibo": {"distinct_principal": true, "self_approval_rejected": true, "unresolved_conflict_rejected": true, "forgery_rejected": true}}}
- **Limites:** synthetic signing sessions using historical independent critique as an evidence attachment; no agent identity attestation
- **Recibos e documentação:** [`docs/evidence/art-intelligence/188.json`](../../docs/evidence/art-intelligence/188.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-189"></a>
## 189. Prevenção de regressões artísticas

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_regression.py`](../../tools/mossrail_art_regression.py) · [`inspect`](../../tools/mossrail_art_regression.py#L11), [`run`](../../tools/mossrail_art_regression.py#L39)
- **Algoritmos/mecanismos:** Regressão por estado anterior, máscaras autorizadas e comparação de modificações.; Art 189: versioned golden rasters, exact regional diffs and gated promotion.
- **Testes:** [`tests/acceptance_art_regression.py`](../../tests/acceptance_art_regression.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/189.json": {"metricas_ou_flags_do_recibo": {"ci_failure_exit": 1, "promoted_version": 2, "independent_gate": true, "original_baseline_untouched": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/189.json`](../../docs/evidence/art-intelligence/189.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-190"></a>
## 190. Originalidade e identidade visual

- **Status:** parcial com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_visual_identity.py`](../../tools/mossrail_art_visual_identity.py) · [`signature`](../../tools/mossrail_art_visual_identity.py#L12), [`overlap`](../../tools/mossrail_art_visual_identity.py#L21), [`compare`](../../tools/mossrail_art_visual_identity.py#L23)
- **Algoritmos/mecanismos:** Comparadores de identidade e similaridade; não equivalem a perícia jurídica.; Art 190: compare repeat-use risk and vocabulary coherence, not originality.
- **Testes:** [`tests/acceptance_art_visual_identity.py`](../../tests/acceptance_art_visual_identity.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/190.json": {"metricas_ou_flags_do_recibo": {"reference_overlap_score": 1.0, "unauthorized_ref_rejected": true, "fixture_only": true}}}
- **Limites:** Métricas de similaridade não demonstram originalidade jurídica ou não infração.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/190.json`](../../docs/evidence/art-intelligence/190.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-191"></a>
## 191. Procedência, licenciamento e transparência

- **Status:** parcial com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_provenance.py`](../../tools/mossrail_art_provenance.py) · [`verify`](../../tools/mossrail_art_provenance.py#L9), [`run`](../../tools/mossrail_art_provenance.py#L63)
- **Algoritmos/mecanismos:** Rastreio de origem e licença por manifesto, regras e material fixado por hash.; Art 191: inventory artifact provenance and gate release by project policy.
- **Testes:** [`tests/acceptance_art_provenance.py`](../../tests/acceptance_art_provenance.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/191.json": {"metricas_ou_flags_do_recibo": {"unknown_version_retained": true, "cycle_rejected": true}}}
- **Limites:** Validação de declarações e origem não é verificação legal independente dos direitos.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/191.json`](../../docs/evidence/art-intelligence/191.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-192"></a>
## 192. Eficiência computacional

- **Status:** recorte com evidencia. Registro original: `validated`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_efficiency.py`](../../tools/mossrail_art_efficiency.py) · [`labs_for`](../../tools/mossrail_art_efficiency.py#L10), [`generate`](../../tools/mossrail_art_efficiency.py#L16), [`timed`](../../tools/mossrail_art_efficiency.py#L39)
- **Algoritmos/mecanismos:** Processamento regional, compartilhamento de resultados e comparação de trabalho medida.; Art 192: cached deterministic local color generation with measured costs.
- **Testes:** [`tests/acceptance_art_efficiency.py`](../../tests/acceptance_art_efficiency.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/192.json": {"metricas_ou_flags_do_recibo": {"identical_with_cache": true, "bounded_batch": true}}}
- **Limites:** Cobertura limitada aos casos e ao ambiente do recibo; não demonstra todos os requisitos nem paridade externa.
- **Recibos e documentação:** [`docs/evidence/art-intelligence/192.json`](../../docs/evidence/art-intelligence/192.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)

<a id="topico-193"></a>
## 193. Benchmarks artísticos comparativos

- **Status:** parcial. Registro original: `partial`.
- **Escopo:** Critérios de aceitação e contrato transversal no documento de Art Intelligence.
- **Código/funções:** [`tools/mossrail_art_benchmark.py`](../../tools/mossrail_art_benchmark.py) · [`interval`](../../tools/mossrail_art_benchmark.py#L11), [`run`](../../tools/mossrail_art_benchmark.py#L18), [`finish`](../../tools/mossrail_art_benchmark.py#L55)
- **Algoritmos/mecanismos:** Benchmark pareado, variantes densa/regional, hash RGBA e revisão cega; piloto sem paridade global.; Art 193: paired art-processing benchmark with blind review and uncertainty.
- **Testes:** [`tests/acceptance_art_benchmark.py`](../../tests/acceptance_art_benchmark.py) Teste apontado no ledger, com observações no recibo; esta geração é exclusivamente estrutural.
- **Resultados:** {"docs/evidence/art-intelligence/193.json": {"metricas_ou_flags_do_recibo": {"blind_review_sha_verified": true}, "piloto": {"tarefas": 3, "notas_cegas": [3, 3, 2], "escopo": "Ronda Neon art preparation only, no comparative engine parity claim"}}}
- **Limites:** Piloto em Ronda Neon. Falta a arena de ilha executável com as quatro artes exatas, avaliação cega desse gameplay e benchmark completo.; four exact Island concept reference PNG bytes; integrated Forager-inspired runnable game; collect/explore/attack, three boss phases, HUD, audio and gameplay captures; blind evaluation of that gameplay feedback rather than technical-only swatches; Ronda Neon art preparation only, no comparative engine parity claim
- **Recibos e documentação:** [`docs/evidence/art-intelligence/193.json`](../../docs/evidence/art-intelligence/193.json) · [`docs/MOSS-ART-GOVERNANCE.md`](../../docs/MOSS-ART-GOVERNANCE.md) · [`docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md`](../../docs/MOSSRAIL_ART_INTELLIGENCE_SPECIFICATION.md)
