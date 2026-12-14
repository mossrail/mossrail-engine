# Ateliê de autoria da Pixel Engine

```sh
make -j4
make test
build/engine atelier plan --in atelier.json --json
build/engine atelier run --in atelier.json --out /tmp/prova-vale --json
```

O último comando valida o grafo, carrega instruções dos arquivos Markdown, executa operações locais selecionadas por tipo e publica o bundle de uma vez. Leia `atelier.json` no bundle para localizar as cenas `river` e `orchard`, os passes, a capa, o rig e a UI. O estado `verified_execution` confirma que o estágio executou. `ready_for_independent_review` mantém o aceite artístico aberto. O ateliê não interpreta Markdown como shell nem instala, sobe sites ou chama modelos. Reuse o brief, as instruções de papéis e os contratos para conduzir um agente disponível.

## Superfície, autoria e diagnóstico

```sh
build/engine capabilities --json
build/engine asset import --faithful --in original.png --spec import-v2.json --out arquivo --json
build/engine asset composite --in arquivo/asset.json --background tiles.png --out composto
build/engine scene paint --in fixtures/art-studio/river.scene.json --tick 18 --out /tmp/rio18
build/engine ui inspect --in games/lume/interface.json --view play --size '[240,320]' --json
build/engine build explain --in grafo.json --cache /tmp/revisoes.json --json
```

O import v2 aceita RGBA fiel e continua usando o PNG original arquivado pelo SHA-256. Um spec mínimo contém `{"version":2,"id":"pele","palette":["#f6c17a"],"license":"MIT"}`. A fonte rica é a camada imutável. O campo `palette` habilita uma camada de acessórios indexada, que pode ser alterada com o comando original de patch. A projeção RGBA usa alpha straight e composição source-over. O original guarda RGB invisível e metadados de cor. A derivada de preview assume sRGB para exibição e registra que não processou ou reteve o ICC.

O plano de pintura `scene paint` aceita até 2048 px por eixo, limitado a 3 Mi pixels. Use `base_rect` para recorte exato, camadas RGBA/indexadas, stencil nativo, escala inteira e chaves de posição. Os polígonos de `materials` definem IDs, recortes e buracos em coordenadas nativas. A última matéria com máscara ativa tem precedência. Os passes `reflections` e `lights` recebem alvos específicos. Reflexo não é física de fluido e a oclusão luminosa usa raios 2D sobre máscaras. Os passos de intensidade são configuráveis, com cor de luz em espaço linear. Faça antes/depois com a fonte e a imagem final. Reveja `materials.png`, `light.png`, `shadow.png` e `reflections.png` separadamente.

A UI permite locais ancorados ao início, centro ou fim, restrições de orientação, ícones, painéis de 9 fatias, textos com variáveis, alinhamento e quebra. Os elementos logo e capa podem ser reusados no estúdio e registrados pelo mesmo pipeline. O rig opcional vincula vértices a até quatro ossos por pesos normalizados, verifica triângulos e troca para uma cel corretiva se a área projetada virar, colapsar ou esticar demais.

`build explain` verifica um grafo explícito de IDs, arquivos, configurações e dependências. A chave canônica inclui os hashes das dependências. O índice de fingerprint é relocável. Os bundles de `atelier run` continuam produções explícitas. A CLI ainda não reutiliza automaticamente artefatos renderizados em todo o grafo.

O EDL continua aceitando corte e dissolve 1.0. Para cruzamento vivo use `"transition":"crossfade","fade_ticks":8,"handle_policy":"reject"`. Os últimos quadros já editados do plano anterior terminam no `out` exclusivo; o handle começa no próprio `out` e avança junto com o novo take. O comprimento total permanece a soma dos trechos escolhidos. A mesma janela alimenta master e stems. `handle_policy:"cut"` permite fallback registrado.
