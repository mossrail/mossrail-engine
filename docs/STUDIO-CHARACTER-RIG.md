# Personagem técnico e rigging 3D (SG-83)

```sh
J=fixtures/studio-grade/rig/courier-rig.json
python tools/mossrail_studio_rig.py --job "$J" --zip > /tmp/courier-rig.zip
python tests/acceptance_studio_rig.py
```

O fixture bípede usa caixas de blockout, hierarquia de juntas em metros,
limites explícitos de rotação por junta e pesos interpolados entre
parent/child. O motor amostra quaternions e aplica skinning linear em CPU.
O retarget reaplica rotações locais ao bind-alvo, com alongamento assimétrico
em relação ao tronco (pescoço e antebraços), e desloca a forma de repouso
alvo conforme os pesos. Não faz correspondência automática entre rigs
arbitrários.

Olhos, cabelo, cachecol e luva compartilham sockets e transformações
afins mundiais de seus ossos. A variante autoral seleciona cabelo ou
capuz; as expressões somam pesos por morph e o corretivo da roupa
responde à rotação. Para cada morph, o resultado do skinning nativo de
uma cópia com deltas é combinado linearmente com o resultado-base; não
se afirma suporte do parser C++ a um campo `morphs`. O exemplo prova a
infraestrutura de um blockout, não um modelo final nem simulação
de cabelo e tecido.

O teste exporta duas vistas iguais para cada LOD e mede IoU das
silhuetas rasterizadas. Também distingue interseção entre triângulos,
toque e superfícies coplanares em pares explicitamente escolhidos.
As poses de estresse disparam cruzamentos e não são aprovadas para uso
em produção. O teste não detecta contenção volumétrica total ou assume
ausência de falhas em peças não verificadas. O limite articular rejeita
o pedido fora da faixa; não é um solver físico.
