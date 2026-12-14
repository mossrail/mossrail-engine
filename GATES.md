# Inventário dos 138 gates da especificação final

A entrega é uma candidata. `verified` significa teste com oráculo específico na máquina disponível. `blocked` significa critério ainda aberto ou sem evidência suficiente, mesmo que exista suporte parcial. `ready_for_review` pede decisão editorial. O pacote de prova complementa o registro com frames, passes e logs.

| Gate | Critério | Status | Comando e evidência |
| --- | --- | --- | --- |
| BASE-01 | Build sem display | verified | `env -u DISPLAY -u WAYLAND_DISPLAY make test`. [Evidência](evidence/candidata/testes.txt). Fixtures legadas e novas passaram no Debian amd64. |
| BASE-02 | Golden legado plataforma | verified | `env -u DISPLAY -u WAYLAND_DISPLAY make test`. [Evidência](evidence/candidata/testes.txt). Fixtures legadas e novas passaram no Debian amd64. |
| BASE-03 | Golden legado RPG | verified | `env -u DISPLAY -u WAYLAND_DISPLAY make test`. [Evidência](evidence/candidata/testes.txt). Fixtures legadas e novas passaram no Debian amd64. |
| BASE-04 | Golden legado roguelike | verified | `env -u DISPLAY -u WAYLAND_DISPLAY make test`. [Evidência](evidence/candidata/testes.txt). Fixtures legadas e novas passaram no Debian amd64. |
| BASE-05 | Instalação local | verified | `./install.sh --prefix PREFIXO_LOCAL`. [Evidência](evidence/candidata/instalacao.txt). Rail de smoke nativo PNG/GIF/WAV. |
| BASE-06 | Dependência ausente | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| BASE-07 | Duas pastas de build | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| BASE-08 | Migração do schema | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| BASE-09 | Artefato distribuível | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| BASE-10 | CI sem sucesso fictício | verified | `make test`. [Evidência](evidence/candidata/testes.txt). Execução local; workflow hospedado sem execução comprovada. |
| CLI-01 | Descoberta de capacidades | verified | `build/engine capabilities --json`. [Evidência](CAPABILITIES.json). Descoberta de executáveis no PATH. A presença não certifica codecs. |
| CLI-02 | Diagnóstico legível | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| CLI-03 | Edição otimista | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Conflito, cópia seletiva e dry-run. |
| CLI-04 | Dry-run fiel | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Conflito, cópia seletiva e dry-run. |
| CLI-05 | Interrupção de gravação | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| CLI-06 | Locks independentes | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| CLI-07 | Invalidação indireta | blocked | [Evidência](evidence/candidata/testes.txt). Fingerprint propaga apenas mudanças de dependências. Cache de artefatos da produção, relocação e perfil frio/quente não fecharam. |
| CLI-08 | Cache relocável | blocked | [Evidência](evidence/candidata/testes.txt). Fingerprint propaga apenas mudanças de dependências. Cache de artefatos da produção, relocação e perfil frio/quente não fecharam. |
| CLI-09 | Ciclo de dependência | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Grafo rejeita ciclo com diagnóstico e mantém índice. |
| CLI-10 | Falhas e reentrada | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| RGBA-01 | Mais de 64 cores | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Oráculo RGBA, PNG indexado no fundo, arquivo byte-idêntico. |
| RGBA-02 | Clipping de paleta deliberado | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Preview separado, PNG 2× lógico e atlas padded. |
| RGBA-03 | Alpha sem halo | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Oráculo RGBA, PNG indexado no fundo, arquivo byte-idêntico. |
| RGBA-04 | Alpha zero invisível | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Oráculo RGBA, PNG indexado no fundo, arquivo byte-idêntico. |
| RGBA-05 | Gamma e perfil | blocked | [Evidência](evidence/candidata/testes.txt). Chunks de cor e bytes da fonte preservados; comparação de perfil ICC com conversão ainda pendente. |
| RGBA-06 | Grade mistura dois formatos | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Oráculo RGBA, PNG indexado no fundo, arquivo byte-idêntico. |
| RGBA-07 | Escala inteira | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Preview separado, PNG 2× lógico e atlas padded. |
| RGBA-08 | Escala não inteira | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| RGBA-09 | Trim e offset | blocked | Exportação comporta origem, pivô e padding; round-trip de trimming ainda pendente. |
| RGBA-10 | Padding de atlas | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Preview separado, PNG 2× lógico e atlas padded. |
| RGBA-11 | Transparência em GIF e PNG | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| RGBA-12 | Porta PNG que não sabe ler | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ART-01 | Edição de acessório | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Cópia seletiva, cel compartilhado, máscaras e folha. |
| ART-02 | Cel compartilhado | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Cópia seletiva, cel compartilhado, máscaras e folha. |
| ART-03 | Máscara não destrutiva | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Cópia seletiva, cel compartilhado, máscaras e folha. |
| ART-04 | Transformação com pivô | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ART-05 | Folha de silhuetas | verified | `python3 tests/authoring.py build/engine`. [Evidência](evidence/candidata/testes.txt). Cópia seletiva, cel compartilhado, máscaras e folha. |
| ART-06 | Paleta por material | blocked | [Evidência](evidence/candidata/direcao.json). Mapas de materiais, estudos, proveniência e capa executados. Não há aceite editorial independente ou turnaround completo da nova identidade. |
| ART-07 | Textura sob medida | blocked | [Evidência](evidence/candidata/direcao.json). Mapas de materiais, estudos, proveniência e capa executados. Não há aceite editorial independente ou turnaround completo da nova identidade. |
| ART-08 | Pose frente/perfil | blocked | [Evidência](evidence/candidata/direcao.json). Mapas de materiais, estudos, proveniência e capa executados. Não há aceite editorial independente ou turnaround completo da nova identidade. |
| ART-09 | Autor e aprovação | blocked | [Evidência](evidence/candidata/direcao.json). Mapas de materiais, estudos, proveniência e capa executados. Não há aceite editorial independente ou turnaround completo da nova identidade. |
| ART-10 | Logo multipropósito | blocked | [Evidência](evidence/candidata/direcao.json). Mapas de materiais, estudos, proveniência e capa executados. Não há aceite editorial independente ou turnaround completo da nova identidade. |
| UI-01 | Família de ícones | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Folha de ícones em tamanhos reais, opção de variante estática e fonte. |
| UI-02 | Estado e movimento reduzido | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Folha de ícones em tamanhos reais, opção de variante estática e fonte. |
| UI-03 | Grafema português | blocked | UI quebra linhas e tem contraste declarado, mas não houve teste completo de grafemas PT-BR, todos os casos de zoom e contraste temporal. |
| UI-04 | Quebra longa | blocked | UI quebra linhas e tem contraste declarado, mas não houve teste completo de grafemas PT-BR, todos os casos de zoom e contraste temporal. |
| UI-05 | Fallback de fonte | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Folha de ícones em tamanhos reais, opção de variante estática e fonte. |
| UI-06 | Contraste sobre fundo temporal | blocked | UI quebra linhas e tem contraste declarado, mas não houve teste completo de grafemas PT-BR, todos os casos de zoom e contraste temporal. |
| UI-07 | Menu só teclado | verified | `python3 tests/lume_web.py build/engine OUT`. [Evidência](evidence/candidata/web.json). Chromium emulado; teclado, viewport vertical nativo e layout. |
| UI-08 | UI vertical nativa | verified | `python3 tests/lume_web.py build/engine OUT`. [Evidência](evidence/candidata/web.json). Chromium emulado; teclado, viewport vertical nativo e layout. |
| UI-09 | UI paisagem baixa | verified | `python3 tests/lume_web.py build/engine OUT`. [Evidência](evidence/candidata/web.json). Chromium emulado; teclado, viewport vertical nativo e layout. |
| UI-10 | Texto ampliado | blocked | UI quebra linhas e tem contraste declarado, mas não houve teste completo de grafemas PT-BR, todos os casos de zoom e contraste temporal. |
| RIG-01 | Hierarquia de transformação | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Fixture da ponte, ordem e estado terminal. |
| RIG-02 | Ciclo de ossos | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| RIG-03 | Alvo IK inalcançável | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| RIG-04 | IK espelhado | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| RIG-05 | Trava em plataforma móvel | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| RIG-06 | Troca de vista | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| RIG-07 | Rest pose terminal | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Fixture da ponte, ordem e estado terminal. |
| RIG-08 | Ordem das asas | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Fixture da ponte, ordem e estado terminal. |
| RIG-09 | Cel corretivo | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| RIG-10 | Malha local opt-in | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| RIG-11 | Marcha quadrúpede | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| RIG-12 | Serpente articulada | blocked | [Evidência](evidence/candidata/malha.jsonl). Peças rígidas, IK e variante de malha produzidas; a matriz avançada para todas as famílias, apoio móvel e corretivos ainda pendente. |
| SIM-01 | RNG separado | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SIM-02 | Decisão explicável | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Causa da decisão e replay dos pilotos com ID de impactos. |
| SIM-03 | Input estável | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Causa da decisão e replay dos pilotos com ID de impactos. |
| SIM-04 | Evento único | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Causa da decisão e replay dos pilotos com ID de impactos. |
| SIM-05 | Seek por snapshot | blocked | Seek por reexecução e save por replay; snapshot rápido por entidade não incluído. |
| SIM-06 | Loop de behavior | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SIM-07 | AABB em alta velocidade | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SIM-08 | Hitbox e hurtbox | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SIM-09 | Save isolado | verified | `python3 games/lume/tools/replay.py build/engine OUT`. [Evidência](evidence/candidata/replay-lume.json). Restore de versão, trajetória e duas escolhas de final. |
| SIM-10 | Resultado do piloto | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Causa da decisão e replay dos pilotos com ID de impactos. |
| WORLD-01 | Matriz Blob 47 | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| WORLD-02 | Costura de material | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| WORLD-03 | Override manual | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| WORLD-04 | Oclusão da ponte | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/estudo-rio.json). Máscara recorta água e oclusor bloqueia passe de iluminação. |
| WORLD-05 | Margem da água | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/estudo-rio.json). Máscara recorta água e oclusor bloqueia passe de iluminação. |
| WORLD-06 | Bacia da cascata | blocked | Estudos com espuma, composição, campo de luz e máscaras. Não há simulação ou cobertura completa das variantes. |
| WORLD-07 | Fases do dossel | blocked | Estudos com espuma, composição, campo de luz e máscaras. Não há simulação ou cobertura completa das variantes. |
| WORLD-08 | Revisão luz por plano | blocked | Estudos com espuma, composição, campo de luz e máscaras. Não há simulação ou cobertura completa das variantes. |
| WORLD-09 | Árvore sem sobrepintura | blocked | Estudos com espuma, composição, campo de luz e máscaras. Não há simulação ou cobertura completa das variantes. |
| WORLD-10 | Culling e limites | blocked | Estudos com espuma, composição, campo de luz e máscaras. Não há simulação ou cobertura completa das variantes. |
| SCENE-01 | Ponte câmera e trajetória | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Ponte, atores, apoio, cue e VFX preso a âncora. |
| SCENE-02 | Trilhas independentes | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Ponte, atores, apoio, cue e VFX preso a âncora. |
| SCENE-03 | Pular e retomar | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SCENE-04 | Atores separados | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SCENE-05 | Branch de fala | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SCENE-06 | Cena vertical autoral | blocked | [Evidência](evidence/candidata/web.json). UI nativa portrait e jogo portrait verificados. Equivalência de todos os recursos de direção e busca de cena vertical ainda não testada. |
| SCENE-07 | Corte respeita orientação | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SCENE-08 | Efeito com encaixe | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Ponte, atores, apoio, cue e VFX preso a âncora. |
| SCENE-09 | Downsample para inspeção | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SCENE-10 | Troca de perspectiva de áudio | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SOUND-01 | SFX de três camadas | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SOUND-02 | Ducking de impacto | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Buses headless, ducking, pico pré-clamp, WAV e exclusão de bundle inválido. |
| SOUND-03 | Clipping adverso | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Buses headless, ducking, pico pré-clamp, WAV e exclusão de bundle inválido. |
| SOUND-04 | Loop sem clique | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SOUND-05 | RNG de variação | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SOUND-06 | Taxas de amostragem | blocked | 48 kHz comprovado; oráculo de resample e medidor de true peak não foram executados. |
| SOUND-07 | Vozes simultâneas | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| SOUND-08 | Ausência de placa de som | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Buses headless, ducking, pico pré-clamp, WAV e exclusão de bundle inválido. |
| SOUND-09 | True peak quando disponível | blocked | 48 kHz comprovado; oráculo de resample e medidor de true peak não foram executados. |
| SOUND-10 | Silêncio e saída parcial | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). Buses headless, ducking, pico pré-clamp, WAV e exclusão de bundle inválido. |
| TRAIL-01 | EDL com mídia local inventada | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Oráculo para dois fluxos em movimento, rejeição e fallback. |
| TRAIL-02 | Crossfade de dois planos vivos | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Oráculo para dois fluxos em movimento, rejeição e fallback. |
| TRAIL-03 | Falta de handles | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Oráculo para dois fluxos em movimento, rejeição e fallback. |
| TRAIL-04 | Ritmo e ação legível | ready_for_review | `build/engine atelier run --in atelier.json --out BUNDLE`. [Evidência](evidence/candidata/direcao.json). Prancha produzida. Aprovação independente da arte e montagem não obtida. |
| TRAIL-05 | Legenda em vertical | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). EDL 1/60, sequência vertical/horizontal e timing, sem inferência por GIF. |
| TRAIL-06 | Aspectos independentes | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). EDL 1/60, sequência vertical/horizontal e timing, sem inferência por GIF. |
| TRAIL-07 | Timeline racional | verified | `python3 tests/production.py build/engine`. [Evidência](evidence/candidata/testes.txt). EDL 1/60, sequência vertical/horizontal e timing, sem inferência por GIF. |
| TRAIL-08 | FFmpeg ausente | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| TRAIL-09 | FFmpeg disponível | verified | `python3 games/lume/tools/trailers.py build/engine OUT --mp4`. [Evidência](evidence/candidata/trailer-teste.json). Captura da fixture, áudio e vídeo FFprobe; execução antes do ajuste de estilo. Não é o produto visual final. |
| TRAIL-10 | Mobile versus master | verified | `python3 games/lume/tools/trailers.py build/engine OUT --mp4`. [Evidência](evidence/candidata/trailer-teste.json). Captura da fixture, áudio e vídeo FFprobe; execução antes do ajuste de estilo. Não é o produto visual final. |
| WEB-01 | Primeira carga | blocked | Verificações Chromium locais cobrem interação e redimensionamento; frio/quente, scroll sustentado, aba congelada e fallback de dispositivos não fecharam. |
| WEB-02 | Rotação no meio da partida | verified | `python3 tests/lume_web.py build/engine OUT`. [Evidência](evidence/candidata/web.json). Rotação e modal, início de áudio, persistência, toque emulado. |
| WEB-03 | Scroll no gameplay | blocked | Verificações Chromium locais cobrem interação e redimensionamento; frio/quente, scroll sustentado, aba congelada e fallback de dispositivos não fecharam. |
| WEB-04 | Gesto inicial de áudio | verified | `python3 tests/lume_web.py build/engine OUT`. [Evidência](evidence/candidata/web.json). Rotação e modal, início de áudio, persistência, toque emulado. |
| WEB-05 | Visibilidade da aba | blocked | Verificações Chromium locais cobrem interação e redimensionamento; frio/quente, scroll sustentado, aba congelada e fallback de dispositivos não fecharam. |
| WEB-06 | Persistência local | verified | `python3 tests/lume_web.py build/engine OUT`. [Evidência](evidence/candidata/web.json). Rotação e modal, início de áudio, persistência, toque emulado. |
| WEB-07 | Fallback em ambiente restrito | blocked | Verificações Chromium locais cobrem interação e redimensionamento; frio/quente, scroll sustentado, aba congelada e fallback de dispositivos não fecharam. |
| WEB-08 | Responsividade tablet | verified | `python3 tests/lume_web.py build/engine OUT`. [Evidência](evidence/candidata/web.json). Rotação e modal, início de áudio, persistência, toque emulado. |
| ROBUST-01 | Limites de mídia | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ROBUST-02 | Input truncado | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ROBUST-03 | Fuzzing defensivo local | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ROBUST-04 | ASan e UBSan | verified | `ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 python3 tests/studio.py build/sanitized/engine`. [Evidência](evidence/candidata/sanitizers.txt). Corpus focal das novas rotas. Build dinâmico de diagnóstico. |
| ROBUST-05 | Orçamento de paralelo | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ROBUST-06 | Regressão de performance | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ROBUST-07 | Portabilidade | blocked | [Evidência](evidence/candidata/host.txt). Validado em Debian amd64 e Chromium emulado. Outro SO ou CPU não validado. |
| ROBUST-08 | Licenças e manifest | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| ROBUST-09 | Origem imutável | verified | `python3 tests/studio.py build/engine`. [Evidência](evidence/candidata/testes.txt). Amostra preservada mesmo na revisão rejeitada. |
| ROBUST-10 | Pacote sem segredos | blocked | Critério específico ainda sem teste reproduzível suficiente. |
| FINAL-01 | Pipeline completo | blocked | [Evidência](evidence/candidata/direcao.json). Ateliê executa fontes, cena, capa, UI, malha e revisão; jogo e trailer verificados em execuções separadas. Não declarar o gate integrado completo. |
| FINAL-02 | Art pass independente | ready_for_review | `build/engine atelier run --in atelier.json --out BUNDLE`. [Evidência](evidence/candidata/direcao.json). Prancha produzida. Aprovação independente da arte e montagem não obtida. |
| FINAL-03 | Revisão de andamento | ready_for_review | `build/engine atelier run --in atelier.json --out BUNDLE`. [Evidência](evidence/candidata/direcao.json). Prancha produzida. Aprovação independente da arte e montagem não obtida. |
| FINAL-04 | Revisão de edição | ready_for_review | `build/engine atelier run --in atelier.json --out BUNDLE`. [Evidência](evidence/candidata/direcao.json). Prancha produzida. Aprovação independente da arte e montagem não obtida. |
| FINAL-05 | Independência do Trinca | verified | `env -u DISPLAY -u WAYLAND_DISPLAY make test`. [Evidência](evidence/candidata/testes.txt). Regressão e provas locais independentes do jogo original. |
| FINAL-06 | Pronto para receber o projeto | blocked | Import v2 e plano local demonstrados. O contrato de aceitação de um projeto externo completo depende de inventário e fixture de paridade. |

Total registrado: 59 verificados, 4 para revisão e 75 em aberto.
