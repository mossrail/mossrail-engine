# Modificadores não destrutivos

`python tools/mossrail_creative_modifiers.py --job fixtures/studio-grade/modifiers/ordered-modifiers.json --zip > modificadores.zip` avalia um grafo local de objetos-fonte e pilhas ordenadas. O worker Blender background aceita somente parâmetros tipados: espelho, array, solidify, bisel, subdivisão, lattice, bend, twist, shrinkwrap e decimação. Um nó desabilitado propaga a malha anterior. A fonte não é escrita.

A chave do cache inclui a configuração, geometria anterior e alvo de projeção quando houver. No teste, trocar a fonte invalida a cadeia afetada e reaproveita a projeção independente. O teste executa também uma avaliação fria e congela apenas o bisel, mantendo os modificadores seguintes editáveis; os três resultados coincidem. A execução rejeita dependências cíclicas antes de chamar Blender. O cache do experimento é local ao processo, não um banco persistente compartilhado entre execuções.

`python tests/acceptance_creative_modifiers.py` confere os dez tipos, topologia/UV, preservação de fonte, cache, aplicação seletiva e redução de 1.728 para 1.382 triângulos equivalentes no recorte de teste.
