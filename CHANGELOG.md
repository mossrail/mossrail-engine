# Oficina · Paridade 05

Exportador de jogo Web e projeto Android, física rotacional 2D, poses 3D e medição por tick. Consulte [PARIDADE-05.md](PARIDADE-05.md).

# Oficina · Paridade 04

Mesa de cenas redesenhada e otimização determinística de candidatos do solver 2D. Veja [PARIDADE-04.md](PARIDADE-04.md).

# Oficina · Paridade 03

Editor visual de hierarquia 2D, física AABB de corpos rígidos, importação de malhas estáticas e exportação de cenas. Veja [PARIDADE-03.md](PARIDADE-03.md).

# Oficina · Paridade 02

- Hierarquia de transformações 2D e validação estrutural.
- Trilhas numéricas com cinco curvas, repetição e marcadores.
- Consultas às caixas de colisão, camadas, raio mais próximo e eventos de área.
- Verificação integrada no binário nativo e oráculos comparativos opcionais.
- Compatibilidade com os replays antigos preservada; Trinca publicado não alterado.

# Oficina Preview 5

- Checkpoints de palco 2D em quatro espaços locais, com revisão e integridade verificadas antes de substituir a sessão ativa.
- Ferramenta de comparação de regras por trilhas independentes com cobertura obrigatória e primeiro desvio localizado.
- Pausa e retomada no cliente local, inclusive ao ocultar a aba; controles de checkpoint no navegador local.
- Nenhum projeto existente foi migrado. Suporte Web autônomo e homologação em dispositivos continuam pendentes.

# Changelog

## 1.0.3 + Oficina preview 2

- O palco reproduz a mesma planta e controla câmera, diálogo, áudio e comportamento a partir das ações que ocorreram.
- Polígonos e vazios compartilham máscara entre o desenho e a colisão; pisos podem escolher um som de passo.
- Interação passa a disparar na borda do botão. O palco oferece escolhas nomeadas, revelação, pulo e ligação a áudio/comportamento. Rotas físicas geram replays com asserção de chegada. Veja [INTEGRACAO.md](INTEGRACAO.md).

## 1.0.3 + Oficina preview 1

- Planta física e visual compartilhada com níveis, transições, oclusão e replay comparável.
- Sessão por JSONL, poses, rigs dirigidos pelo avatar, alvos de ação e revisão de contato por tick.
- Captura com SFX e stems aceita pelo EDL quando há movimento ou interação real.
- Patches de contorno de material, curvas quadráticas, retícula e substituição de cor, com regiões protegidas.
- Não altera o runtime dos três templates clássicos. Veja [OFICINA.md](OFICINA.md).

## 1.0.3 — composição jogável e revisão de produção

- Composição do stage por materiais, famílias com validação estrutural, densidade, rota, transições, oclusão e prova 1× antes e depois da luz.
- Revisão de turnaround, onion skin, contato por frame e squash de partes por pivô.
- Interface com foco, toque, estados, margens, retrato e diálogo em PT-BR. Exportação de marca, ícones e capa.
- Zonas de áudio com envelopes, costura, sidechain e mix reduzido. Trailer com opção de exigir ação capturada e verificada.
- Scaffold nativo de campanha, saves v2 opt-in, checkpoint, falha e New Game+.
- Três alternativas estruturais por brief, comparação cega, procedência e cache de artefatos com invalidação de dependências.

## 1.0.2 — vistas de silhueta e luminância para QA

- `scene render` grava `qa-silhouette.png` e `qa-luminance.png` (1×) no bundle, junto do screenshot.
- `scene paint` grava as mesmas vistas QA a partir da composição RGBA final.
- Silhueta: pixels ≠ fundo (stage) ou com alpha/luma suficientes (paint) → branco; resto → preto.
- Luminância: Y = 0.2126 R + 0.7152 G + 0.0722 B, sem matiz.
- Manifest registra as pistas QA. Testes legados/autoria/produção/studio inalterados.


## 1.0.1 — água procedural menos regular e reflexão com queda suave

- Onda de superfície em `stage` usa múltiplas frequências determinísticas e um termo de posição para quebrar o banding diagonal regular (`wave%19`).
- Reflexão limitada a uma faixa rasa no topo do corpo d’água, com falloff quadrático; amostra só pixels acima da superfície.
- Espuma nasce na fonte declarada, vive menos e usa três níveis de shade conforme a vida restante.
- Testes legados, de autoria, produção e studio continuam passando sem alteração de oráculos.


## 1.0 com ferramentas de autoria

- Subcomandos `asset`, `review`, `scene` e `trailer`, mantendo a CLI 1.0, os três geradores e `--version`.
- Documentos de arte com camadas e máscaras, cels compartilhados, edição seletiva com revisão-base, importação estrita PNG, atlas RGBA, overlays e folhas a 1× e 4×.
- Perfis e atlas de materiais, mapa visual independente da colisão, substituições por célula e transições por vizinhança.
- Prefabs, ossos rígidos, IK de dois elos, travas de contato, clips locais, eventos e estados com blackboard e trace por quadro.
- Timeline, replay de projeto real, oclusão explícita, superfície de água mascarada, correntes, espuma, tipografia UTF-8 e atlas bitmap opcional.
- Buses com ganho, automação, ducking, camadas, filtros e stems. EDL com duas composições, legibilidade revisável por plano, legendas e adaptador opcional FFmpeg.
- Goldens 1.0 congelados, testes de autoria e produção, CI headless e instalador local com smoke decodificado.

## Oficina preview 3

Sessão jogável via protocolo, cliente de teste local, atlas animado e projeções matemáticas até 8 dimensões. Veja [SESSAO.md](SESSAO.md).

## Oficina preview 4

Sessão 3D em passo fixo, caixas sólidas, salto, câmera ortográfica/perspectiva, raster com profundidade e sprites 2.5D editáveis. Veja [ESPACIAL.md](ESPACIAL.md).
