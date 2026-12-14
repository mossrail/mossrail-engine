# Missões e narrativa no player portátil (§28)

Empacote um segundo HTML offline com o WASM original verificado. Use um
perfil declarativo e, separadamente, a pasta dos arquivos PCM WAV locais.

```sh
D=$(mktemp -d)
python3 tools/portable_runtime/package_narrative.py "$BASE_DIR" \
  --profile "$PERFIL" --media-root "$MIDIA_LOCAL" --out "$D/narrativa.html"
```

O perfil v1 traz `quest` (o grafo existente), `starts`, `hooks`,
`catalog` e `initial_locale`. Uma regra liga eventos reais do motor
a objetivos ou à abertura de um diálogo. O grafo declara missões principais,
secundárias e opcionais, etapas, condições, pré-requisitos e recompensas.
Os botões do diário iniciam apenas missões disponíveis; as escolhas usam
as condições e consequências do grafo. Progresso, objetivos e entradas do
codex ficam no painel. Variáveis, flags, relações e reputação são dados
da sessão, não uma simulação social autônoma.

Escolha idioma no painel. Falas, locutores e legendas usam as chaves do
catálogo e seu fallback. Narração opcional usa um WAV local associado à
chave `voice`, sem tocar automaticamente. Se a voz faltar em um idioma,
a legenda continua visível. O painel tem controles nativos de teclado e
toque e não sobrescreve o jogo ou o desenho do editor.

## Reproduzir e validar caminhos

```sh
node tools/mossrail_narrative_native.cjs validate "$PERFIL"
node tools/mossrail_narrative_native.cjs replay "$PERFIL" TELEMETRIA.json ACOES.json
```

A telemetria vem de uma execução nativa do motor. As ações ordenadas são
dados tipados com o tick e uma escolha explícita; o mesmo redutor da
versão Web é usado no replay. O grafo rejeita referências inexistentes,
ciclos e etapas estruturalmente inalcançáveis. A execução de exemplo
prova os ramos testados, não todo estado possível em qualquer jogo.
O relatório diferencia as ações do operador dos eventos reais.

Um HTML e uma cena por sessão. Reiniciar o player reinicia a narrativa.
Não há salvamento automático, rede, editor visual novo ou síntese de voz
pelo pacote. As artes existentes não são alteradas.

### Fixture de Ronda Neon

Use `fixtures/narrative-portable/ronda.json` e forneça
`keeper-voice.wav` PCM local para reproduzir a narração da fixture inglesa
(o WAV não é distribuído como arte). O roteiro de 200 ticks abre o diálogo
com Keeper no 19 e chega ao objetivo físico no 178. A rota que aceita
a proposta conclui três missões e libera três entradas do codex. Ao
recusar, chegar à saída exige retornar e falar com Keeper; a regressão
repete esse retorno, verificando a interação nativa no tick 280.

```sh
build/engine --project demos/portable/ronda-neon \
  --input demos/portable/ronda-neon/input.json --frames 200 --headless 1 --out "$D/trace"
node tools/mossrail_narrative_native.cjs replay fixtures/narrative-portable/ronda.json \
  "$D/trace/telemetry.json" fixtures/narrative-portable/actions.json
```

O pacote valida o grafo com o redutor Node instalado, além do catálogo
de fallback e os arquivos WAV. O replay é útil também para validar que
algo fisicamente acontece naquele cenário; referências e DAG corretos não
provam que toda combinação de condições é vencível.
