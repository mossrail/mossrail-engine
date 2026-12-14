# Concept art para agentes (SG-78)

A ferramenta mantém a geração fora da engine: o agente exporta um trabalho
JSON para ImageGen ou para outro gerador que aceite/entregue PNG local. Nenhuma
conta ou chave é obrigatória para executar a engine ou repetir a validação
offline. A ferramenta não invoca o gerador, nem lê credenciais. O executor
externo usa o prompt e referência exatos, então devolve um PNG e um registro
de procedência. Os hashes vinculam as imagens revisadas ao trabalho.

```sh
D=fixtures/studio-grade/concept
T=tools/mossrail_studio_concept.py
python "$T" plan --input "$D/sheet-job.json"
python "$T" select --input "$D/sheet-selection.json" --zip > /tmp/estudo.zip
python "$T" region --input "$D/scarf-edit.json" --zip > /tmp/cachecol.zip
python tests/acceptance_studio_concept.py
```

O primeiro pacote exporta apenas o candidato escolhido, com nove PNGs
decupados sem interpolação e relatório de ambas as candidatas. O segundo
compõe a edição sob máscara binária (preto = original, branco = editado)
e comprova igualdade RGBA de todos os pixels fora dela, inclusive RGB de
pixels transparentes. Uma máscara é dado de controle, não uma ilustração.
O teste usa uma folha de concept com personagem, expressões, figurinos e
ambiente e um segundo trabalho real de alteração de cachecol. A avaliação
automática mede escala, não identidade semântica; as diferenças de pose e
figurino são examinadas por agente. Os conceitos não foram promovidos a
sprites nativos nem publicados no jogo.
