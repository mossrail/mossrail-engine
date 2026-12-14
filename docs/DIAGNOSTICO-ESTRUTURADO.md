# Diagnóstico estruturado (§12)

O relatório reúne observações locais de erros, falhas e limites de
qualidade. Ele normaliza códigos de diagnóstico, gravidade, causa,
localização, sugestões e referências quando o adaptador suporta
esses campos. Não executa logs, arquivos de origem ou sugestões de
correção. Não recompila, não abre conexão de rede e não modifica
a evidência.

~~~sh
./mossrail --workspace DIR diagnostics report \
  --manifest observacoes.json --require-clean
~~~

O manifesto usa exatamente `schema: "mossrail.diagnostics-input/v1"`,
`observations` e `baseline`. Cada observação tem
`{id,domain,path,sha256}`: use ID estável, domínio suportado, caminho
relativo ao workspace e o SHA-256 dos bytes da captura. `baseline`
recebe um caminho relativo para uma referência
`mossrail.diagnostic-baseline/v1` ou `null`. Um pin confirma qual
conteúdo entrou na análise; não autentica autoria, fonte, horário
ou versão do binário que produziu a captura. São no máximo 64
capturas, 128 linhas normalizadas e 1 MiB de entrada agregada;
cada stderr nativo tem até 16 KiB e as demais entradas até 64 KiB.

## Escolher uma evidência

| Domínio | O que registrar |
|---|---|
| `compilation` | Trecho local da saída de erro do compilador, com localização quando disponível. |
| `runtime` | Registro estruturado da execução. |
| `rendering` | Evidência de renderização ou de comparação visual no contrato aceito. |
| `physics` | Evidência estruturada de colisão, integração ou limites físicos. |
| `audio` | Observações do pipeline de áudio, não um arquivo de som a ser executado. |
| `network` | Captura histórica local; não dispara teste de conectividade ou chamada externa. |
| `assets` | Evidência local da validação de assets. |
| `performance` | Observação medida e seu orçamento, na unidade do contrato do adaptador. |
| `stack` | Rastro de pilha estruturado e selecionado localmente. |

Não cole um log inteiro ou dados de clientes se bastar um registro
reduzido e redigido. Mantenha o comando, ambiente, versão e passos
para reproduzir a observação fora do manifesto. Se um formato não é
suportado, exporte pelo produtor aceito; não invente campos nem
reempacote texto como “evidência confirmada”.

## Agrupar, reproduzir e comparar

Códigos e localizações permitem reunir ocorrências e apontar quais
evidências sustentam cada grupo. Não confunda o número de grupos
com o número de vezes que um problema apareceu. Preserve as capturas,
seus pins e a versão do adaptador para a reprodução. O relatório pode
ser comparado à baseline para separar regressões daquilo que já era
conhecido. Guarde o objeto `baseline` de um relatório aprovado; ele
contém `schema` e `groups: [{key,count}]`. A comparação devolve
`regressions` com grupos novos, aumentados, resolvidos ou reduzidos
(`null` sem baseline). Um erro conhecido ainda é erro:
`--require-clean` retorna código 3 se houver erro ou aviso e mantém
o relatório; somente diagnósticos informativos são compatíveis com
`clean:true`. Uma ocorrência ausente neste recorte não prova correção
em todos os roteiros, cenas ou plataformas.

Sugestões e causas indicadas são dados explicativos, não remediação
automática. Um diagnóstico estruturado pode orientar a investigação,
mas não constitui detector universal, prova de causa raiz ou
autorização para executar comandos encontrados em uma captura.

## Formatos e unidades

Para compilação, o adaptador reconhece a forma local
`arquivo:linha:coluna: gravidade: mensagem`. Para runtime, render,
física, áudio e assets, use uma captura UTF-8 curta do stderr do
produtor nativo: apenas códigos, localizações e motivos suportados
são mantidos na projeção. Para rede, use
`{phase,code,retryable}`; fases `connect`, `handshake`, `read`
e `write` descrevem o que já ocorreu. `stack` reconhece o traceback
Python e resume quadros permitidos, sem reproduzir linhas de código,
mensagens livres da exceção ou caminhos absolutos.

O registro de desempenho é `{metric,value,limit,unit}`, com
valores finitos não negativos. Unidades: `ms`, `bytes`, `fps`,
`ppm` e `%`. FPS tem limite **mínimo**; as outras unidades
têm limite **máximo**. Não use números nominais ou estimados como
se fossem medições. Compare reproduções com a mesma resolução,
carga, modo headless ou gráfico e equipamento.

## Exemplo de contrato, sem executar a captura

Este log textual é uma fixture inerte, não uma falha real do código.
O exemplo exercita a leitura local da CLI e não chama o compilador.

~~~sh
set -eu
lab=$(mktemp -d)
trap 'rm -rf -- "$lab"' EXIT
printf '%s\n' 'game/example.cpp:7:2: error: unknown_symbol was not declared' > "$lab/compile.log"
python3 - "$lab" <<'PY'
import hashlib, json, sys
from pathlib import Path
lab = Path(sys.argv[1])
log = lab / "compile.log"
doc = {
    "schema": "mossrail.diagnostics-input/v1",
    "observations": [{"id":"compile-example", "domain":"compilation",
        "path":log.name, "sha256":hashlib.sha256(log.read_bytes()).hexdigest()}],
    "baseline": None
}
(lab / "observacoes.json").write_text(json.dumps(doc), encoding="utf-8")
PY
./mossrail --workspace "$lab" diagnostics report --manifest observacoes.json
~~~

O adaptador retorna o erro de compilação com localização e causa
normalizadas. A linha e o símbolo brutos do log não são executados
nem necessários para explicar o grupo. Omita `--require-clean` para
inspecionar a fixture contendo erro; use-o como gate no seu fluxo.
