# Bíblia narrativa e universo (SG-94)

```sh
D=fixtures/studio-grade/narrative
python tools/mossrail_studio_narrative.py --bible "$D/rain-bible.json" --plan "$D/rain-paths.json"
python tools/mossrail_studio_narrative.py --bible "$D/rain-bible.json" --catalog >/tmp/ronda-bilingual.json
python tests/acceptance_studio_narrative.py
```

A história dá motivos distintos para Vigia e Barqueiros e liga o aviso
da zeladora à decisão de informar a próxima ronda sem expor a fonte.
A viajante só pode relatar a água depois de ler o bilhete. As duas
condutas chegam a falas e flags diferentes, mas ambas preservam a
regra de que as lanternas sinalizam e não abrem a saída. A escolha não
introduz uma morte, punição ou traição inventada fora dessa cena.

O validador percorre estados de flags e conhecimento, testa dependências
da cronologia e assinala contradições declaradas. O replay verifica o
arco inteiro, e a localização nativa resolve PT-BR e inglês.
`--patch` reaplica uma substituição de seções numa cópia e `--compare`
lista as seções alteradas. Este diálogo é uma fixture autoral revisada,
não um novo objeto ou roteiro já instalado no jogo publicado.
