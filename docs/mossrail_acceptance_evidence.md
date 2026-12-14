# Rastreabilidade de evidências de aceite

Evidência de produção offline para a Mossrail (fatia do tópico 66). Liga IDs da
especificação oficial a testes locais catalogados, seus resultados e hashes SHA-256
dos arquivos observados. Um gate aprovado dá evidência **parcial**, não fecha uma
cláusula nem muda o estado no inventário de requisitos.

## Capturar

Execute somente dentro de um checkout-fonte confiável; esta opção executa os
testes Python versionados da Mossrail e, no gate nativo, também seu binário.

```sh
python3 tools/mossrail_acceptance_evidence.py capture \
  --gate ledger --gate semantic-index --gate evidence-verifier > /tmp/mossrail-evidence.json

# Gate nativo opcional; use o binário produzido pela sua compilação local:
make -j2
python3 tools/mossrail_acceptance_evidence.py capture \
  --gate gameplay-colliders --gate native-checkpoints > /tmp/mossrail-runtime-evidence.json
```

`capture` executa somente IDs explícitos de um catálogo no código, sem interpretador
de shell, nomes arbitrários de executável, revisão remota ou execução de JSON
importado. O comando registrado referencia o Python local confiável, com flags
de isolamento. O registro inclui resultado de cada gate, tipo de evidência,
requisitos envolvidos, comando reproduzível, stdout/stderr incorporados em Base64
com seus próprios hashes e footprint especificado pelo catálogo com tamanho e
digest por arquivo. A ferramenta verifica os bytes dos artefatos antes e depois.
As categorias são `structural`, `functional`, `integration` e `runtime`.
Um teste que retorna não zero fica registrado e a captura termina com status 1.

## Verificar

```sh
python3 tools/mossrail_acceptance_evidence.py verify < /tmp/mossrail-evidence.json
# Alternativamente, confira os hashes contra uma cópia intacta do checkout:
python3 tools/mossrail_acceptance_evidence.py verify --workspace /copia/mossrail \
  < /tmp/mossrail-evidence.json
```

Este modo nunca executa **nenhum comando**, inclusive se o recibo contiver um
comando não confiável acompanhado de um digest novo. Compara a lista de arquivos
e os argumentos informativos com o catálogo confiável; revalida o SHA-256 da
especificação, do inventário e do footprint; revalida também os logs e seus
tamanhos. A leitura bloqueia travessia e links simbólicos ou rígidos e exige
arquivos regulares. Status 0 = integridade verificada e todos os gates marcados
como aprovados; 1 = recibo íntegro com falha registrada; 2 = erro de validação,
limite ou E/S. O resultado JSON inclui `partial_evidence_for`, `gate_count`,
`gates_passed`, `commands_executed:0` e `requirements_accepted:0`.

## Limites do que o recibo prova

- O hash detecta alterações em relação ao recibo retido; não é assinatura,
  identidade de executor, data confiável nem prova contra fabricação deliberada
  de um recibo inteiro. Para reprodução, rode `capture` novamente a partir do
  código confiável; tempos de execução e mensagens de ambiente podem variar.
- O catálogo faz mapeamentos conservadores de testes para requisitos. Verifica
  os artefatos enumerados, não o sistema inteiro, dependências implícitas,
  ambiente de CI, commits, hardware ou clausulado completo. O campo de condição
  de aceite do inventário oficial permanece independente.
- Orçamentos padrão: 64 MiB somados dos artefatos, 64 arquivos,
  128 KiB por fluxo de log, 120 s por gate, 2 MiB para o recibo.
  Logs não são executados. Não publique um recibo sem revisar seus próprios logs.

```sh
python3 tests/test_mossrail_acceptance_evidence.py -v
```
