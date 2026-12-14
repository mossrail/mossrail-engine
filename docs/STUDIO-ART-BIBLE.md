# Bíblia artística (SG-77)

A bíblia versionada de Ronda Neon tem perfis independentes para a rua noturna,
a viajante e o guardião. Cada perfil descreve paleta, formas, proporções,
densidade, materiais, iluminação, contraste, silhueta, escala e composição.
As referências positivas/negativas são PNGs pinados por SHA-256 com uma nota
sobre por que a referência serve àquele perfil.

```sh
B=fixtures/studio-grade/art-bible-ronda-neon.json
T=tools/mossrail_studio_art_bible.py
P=demos/portable/ronda-neon-gerador/art/game/viajante.png
python "$T" validate --bible "$B"
python "$T" query --bible "$B" --profile viajante
python "$T" compare --bible "$B" --profile viajante --candidate "$P" \
  --signoff fixtures/studio-grade/art-bible-viajante-review.json
python "$T" export --bible "$B"
python tests/acceptance_studio_art_bible.py
```

Para criar, forneça um JSON com `id` e `profiles` a `create --bible`.
Para alterar, mande os perfis substitutos num JSON a `revise --bible … --changes …`.
Os comandos devolvem o JSON para um novo arquivo, sem sobrescrever o original.
A revisão incrementa a versão e liga o SHA-256 lógico da edição anterior; uma
aprovação não migra automaticamente para uma revisão seguinte. A comparação
não redimensiona: quando as dimensões coincidem, também mede delta RGBA exato;
quando não, registra só diferenças dimensionais e métricas independentes.

Uma comparação mede presença do desenho (alpha ≥128), faixa p90−p10 de
luminância, proximidade à paleta (distância RGB ≤42) e frequência de arestas
visíveis (salto de luminância ≥32). Isso não substitui avaliação de leitura.
O revisor inspeciona os PNGs e descreve as nove regras visuais; o registro
de revisão é ligado ao asset, perfil e versão pelos hashes. Cada exceção
precisa apontar uma regra desrespeitada e explicar a decisão; não é um passe
global. Pode haver rejeição mesmo que todas as métricas passem.
As observações são declarações do revisor, não inferência automática ou
autenticação da sua identidade. Conceito e sprite de produção têm escalas
distintas, e uma exceção de composição não aprova um PNG para importação.

O teste integrado cobre criação/consulta/exportação/revisão, comparação contra
as duas classes de referência, exceção explícita, rejeição de escala errada e
bloqueio de aprovação que ficou antiga. As imagens originais mantêm sua
proveniência: não foram redesenhadas pelo código.
