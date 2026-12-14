# Catálogos de localização Web (versão 1)

O runtime Web consome catálogos UTF-8 como dados. Não incorpora tradutor,
chamadas de rede nem interpretação de HTML. Apresente o resultado com
`textContent`. O [C++ também lê esses catálogos](localization_native.md); as UIs e o carregador de mídia nativos ainda não o consomem.

```js
const {catalog, importCatalog} = require('./tools/game-systems-web-runtime');
const l = catalog({fallback:'pt-BR', locales:{
  'pt-BR':{seeds:{one:'{count} semente', other:'{count} sementes'}},
  en:{seeds:{one:'{count} seed', other:'{count} seeds'}}
},assets:{'pt-BR':{intro:'audio/pt-BR/intro.ogg'}}});
l.text('en-GB','seeds',{count:2});               // "2 seeds"
l.asset('en-GB','intro');                        // "audio/pt-BR/intro.ogg"
l.resolve('en','unknown').missing;               // true
l.audit('en').missing;                           // []
importCatalog(l.exportJSON()).select('en-GB');   // "en"
```

No navegador as funções são as mesmas via `OficinaGameSystems`. Tags BCP 47
são normalizadas com Intl. O fallback tenta a variante exata, a mesma tag sem
extensões, a escrita inferida, o idioma base compatível, variantes do mesmo
idioma e escrita em ordem estável (priorizando o fallback ali), e por fim o
fallback configurado. O próximo dicionário também é consultado quando falta
uma chave. Regras de plural vêm da língua em que a mensagem foi encontrada:
o argumento `count` deve ser um número finito e é formatado no idioma
solicitado quando interpolado; as formas usam as chaves
`zero/one/two/few/many/other`, com `other` obrigatória. Argumentos ausentes
são mantidos no texto e listados em `resolve().missingArguments`. Um ID
desconhecido aparece como texto com `missing: true`.

Número, data e moeda seguem Intl/ICU disponíveis na plataforma. Use
`number(locale, value, options)`, `date(locale, epochMs, options)` e
`currency(locale, value, 'BRL')` ou argumentos tipados `{type:'number',value}`,
`{type:'date',value}`, `{type:'currency',value,currency:'BRL'}` nos marcadores.
Valores de data devem ser datas JS ou timestamps em milissegundos; use UTC
por padrão ou forneça `options.timeZone`.

- `exportJSON()` ordena chaves e produz um envelope versionado com
  `version/fallback/locales/assets`. `importCatalog(json)` aceita somente a
  versão 1; `audit(tag)` compara entradas e conjuntos de marcadores com a base.
  Não há importador CSV/XLIFF nem inferência de intenção de tradução.
- `asset(tag, id)` retorna um caminho relativo de imagem, áudio ou vídeo,
  ou `null`. O jogo é responsável por conferir que o arquivo foi empacotado
  e carregá-lo; esta API não baixa, decodifica, toca ou gera conteúdo.
- `select('en-XA')` aciona pseudolocalização expansiva da língua base,
  preservando marcadores e valores interpolados. Use o idioma real do texto
  no atributo `lang`, e `direction(tag)` para `dir`. O navegador lida com
  Unicode e shaping e usa as fontes do ambiente; não distribuímos fontes.
- `textOverflow(element)` retorna excesso horizontal/vertical em CSS pixels,
  com `clipped` quando uma caixa sem scroll declara overflow oculto ou clip.
  Elementos ocultos ou desconectados retornam `null`. Não mede cortes por
  ancestrais, clip-path, desenho em Canvas ou fontes ainda carregando.
- No jogo Trilha de sementes, português, inglês, árabe e pseudo podem ser
  alternados sem reiniciar a partida. Os controles espaciais permanecem LTR.
  A prova usa a interface já existente e não cria imagens ou assets de arte.

Testes: `node tests/localization.cjs`, `node tests/game_systems.cjs` e o
[teste Chromium com toque emulado](../GAME-SYSTEMS.md). A aceitação integral
do tópico 40 também precisa de runtime nativo, catálogo de fontes e prova de
fallback/shaping em múltiplas plataformas, empacotamento e troca de mídia
real, e QA de clipping de UI e legendas fora da DOM.
