# Playtest portátil opcional (§67)

A página de playtest é um HTML separado. Usa o mesmo WASM verificado da
exportação existente e não envia dados, não grava a sessão automaticamente
e não muda o player de produção.

```sh
D=$(mktemp -d)
python3 tools/portable_runtime/package_playtest.py "$BASE_DIR" --out "$D/playtest.html"
```

Abra o arquivo local. O botão **Começar teste** dá consentimento para esta
sessão e sorteia A ou B. Só a orientação de jogo muda; as regras do WASM são
iguais. O objetivo da cena conclui o teste. **Encerrar teste** interrompe a
medição; **Abandonar partida** registra abandono declarado. Fechar a aba
sem exportar não é um abandono detectado. Reiniciar a partida encerra a
medição existente, não autoriza outra. A avaliação de 1 a 5 é opcional e
não recebe texto livre. O JSON só é criado para download por solicitação.
Apagar o teste da aba não apaga uma cópia já baixada.

O arquivo local contém tempo observado em ticks de uma partida de um nível,
contadores de eventos conhecidos, células aproximadas de 64 px, passos
entre células vizinhas, intervalos do navegador e contagem de falhas.
Não contém nomes, IDs, coordenadas exatas, teclas, conteúdo de erros,
timestamps ou comentários. Uma pessoa ainda pode reconhecer uma sessão;
mantenha os arquivos individuais privados.

Um ensaio nativo já autorizado também pode gerar contadores observados em
um relatório do Gameplay Framework (por exemplo, habilidade, derrota do
pawn e respawn reais), sem inventar percurso ou desempenho do navegador:

```sh
python3 tools/mossrail_playtest_native.py "$RELATORIO_NATIVO" \
  --ack-consent --arm A --out "$D/sessao-nativa.json"
```

## Comparar os grupos

```sh
python3 tools/mossrail_playtest_cohorts.py --ack-consent \
  --out "$D/coortes.json" --csv "$D/coortes.csv" sessao-*.json
```

São exigidas pelo menos três gravações fornecidas por grupo. Células,
trechos e detalhes opcionais de baixa cobertura são suprimidos. O JSON
e o CSV são agregados, não contêm caminhos para arquivos de origem nem
registros individuais. Contagem de arquivos não prova quantas pessoas
participaram: o mesmo arquivo é recusado, mas cópias não são identificadas.
Não compare coortes sobrepostas para tentar revelar um registro.
A/B é uma comparação descritiva, não um teste de significância ou prova
de causalidade. Os intervalos medem cadência do navegador, não CPU/GPU.
Num jogo sem evento de derrota, não observar mortes não prova que houve
zero mortes. A supressão não garante anonimato.
