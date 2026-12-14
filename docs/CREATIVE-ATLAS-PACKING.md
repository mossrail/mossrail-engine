# Atlas e spritesheets determinísticos

`python tools/mossrail_creative_atlas.py --job fixtures/studio-grade/mossatlas/ronda-atlas.json --zip > atlas.zip` empacota recortes manuais ou componentes de alfa 4-conexos, no grid nativo. O recorte por componente não agrupa acessórios separados; para sprites com ilhas use recorte manual. A receita fixa os PNGs por SHA e escolhe MaxRects ou skyline.

Cada slot declara região original, trim, pivô nativo, retângulo no atlas, pivô de atlas, orientação e SHA de origem. O trim preserva RGB oculto sob alfa zero para permitir reconstrução completa. Rotação opcional é de 90° sem reamostragem. Extrusão copia texels das bordas e cantos; padding é espaço transparente separado que não compartilha slots. O teste confere a proteção na resolução base, não garante ausência de bleeding com mipmaps arbitrários.

`python tests/acceptance_creative_atlas.py` reempacota os dois algoritmos, verifica ZIP/PNG, pivôs e reconstrução exata de recortes manuais e automáticos, inclusive RGB transparente, e compara SHA dos builds repetidos.
