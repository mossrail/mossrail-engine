# Animação corporal avançada (SG-85)

```sh
J=fixtures/studio-grade/motion/courier-pickup.json
python tools/mossrail_studio_motion.py --job "$J" --zip > /tmp/courier-pickup.zip
python tests/acceptance_studio_motion.py
```

O replay técnico de 24 ticks faz a viajante alcançar um objeto de um
pedestal, carregá-lo e soltá-lo. A saída inclui as poses/timings nativos
e capturas da personagem com o objeto. O banco classifica variantes
pela velocidade e pelo horizonte de trajetória e a grade 2D mistura
os quatro pontos. O deslocamento autoral da raiz usa smoothstep com
velocidade zero nos extremos; o balanço do pé usa arco e transferência
de apoio em coordenadas mundiais, antes de resolver o IK de dois elos.
O alvo da mão só abre o encaixe quando o alcance cabe na tolerância.

O motor nativo reamostra o clipe resultante e renderiza skinning CPU.
A auditoria compara FK sem correção e FK/IK no mesmo caminho. Também
mede aceleração, apoio e centro de massa aproximado por pesos autorais
nos ossos. A recuperação usa um ragdoll de dois elos no braço livre.
Não é um solver corporal/rigid-body completo; a oclusão do objeto usa
envelope AABB e a soltura preserva seu último estado, sem dinâmica
balística. É replay de interação em maquete técnica, não um controlador
instalado no jogo.

Caso aceito: 24 amostras; IK removeu cerca de 15 cm de deslizamento
observado sem correção e manteve a mão no alvo; sem penetração de piso
medida. Encaixe no tick 10, soltura no 17. A checagem usa um único
cenário curto para reunir essas evidências.
