# Ferramentas especializadas da Mossrail

O menu **Ferramentas → Ferramentas especializadas** leva ao painel do editor
offline, sem mudar o layout da cena. As ferramentas são executadas na CLI
local, pelos mesmos subsistemas que a engine já usa. Não há servidor de
edição nem terminal do sistema ligado ao navegador.

## Fluxo de prévia

1. Escolha uma ferramenta no editor. O catálogo viaja dentro do HTML; para
   conferir caminhos e tipos pela CLI use `./mossrail specialized catalog`.
2. Informe caminhos relativos a seu projeto e parâmetros. A seção de
   rascunho cria uma cópia JSON editável e baixa outro arquivo, sem
   sobrescrever o original. Salve o job junto do projeto.
3. Rode a linha mostrada pelo editor e importe o resultado JSON. O painel
   abre tabelas, permite avançar os quadros de um resultado ou lista
   dependências reais. Na tabela de dados, mexer numa célula prepara no job
   a alteração para prévia, pinada no SHA-256 da versão lida.
4. Edite a fonte do projeto deliberadamente se quiser incorporar o resultado.
   O fluxo de prévia não tem comando de aplicação automática.

```sh
./mossrail specialized catalog > ferramentas.json
./mossrail specialized run render-graph-viewer --sample > grafo.json
./mossrail specialized run data-table --job data-table.job.json > tabela.json
./mossrail specialized run ui --sample --raw > /tmp/hud.html
```

Use `--workspace CAMINHO` e `--engine CAMINHO` antes de `specialized`
quando o projeto/engine não estiverem nos lugares padrão. `--sample`
e `--job` são mutuamente exclusivos. O job tem a forma:

```json
{"schema":"mossrail.specialized-job/v1","tool":"render-graph-viewer","parameters":{"scene":"fixtures/render2d/workshop.json","tick":4}}
```

Cada recibo identifica o backend pela ferramenta, formato, SHA dos arquivos
diretamente selecionados e hash do resultado. A CLI usa os próprios
validadores dos subsistemas; os nomes, formatos e tamanhos de jobs,
entradas e saídas são limitados. Receitas de processo usam argumentos
fixos/validados, sem shell. A lista de pins do job não substitui os locks
de dependência de um build completo. Recibos importados são dados, nunca
HTML executável; o HUD compilado é disponibilizado separadamente por
`--raw`. Use um checkout e executável confiáveis.

## O que cada ferramenta executa

| ID do job | Prévia real |
| --- | --- |
| `animation-editor`, `animation-graph` | Amostra animação 2D/estados no engine e amostra o grafo 3D com poses, skinning e stream. |
| `shader`, `material` | Compila no Mesa desktop/GLES, lê RGBA por instância e mostra recarga/rollback. |
| `vfx` | Simula o grafo e mede emissão, colisões e pico de partículas. |
| `audio-mixer` | Processa buses, fontes, picos e mixagem PCM em memória, sem tocar áudio no servidor. |
| `terrain`, `tilemap` | Exercita regiões/LOD/cache; monta o mapa, verifica células, rotas e portais. |
| `ui`, `dialogue`, `quest` | Compila HUD offline; executa a escolha declarada do diálogo e as regras de objetivo/recompensa. |
| `behavior-tree`, `navigation` | Simula agentes e escolhas da árvore; calcula rotas, custo e visibilidade em grade. |
| `cinematic-sequencer`, `input` | Prévia de ramo e quadros de timeline sem gerar mídia; execução dos comandos de entrada/contatos por tick. |
| `physics-debugger`, `network-debugger` | Consultas nativas a raios/áreas/colisores; simulação declarada de latência e perda, sem abrir sockets. |
| `profiler`, `memory-profiler` | Fases e CPU reais; RSS e amostragem de threads no Linux, usando cenário temporário removido ao fim. |
| `frame-debugger`, `render-graph-viewer` | Renderiza o quadro, mede lotes e hashes e expande dependências de textura/passe no tick. |
| `build-package` | Planeja build release ou verifica a assinatura Ed25519 do pacote quando fornecidos arquivo e chave pública. Não publica. |
| `localization` | Catálogo real, chaves por idioma e ida e volta CSV com verificação. |
| `data-table` | Visualiza dados tabulares e calcula edição escalar pinada sem alterar o original. |
| `asset-dependencies` | Lê dependências tipadas do projeto e relata nós, arestas e erros. |

Os jobs separam edição de dados e execução: não são 25 aplicativos gráficos
independentes, e o painel não substitui o editor de cenas nem promete
autoria por nós em todas as ferramentas. Rede é simulada, frame debugging
não é um rastreador de instruções da GPU, e RSS amostrado não indica alocação
por objeto nem VRAM.

## Verificação

```sh
MOSSRAIL_TEST_ENGINE=/caminho/engine python3 tests/test_mossrail_specialized.py
python3 -m unittest discover -s tests -p 'test_mossrail_specialized_*.py'
python3 tests/test_specialized_world.py
python3 tools/embed_editor_workbench.py --check
CHROMIUM=/caminho/chromium node tests/test_editor_specialized.cjs
```

O teste do editor executa o HTML local real em Chromium no desktop e em
viewport móvel emulado, com rede bloqueada. Ele baixa um job de edição
de célula, chama a CLI real, dá entrada no recibo e confirma que o original
permaneceu intacto. Nenhuma imagem ou publicação nova é produzida.
