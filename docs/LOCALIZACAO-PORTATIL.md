# Localização no player portátil (§40)

O pacote localizado é um segundo HTML offline. Reutiliza byte por byte o WASM
verificado de uma exportação Mossrail e não altera a base, a cena ou o editor.
Trocar o idioma atualiza a interface Web e a mídia sem reiniciar ou espelhar os
controles. Não traduz automaticamente sprites, textos desenhados no canvas ou
conteúdo sem chaves de tradução.

## Empacotar e trocar idioma

Parta de uma exportação de `tools/build_portable_runtime.py` com
`index.html` e `IDENTIDADE.json`. Em `MEDIA_ROOT`, mantenha os caminhos
relativos declarados no catálogo. Use um destino novo com pasta pai existente.

```sh
D=$(mktemp -d)
python3 tools/portable_runtime/package_localization.py "$BASE_DIR" \
  --catalog "$CATALOGO" --media-root "$MEDIA_ROOT" --out "$D/jogo-localizado.html"
```

Abra o HTML local e troque em **Idioma**. **Pseudo · en-XA** alonga o texto
sem alterar argumentos interpolados. O relatório JSON traz hashes do HTML,
catálogo, WASM e mídia. Hashes verificam os bytes, não a autoria. O painel usa
as chaves `image`, `audio` e `video`, com PNG, WAV PCM e WebM locais.
Áudio e vídeo exigem ação da pessoa. Limites: JSON de 256 KiB e até 8 MiB
e 128 caminhos de mídia. A decodificação depende dos codecs do navegador.

## Catálogo e revisão

```json
{"version":1,"fallback":"pt-BR","locales":{"pt-BR":{"ui.language":"Idioma","demo.plural":{"one":"{count} luz","other":"{count} luzes"}},"ja":{"ui.language":"言語","demo.plural":{"other":"{count} 個"}}},"assets":{}}
```

Mensagens UTF-8 usam chaves estáveis, texto literal e marcadores nomeados como
`{count}` e `{value}`. Categorias de plural: `zero`, `one`, `two`,
`few`, `many` e `other` (obrigatória). O navegador formata plurais,
números, datas e moedas com Intl. O fallback procura variantes compatíveis
antes do idioma-base configurado. `en-XA` é reservado. O HTML aplica
`lang` e `dir` e usa as fontes disponíveis no sistema; árabe e CJK são
renderizados pelo navegador, não por um novo rasterizador nativo.

No console, `MossrailLocalizedRuntime.inspect()` lista chaves e argumentos
ausentes, fallbacks, mídia e medidas de clipping. Teste em cada idioma e
largura; a medição cobre as caixas auditadas, não texto no canvas nem todo
recorte por ancestral. `MossrailLocalizedRuntime.setLocale('ja')` também
permite troca por script. A verificação emula telas móveis, não um telefone
físico.

## Trocar arquivos com tradução

```sh
python3 tools/mossrail_localization_exchange.py export "$CATALOGO" --out "$D/traduzir.csv"
python3 tools/mossrail_localization_exchange.py import "$D/traduzir.csv" \
  --fallback pt-BR --out "$D/revisado.json"
```

No CSV, preserve cabeçalho, tipos de linha, categorias e o prefixo `j:`
com string JSON nas células de texto. Isso preserva Unicode, aspas, quebras
de linha e texto que começaria como fórmula. Use o fallback declarado.
Valide o JSON reimportado abrindo um novo pacote. O conversor não sobrescreve
originais. A fachada Web não altera a interface do editor nem torna o player
nativo capaz de reproduzir mídias ou moldar glifos.
