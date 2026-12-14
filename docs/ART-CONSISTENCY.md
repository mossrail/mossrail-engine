# Gate de consistência de arte PNG (v1)

Audita arquivos PNG estáticos ou sprites PNG já embutidos no export da Mesa.
Não gera arte, não altera arquivos e não acessa rede. Usa Pillow para decodificar
RGBA e o mesmo leitor seguro do inventário de assets para caminhos locais.

```sh
python3 tools/mossrail_art_check.py --root . --manifest fixtures/art-consistency/clareira.json
python3 tests/test_mossrail_art_check.py
```

O CLI imprime um relatório JSON ordenado e sem timestamps
(`mossrail.art-check/v1`). Retorno 0 se tudo passa; 2 se há violações ou
manifesto/argumentos inválidos. Cada asset traz dimensões físicas, contagens de
alpha e RGB, SHA-256 dos bytes PNG e, quando há violação de paleta, a primeira
coordenada fora da lista (x/y a partir de 0) e o número de pixels afetados.
Nenhum metadado ou pista força correção automática.

## Manifesto

- Raiz: `version: 1`, `profiles` (nomes → regras) e `assets` (lista de
  arquivos/IDs).
- Perfil: `frame: [largura, altura]` em pixels lógicos, `scales` com
  multiplicadores inteiros permitidos (1 a 8), e `origins` permitidas.
  `frames` é opcional (1 por padrão), com quadros de igual tamanho na
  horizontal. Para uma escala s, a folha PNG mede
  `[frame[0] * frames * s, frame[1] * s]`. Não inferimos se os pixels
  repetem blocos de s×s; o gate não verifica filtro de reescala.
- Perfil opcionalmente declara `alpha`: `opaque` (tudo alpha 255),
  `cutout` (área clara e área visível, sem alpha intermediário),
  `sprite` (área clara e visível, semi-transparência permitida) ou
  `any` (padrão). `max_colors` conta RGBs distintos dos pixels com alpha
  maior que 0; `palette` limita exatamente esses RGBs a uma lista
  `#RRGGBB`, sem tolerância. O RGB de pixels totalmente transparentes é
  ignorado.
- Asset: `path` relativo ao projeto, `profile` e `provenance`.
  `path` aponta a um PNG ou, com `sprite` informado, a um JSON de cena v1
  e ao id em `visual.sprites`; o tamanho/contagem de quadros declarado pela
  cena também precisa coincidir. Data URLs só podem ser PNG base64.
- Procedência: `origin` segue o vocabulário do inventário (`authored`,
  `generated`, `licensed`, `user-supplied`, `derived`), `source` é uma
  referência declarada para revisão humana, e `sha256` fixa os bytes PNG.
  O gate não prova autoria, licença, veracidade da origem ou autorização para
  redistribuir; combine com o inventário/licenças e revisão humana.

Os relatórios contêm apenas metadados calculados e nomes do projeto, nunca o
PNG nem a URL embutida. Há limites de 128 perfis e entradas, arquivo de
16 MiB (manifesto de 1 MiB), 64 MiB lidos no total, 4096 pixels por eixo,
4 Mi pixels por imagem e 16 Mi pixels no total. Caminhos ligados, com
componentes relativos a pai ou arquivo não regular são rejeitados.

## Prova local

A fixture registra os três PNGs existentes na cena demonstrativa da Clareira,
sem editar esses PNGs nem o documento exportado da Mesa. São materiais da
prévia local autorizada do Trinca de Barro (ver `SCENE-VISUAL.md`), não uma
nova geração ou autorização de publicação.

| Sprite | Folha | RGBs visíveis | Pixels alpha 0 / intermediário / 255 |
| --- | --- | ---: | --- |
| Fundo original | 480×270 | 122 | 0 / 0 / 129600 |
| Onça | 672×128 | 3833 | 78668 / 7299 / 49 |
| Batedora | 672×128 | 5766 | 72679 / 13313 / 24 |

O teste roda o CLI real duas vezes e verifica saída idêntica e bytes
inalterados; testa regressões de escala, alpha, orçamento/paleta, hash e
origem no mesmo ativo, descobre metadado divergente na cena, valida PNG avulso
e rejeita imagem inválida, manifesto ambíguo e caminhos indiretos/inseguros.
Os perfis de exemplo são limites retrospectivos dos materiais existentes,
não novos critérios de aceitação estética. A avaliação humana de direção,
proporção, contraste, iluminação e materiais continua necessária. Não há
checagem de texturas HDR, shaders ou mídia GLTF/Web; nem integração automática
no importador ou editor nesta fatia.

## Silhueta e ancoragem de quadros

O perfil pode declarar `pose` com `min_alpha` (1–255, inclusivo),
`safe_margin` em pixels lógicos e `min_support_pixels` em pixels lógicos
por quadro. O gate divide a folha horizontal sem reamostrar, conta os
pixels no limiar e mede a caixa `[x0,y0,x1,y1]` de cada quadro, com
extremos máximos exclusivos. As margens são aplicadas aos quatro lados;
o limite de área é multiplicado pelo quadrado da escala. Um quadro vazio
falha mesmo se outro quadro tiver muita área.

Um perfil de poses **apoiadas no chão** pode incluir `max_baseline_error`
em pixels lógicos. Nesse caso, a borda inferior da máscara é comparada com
o `pivot[1]` do sprite na cena, em pixels físicos. O CLI exige um pivô
legível; para PNG avulso use o perfil sem essa regra. Não use essa
verificação em ações nas quais o sprite deva sair do chão; uma caixa não
distingue pé de cauda, roupa ou objeto. A regra informa risco de
recorte/deriva, não comprova qualidade de animação.

Na demo existente, as oito poses apoiadas de Onça e Batedora
(4 por personagem) tiveram `y1 = 106` com alpha ≥128, igual ao pivô da
cena. O menor suporte foi 1.385 pixels (Onça, quadro 1) e a menor
margem, 22 pixels por baixo. As regressões movem o pivô sem editar
o PNG, apertam margens/área e exigem testemunho por quadro. Nenhum
asset foi desenhado ou recodificado para validar este gate.
