# Catálogo de localização nativo Mossrail
O C++ pode carregar, trocar a língua por consulta e reexportar o envelope JSON v1 do catálogo Web sem rede, Node ou ICU em produção. O catálogo é somente de leitura depois de validado. A suíte de interoperabilidade usa Node para exportar e reler um catálogo real.

```cpp
#include "core/localization_native.hpp"
using namespace pixel::localization;
auto strings = Catalog::load("data/translations.json");
auto msg = strings.resolve("pt-BR","seeds",{{"count",2.0}});
if (!msg.locale) { /* não há mensagem para o ID em nenhuma tradução aplicável */ }
// msg.text: UTF-8; msg.locale: tag da tradução usada;
// msg.missingArguments: lista deduplicada em ordem de descoberta.
auto clip = strings.asset("ja-JP","intro"); // caminho relativo; não abre a mídia
auto qa = strings.audit("en");             // chaves ausentes/extras e parâmetros divergentes
auto portable = strings.document();        // envelope v1 normalizado
```

- O carregamento usa o leitor JSON do motor e recusa arquivo superior a 8 MiB, chaves JSON duplicadas, UTF-8 inválido, versões desconhecidas, caminhos de mídia não relativos e catálogos com registros inválidos. Aceita até 128 línguas, 16.384 entradas por dicionário, chaves de até 128 bytes, formas de texto de até 16.384 bytes e saída resolvida de até 256 KiB. A chamada `parse(Json)` destina-se a documentos já decodificados/validados como JSON pelo chamador.
- O fallback tenta a tag exata, a tag sem extensões, idioma-escrita inferida, idioma base compatível, variantes da mesma escrita (fallback regional primeiro e depois ordem de tag) e o fallback final configurado. A seleção da chave é independente da melhor língua disponível. As tags aceitam formas BCP 47 modernas comuns; não há aliases, registro IANA ou regras completas de likely-subtags. Chinês tradicional/simplificado é distinguido explicitamente. `rightToLeft()` retorna metadado de direção, não renderiza ou reordena glifos.
- Formas de plural cobrem inglês por padrão, português (incluindo a diferença PT), francês, árabe, russo, ucraniano, japonês, chinês e coreano em cardinalidade com operandos numéricos. Outras línguas usam `one` para 1 e `other` para os demais números. Números usam um formato simples sem separador de milhares; árabe usa algarismos árabe-índicos, exceto com `-u-nu-latn`. Nem os plurais, nem os formatos são uma implementação CLDR/Intl integral.
- Placeholders aceitam nomes ASCII `[A-Za-z0-9_]+`. Valores são texto ou `double`; no pseudolocale `en-XA`, vogais ASCII da parte literal são acentuadas e duplicadas e o resultado recebe delimitadores. Não se alteram parâmetros interpolados. O catálogo nativo não aplica NFC nem faz formatação de moeda, calendário, data, fuso ou unidade.
- Este módulo não liga ainda os catálogos aos componentes de UI, não desenha fontes, não mede clipping, não implementa shaping ou bidi, não troca mídia sem um consumidor e não muda a política de arquivos ou empacotamento. O controlador do jogo deve enviar o texto resultante a um renderer Unicode/bidi e resolver caminhos de mídia usando o seu carregador de recursos.

## Testar
```sh
python3 tests/localization_native.py
```
A prova compila C++20, carrega um JSON emitido pela biblioteca Web, verifica seleção, caracteres japoneses, RTL, plurais, interpolação, auditoria, validações e limites, reexporta e verifica que a biblioteca Web aceita o envelope com dados idênticos. Para integração, compile `core/localization_native.cpp` ao lado de `parsers/data.cpp`; o alvo nativo principal já coleta `core/*.cpp`. O runtime portátil e os leitores de mídia continuam independentes.

O executável compilado expõe as mesmas operações diretamente:

```sh
build/engine localization validate data/translations.json
build/engine localization audit data/translations.json pt-PT
build/engine localization resolve data/translations.json pt-BR seeds args.json
build/engine localization asset data/translations.json ja intro
```

`args.json` aceita um objeto com argumentos de texto ou número. A CLI
devolve JSON; uma chave ausente resulta em `locale:null`, mídia ausente
em `path:null`. Uma resposta de erro não mistura diagnóstico com stdout.
