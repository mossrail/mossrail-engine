# MossPaint

`python tools/mossrail_creative_paint.py --job fixtures/studio-grade/mosspaint/graded-stack.json --zip > pintura.zip` executa uma pilha de filtros sem editar a imagem fonte. A pilha e todos os inputs referenciados são fixados por SHA; cada camada pode ser ligada/desligada e tem máscara própria. O ZIP traz fonte, receita, prévias e um array float32 linear. Alterar a receita e reexecutá-la não encavala o processamento na origem.

Operações: curvas, níveis, exposição, balanço, gradiente, blur separável, convolução, sharpen, morfologia, mediana, clonagem e healing por compensação local de cor. A composição HDR usa alfa premultiplicado internamente e preserva valores maiores que 1 (até 64 no documento); a prévia oferece recorte ou Reinhard. Soft proof usa LittleCMS com perfil pinado, ou sRGB no teste de referência, sempre mantendo alfa. Não equivale a uma prova de impressão em dispositivo calibrado; o healing é um corretivo local, não um inpainting generativo.

`python tests/acceptance_creative_paint.py` compara o kernel separável com uma matriz analítica, verifica a fonte byte a byte, 24 pixels protegidos, reparos localizados e valores HDR acima de 1.
