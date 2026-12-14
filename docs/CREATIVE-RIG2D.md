# Rigging 2D

`python tools/mossrail_creative_rig2d.py --job fixtures/studio-grade/rig2d/harpia-plant.json --zip > harpia.zip` prepara um rig existente em área temporária, audita vínculos, partes, pivôs e pesos, adiciona chaves e posa ambos os casos FK e IK usando a engine nativa. Usa a arte da Harpia já existente; não redesenha personagem. O fixture tem 9 ossos, 8 partes e uma malha de asa com vértices que recebem de 1 a 2 pesos.

As expressões do recorte são poses de asa (alerta, atenção, freio e recolhida), com troca de sprite na última. Os limites de ângulo e continuidade são dados do contrato. No recorte de 12 amostras, a garra deslizaria mais de 6 px em FK; a restrição fixa reduziu o desvio numérico para menos de 0,000001 px na mesma trajetória. As distâncias dos ossos não mudaram. A prévia oeste é o reflexo horizontal da pose leste; não demonstra um segundo rig nem uma arte exclusiva por direção.

O ZIP traz as entradas do runtime e o comando de repetição. `python tests/acceptance_creative_rig2d.py` reabre a exportação em outro diretório, roda a engine novamente e compara a prova. Este recorte não é avaliação de naturalidade da animação por artistas.
