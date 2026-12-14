# Responsividade e feedback (SG-90)

```sh
python tools/mossrail_studio_feel.py --job fixtures/studio-grade/feel/courier-feel.json --zip >/tmp/feel.zip
python tests/acceptance_studio_feel.py
```

O controlador determinístico usa snapshots e janelas em ticks, aceleração
e desaceleração com curva selecionável e varredura do apoio unidirecional.
O A/B reaplica as mesmas entradas; o perfil assistido recupera o salto
logo após a borda e o salto pedido três ticks antes do pouso. A fila de
fantasia mede comando até início e até quadro ativo, consome cada press
uma vez e limita cancelamento a janelas explícitas.

O outro trecho usa os eventos reais da arena: verifica hitstop no
relógio de apresentação, áudio não silencioso na amostra esperada,
shake e squash/stretch com amortecimento e ausência no modo reduzido.
O adaptador de vibração foi testado com API injetada, não em celular
físico. O playtest foi um replay A/B de script, não pesquisa com pessoas
nem latência física entre toque e tela.
