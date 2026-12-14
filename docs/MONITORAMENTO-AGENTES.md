# Monitoramento local de agentes (§51)

O monitor reúne sessões, observações e estado de uma execução nativa em
um journal limitado do projeto. A CLI oferece JSON para agentes e texto
para leitura humana. O monitor não descobre atividade em outros
processos ou máquinas, nem transforma o conteúdo de um recibo em
instrução.

## Comandos

Os exemplos abaixo usam o operador da CLI local. `DIR` é o workspace;
`NAME` identifica o journal, `ID` a sessão e `AGENT` o rótulo
de agente informado pelo operador.

~~~sh
./mossrail --workspace DIR monitor create --journal NAME --session ID --agent AGENT
./mossrail --workspace DIR monitor mark --journal NAME --session ID --observation FILE.json
./mossrail --workspace DIR monitor status --journal NAME --session ID --format json
./mossrail --workspace DIR monitor status --journal NAME --format text
~~~

A consulta específica retorna o histórico completo da sessão; a visão
agregada inclui as 64 eventos mais recentes por sessão e um hash
da visão baseado também no histórico completo. A forma textual e o
JSON vêm da mesma projeção.

`monitor scene --journal NAME --session ID --scene RELPATH` audita
a revisão atual e o journal real da cena e registra um resumo
`snapshots` com snapshots verificados, lacunas e alinhamento da ponta.
Não cria snapshot, nem modifica a cena; grava um evento no monitor.

`mark` lê o arquivo de observação relativo ao workspace sem alterá-lo.
Ele registra a observação na sessão, mas não cria essa sessão e não
executa a ação descrita. O objeto JSON tem exatamente os campos
`kind`, `operation`, `subject`, `status` e `detail`.
`status` usa `observed`, `pass`, `fail`, `pending`, `applied`
ou `rejected`. A operação é um identificador simbólico; assunto e
detalhe são textos de uma linha (até 256 e 512 bytes, respectivamente).
Envie resumos já revisados, não logs brutos. O filtro local de padrões
de credenciais não garante detectar todos os segredos. Os tipos são:

| Grupo | Tipos |
|---|---|
| Edição e revisão | `files`, `entities`, `components`, `proposals`, `applied`, `diffs` |
| Evidência e diagnóstico | `imports`, `tests`, `errors`, `snapshots`, `conflicts`, `logs` |
| Estado de revisão | `approvals` |

Um evento `approvals` não emite, verifica nem consome uma autorização.
Um evento `applied` não grava a cena; ele informa o que foi observado
fora do monitor. Da mesma forma, `imports`, `tests`, `diffs` e
`snapshots` não carregam dados, executam testes, calculam diffs ou
criam snapshots. Não inclua segredos na observação. O rótulo de agente
não prova identidade.

## Execução e cancelamento

~~~sh
./mossrail --workspace DIR --engine ABS monitor run \
  --journal NAME --session ID --project PROJETO_RELATIVO --frames 120
./mossrail --workspace DIR monitor cancel --journal NAME --session ID
~~~

A execução usa o binário nativo escolhido pelo operador, projeto
confiável abaixo do workspace e uma ação headless fixa de 1 a 3.600 quadros. Não é um
executor de comandos arbitrários. Em outro terminal, use `status`
para acompanhar o estado e `cancel` para registrar o pedido de
cancelamento. O pedido é cooperativo: a rotina que controla o
subprocesso precisa observá-lo e intervir. Ele não desfaz trabalho
já concluído nem altera operações de outras ferramentas. Não mate
processos ou apague arquivos do journal para simular cancelamento.

## Exemplo descartável

Da raiz do pacote, após `make -j2`, use o executor conhecido.
A observação de teste só descreve a fixture; ela não executa um teste.

~~~sh
set -eu
lab=$(mktemp -d)
trap 'rm -rf -- "$lab"' EXIT
engine="$PWD/build/engine"
cp -R demos/portable/ronda-neon "$lab/ronda"
printf '%s\n' '{"kind":"tests","operation":"revisar","subject":"ronda","status":"observed","detail":"Fixture nativa preparada."}' > "$lab/observacao.json"
./mossrail --workspace "$lab" monitor create --journal rodada --session sessao --agent editor
./mossrail --workspace "$lab" monitor mark --journal rodada --session sessao --observation observacao.json
./mossrail --workspace "$lab" --engine "$engine" monitor run \
  --journal rodada --session sessao --project ronda/project.json --frames 120
./mossrail --workspace "$lab" monitor status --journal rodada --format text
~~~

O journal é local: até 256 sessões por journal, 512 eventos e
512 KiB por sessão. `ready`, `running`, `cancelling`, `finished`,
`cancelled` e `failed` são estados da sessão, não os estados
de uma observação avulsa. Compare os registros com suas fontes
quando precisar auditar o resultado. Não é um sistema de observabilidade
global, fila distribuída, assinatura de autoria ou fronteira de
isolamento para executar projetos não confiáveis.
