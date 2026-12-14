# Terreno 3D regional headless

```sh
./mossrail world-stream run --plan fixtures/open-world/regions.json
./mossrail world-stream run --plan fixtures/open-world/regions.json --format checkpoint
make test-open-world
```

O plano `mossrail.open-world/v1` usa coordenadas inteiras globais. Regiões de 8 ou
16 células compartilham seus vértices de borda. A câmera escolhe regiões por
distância de Chebyshev e desempate por coordenada, com orçamento explícito.
Carga, descarte, reuso e invalidação são observáveis. A malha usa passos 1, 2 e 4;
a borda mantém resolução cheia, e bocas de caverna usam tesselação fina.

A altura combina ruído coerente em três escalas. Margens de rios, lagos e mar,
trilhas em polilinhas, biomas, estratos e intervalos de cavernas saem do mesmo
campo. Edição de altura e pintura de material atualizam as regiões que
compartilham o ponto. O checkpoint esparso vincula revisão, checksum e mundo
imutável. Para restaurar, salve a saída `checkpoint` em arquivo do workspace,
remova do novo plano as edições já aplicadas e passe `--restore CAMINHO`.

Amostras incluem material e água. O plano temporal interpola clima, vento, sol,
estações, neblina, nuvens, chuva/neve e parâmetros de nível e fluxo d'água.
As instâncias de vegetação preservam identidade por posição e recebem deflexão
por vento e interação. Os limites de amostras e bytes se aplicam ao relatório.

O comando emite malha numérica, atributos e recibos; o workshop existente cobre
escultura e renderização do terreno isolado. Não há render volumétrico de
cavernas, simulador de fluidos, colisão de mundo contínuo, importação GIS,
streaming de disco assíncrono ou prova de escala de um jogo comercial aqui.
