# Vestuário, cabelo e movimento secundário (SG-87)

```sh
J=fixtures/studio-grade/secondary/courier-gust.json
python tools/mossrail_studio_secondary.py --job "$J" --zip >/tmp/courier-gust.zip
python tests/acceptance_studio_secondary.py
```

O replay de 34 poses nativas move os pontos de pin da capa e os
encaixes das cadeias de cabelo/acessório sob rajadas de direções
opostas. O preset de capa integra passo fixo Verlet e resolve
restrições explícitas de distância de estiramento, cisalhamento e
flexão, com esferas de colisão movidas pelas juntas. As cadeias
independentes mantêm os comprimentos e podem testar colisores
esféricos. O relatório mede resíduos, deslocamento por tick, custo
em operações e tempo no host para ajudar a escolher um LOD.

A faixa baixa faz menos subpassos/iterações e tem menos vértices;
o fallback mobile segue o encaixe em pose rígida sem solver.
Não se afirma validação física em aparelho, colisão contínua,
autocolisão ou ausência de clipping contra uma malha arbitrária.
O teste mede penetração contra as esferas autoradas.

O bake `MSB1` começa com quatro bytes de assinatura, contagem
de frames u16 e pontos por frame u16 em little-endian, seguidos pelos
XYZ i32 little-endian em milímetros. A operação entrega os PNGs de
prévia e cache reproduzível com SHA de cada série; a quantização tem
erro máximo de meio milímetro por componente. Não é um driver móvel
nem uma animação já implantada no jogo.
