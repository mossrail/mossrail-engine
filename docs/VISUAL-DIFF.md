# Gate de referência visual PNG

Compara dois PNGs estáticos sem conversão espacial ou escrita de imagens.
Aceita qualquer saída PNG do jogo/editor, desde que o cenário, câmera,
resolução e momento do baseline sejam comparáveis. Depende de Python e
Pillow; a comparação não precisa do motor carregado nem da rede.

```sh
workspace="$(mktemp -d)"
cp docs/evidence/scene-visual-clareira.png "$workspace/base.png"
build/engine scene-visual render demos/scene-visual/clareira.json \
  --out "$workspace/current" --time-ms 600
python3 tools/mossrail_visual_diff.py --root "$workspace" \
  --reference base.png --candidate current/frame.png --expected-size 480 270
python3 tests/test_mossrail_visual_diff.py build/engine
```

O resultado JSON (`mossrail.visual-diff/v1`) registra o SHA-256 dos arquivos,
as dimensões, a política e as métricas. **0** significa aceito, **1** imagem
comparável que não atende à política (inclui resolução divergente), **2**
erro de input, formato ou leitura. Caminhos são relativos à mesma raiz;
não são seguidos links, e há os mesmos limites por arquivo da auditoria de
arte: 16 MiB codificados, 4 Mi pixels e até 4096 px por eixo.

## Critérios

- `--expected-size W H` fixa a resolução de ambos. Dimensões distintas
  impedem qualquer comparação de pixels, sem resize, padding ou clipping.
- Compare em RGBA de 8 bits, sem aplicar perfis ICC, premultiplicação ou
  composição sobre um fundo. Codificações PNG distintas podem representar
  os mesmos pixels. O modo padrão `straight` compara os quatro canais,
  mesmo quando alpha é zero. Em `--alpha-mode visible`, ignore valores RGB
  somente quando ambos os pixels têm alpha zero; uma alteração de alpha
  continua contando o respectivo delta.
- `--rgba-tolerance R G B A` define o delta absoluto aceitável, inclusivo,
  por canal (0–255). Um pixel que ultrapassa um ou mais canais conta **uma**
  vez para `--max-pixels`; as contagens por canal são independentes.
- Também é necessário respeitar `--max-ppm` (partes por milhão). Por
  exemplo, 10000 ppm seria 1%. O gate compara a proporção exata em inteiros;
  a métrica de ppm é arredondada para cima para leitura. Ambos os
  orçamentos valem 0 por padrão: para admitir pixels fora da tolerância,
  configure **ambos**.
- O retângulo `over_tolerance_bounds = [x0,y0,x1,y1]` usa pixels nativos
  x/y a partir de zero, lado direito e inferior exclusivos. Sem pixels
  excedentes, vale `null`; com eles, o relatório inclui também o primeiro
  pixel em ordem de leitura com as duas amostras RGBA. Não emite heatmap
  nem PNG de diff.

## Prova existente e limites

O render nativo da Clareira a 600 ms compara exatamente com o golden
480×270. O teste usa os mesmos assets e troca somente o instante para
0 ms; detecta 4808 pixels (37099 ppm arredondados para cima) no retângulo
`[105,110,376,181]`. A configuração de câmera de uma cópia temporária
também passa de 480 a 478 px: o gate acusa resolução e recusa resampling.
Outros controles medem alpha, tolerância por canal, casos inválidos e
limites de acesso com imagens de teste descartáveis. Nenhum asset foi
criado ou modificado para entrega.

Aceitar PNGs de vários renderizadores não prova equivalência entre eles.
A prova acima é Linux nativo; a validação em outras plataformas precisa
capturar o mesmo cenário de forma independente. A comparação não diagnostica
sozinha texto cortado, fonte ausente, sobreposição intencional, safe areas,
geometria ou qualidade artística.
