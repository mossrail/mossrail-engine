# Pipeline local de assets (§36)

O comando recebe um plano JSON `mossrail.asset-build/v1` com perfil e até 64
assets. Use os bytes originais e o SHA-256 de cada fonte. O plano não abre
URLs nem executa comandos sugeridos pelo asset. Um arquivo Git LFS que ainda
é apenas o ponteiro gera diagnóstico, sem fazer pull automático.

```sh
./mossrail asset-build --plan meu-projeto/asset-plan.json --cache asset-cache
./mossrail asset-build --plan meu-projeto/asset-plan.json --cache asset-cache \
  --emit personagem --artifact thumb.png > personagem-preview.png
```

O caminho do plano, fontes e cache é relativo ao workspace. O cache é criado
com modo 0700, deve ficar fora dos diretórios ou caminhos de fonte declarados
e nunca substitui originais. Uma pré-verificação confere todos os hashes,
folhas de dependências e tipos antes de conversões. Durante a inspeção,
referências locais suportadas em modelos e mapas devem corresponder a fontes
fixadas como dependências diretas. Os conversores não abrem essas referências. Cada chave inclui a
receita, o SHA da fonte, perfil, versão do conversor e chaves das dependências.
Quando o arquivo muda, reveja e atualize seu pin: o próximo lote refaz apenas
a fonte e seus dependentes. Arquivos iguais, com a mesma configuração e
dependências, compartilham o mesmo derivado. Entradas adulteradas são
rejeitadas, não consideradas cache hits. O cache é verificável e local, não
um sistema de autenticação contra processos do próprio UID.

O perfil declara `platform` (desktop, web, android ou server), `max_image_edge`,
`thumb_edge`, `compression` PNG e `audio_rate`. Cada asset declara
`id,path,sha256,kind,deps,license,origin,author`; `format` opcional seleciona
somente extensão equivalente na lista permitida. Origem, licença e autor
são declarações explícitas no relatório, não uma auditoria jurídica.
Não são aceitos scripts de importação vindos do projeto: os adaptadores
e saídas são definidos no código, com contratos restritos.

| Tipo | Importação e saída |
|---|---|
| Imagem | PNG, JPEG, WebP, BMP, TGA, TIFF e DDS estáticos via Pillow. RGBA PNG sem reduzir a imagem principal; thumbnail nearest-neighbor em arquivo separado. |
| Áudio | WAV, Ogg, FLAC, MP3 e Opus via FFmpeg local. WAV PCM16 mono/estéreo no rate do perfil, com medidas de canais, duração e amostras. |
| Vídeo e fontes | MP4/WebM preservados após checagem de contêiner e dimensões; TTF/OTF preservadas após checagem da estrutura e métricas. Não há renderização de vídeo, fonte ou teste de reprodução por plataforma. |
| Dados e mapas | JSON, TOML, YAML e CSV para JSON; TMX e LDtk verificam o recorte de metadados e referências aceito. |
| Modelos | OBJ, glTF e GLB têm inspeção estrutural limitada e preservam os bytes; a checagem não equivale a suporte no renderer. |

Cada recibo tem SHA-256, bytes de entrada/saída, dimensão e memória estimada
quando disponíveis. O relatório indexa blocos de 64 KiB; `--emit` escreve
nesses blocos no stdout. O verificador lê entradas do cache por artefato
dentro de um limite fixo: não é um streamer de texturas do runtime. Para
bundles determinísticos e extração sem sobrescrever, use
[Scene Bundle](SCENE-BUNDLE.md) e [Bundle Verify](SCENE-BUNDLE-VERIFY.md).
Para inventário e trilha de assets, use [Asset Inventory](MOSSRAIL-ASSET-INVENTORY.md).

Limites: 8 MiB por fonte, 64 MiB total, 128 MiB de derivados por lote,
16 MiB por entrada de cache, máximo de 60 segundos para mídia. Extensões
fora da lista, formatos vetoriais não rasterizados, fontes WOFF2,
texturas HDR/KTX2/EXR, modelos USD/FBX e animações BVH não ganham suporte
implícito por serem encontradas no inventário.
