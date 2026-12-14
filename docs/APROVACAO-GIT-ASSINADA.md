# Aprovação assinada de alterações Git locais

A autoridade local **v2** acrescenta uma aprovação Ed25519 ao fluxo
gerenciado de [promoção](MERGE-JOURNAL-LOCAL.md) e
[correção de merge](ROLLBACK-GIT-LOCAL.md). O host continua a conferir
repositório, projeto, ator, branch, operações, revisão e candidato.
A assinatura não substitui nenhuma dessas verificações.

## Definir a autoridade

O arquivo privado tem os mesmos campos da autoridade v1
(`repository_sha256`, `project`, `actor`, `branch`, `operations`),
mas usa `schema: "mossrail.collab-ref-authority/v2"` e acrescenta
`approval_public_key`: chave pública Ed25519 **bruta de 32 bytes**,
representada por exatamente 64 hexadecimais minúsculos. Não use PEM,
DER ou chave privada nesse campo. Provisione o arquivo fora do
repositório, com modo 0600, e preserve o grant que rege as transações
históricas. Mudá-lo não altera a autoridade registrada em uma intenção.

## Revisar e confirmar

Faça a prévia com a autoridade e o journal, sem
`--approve-review` nem `--approval-receipt`. Inspecione a revisão
produzida e confira o que ela efetivamente autoriza. Para uma escrita
sob autoridade v2, repita os parâmetros exatos e acrescente **ambos**:

~~~text
--approve-review SHA256_DA_PREVIA --approval-receipt ARQUIVO_JSON
~~~

Esse sufixo se aplica tanto a `collab merge-promote` quanto a
`collab merge-rollback`. O SHA-256 deve ser o da prévia correspondente,
não o do plano, de outro repo ou de uma operação anterior. O recibo
deve vir de um assinante independente, na interface de sua confiança.
O Mossrail verifica assinaturas; não emite recibos, não contata
aprovadores e não precisa da chave privada. Não coloque chave privada,
semente, senha ou script de assinatura no repo ou journal.

## Contrato do recibo

Use um arquivo JSON local de até 4 KiB. O documento tem exatamente estes campos:

| Campo | Valor |
|---|---|
| `schema` | `mossrail.collab-ref-approval/v1` |
| `actor` | Ator do grant, não um novo ator escolhido pelo recibo |
| `authority_sha256` | SHA-256 do grant correspondente, 64 hexadecimais minúsculos |
| `operation` | `promote` ou `rollback`, conforme o comando |
| `review_sha256` | SHA-256 exato da prévia, 64 hexadecimais minúsculos |
| `issued_at`, `expires_at` | Inteiros em segundos Unix; validade positiva de no máximo 300 segundos |
| `signature` | Assinatura Ed25519 bruta de 64 bytes, 128 hexadecimais minúsculos |

Os bytes assinados são o prefixo ASCII
`MOSSRAIL-COLLAB-REF-APPROVAL-V1` seguido de **um byte NUL (0x00)** e
do JSON canônico sem o campo `signature`. Use chaves ordenadas,
`ensure_ascii=True`, separadores compactos `(",", ":")`, sem BOM ou
nova linha. Em notação Python, a mensagem é:

~~~python
# payload contém somente os campos da tabela, exceto signature.
message = (b"MOSSRAIL-COLLAB-REF-APPROVAL-V1\x00"
           + json.dumps(payload, sort_keys=True, ensure_ascii=True,
                        separators=(",", ":"), allow_nan=False).encode("ascii"))
~~~

Para `authority_sha256`, use o valor de `review.authority.authority_sha256`
na prévia gerenciada. O host calcula esse hash pela forma canônica do
grant com a lista de operações ordenada, não pelos bytes brutos do arquivo.

É somente a serialização da mensagem, não um assinante nem um mecanismo
de geração de chaves. Não use relatório de navegador, hash sem
assinatura ou assinatura vinculada a outro grant como autorização.

Na escrita, o recibo precisa estar vigente (`issued_at <= agora < expires_at`) e corresponder à operação
e à revisão refeitas. Se a janela vencer, não edite horários nem tente reenviar só para
descobrir se a ref mudou. Se a intenção (INTENT) já foi persistida,
inclusive se o recibo venceu durante o `fsync` da intenção, o ID da
transação daquela revisão já está reservado. Uma nova assinatura
para a mesma revisão não libera o ID. Concilie primeiro; não apague nem
edite o journal manualmente. Se não houver intenção, confira a ponta,
refaça a revisão e obtenha nova aprovação vigente.
A verificação da intenção imutável na conciliação verifica a evidência
histórica sem exigir que sua janela de aprovação ainda esteja aberta.
Isso não autoriza reexecução de uma aprovação vencida e não altera a ref.

## Limites de confiança

O recibo prova a aprovação da chave pública vinculada pelo host ao
grant e ao ator do projeto. Não prova a identidade física de quem
usou a chave, a identidade do processo que de fato fez o CAS, nem
oferece separação de privilégios do sistema operacional. Quem controla
o mesmo UID, o provisionamento do grant ou o journal continua dentro
da fronteira local de confiança. A autoridade v1 e as rotas públicas não gerenciadas são caminhos
legados distintos; o host precisa restringi-los se exigir v2. O backend
`cryptography` é carregado somente na verificação; se faltar ou falhar,
a verificação v2 é recusada sem fallback para v1.
O fluxo não publica, não integra
aprovação remota e não torna o §13 completo.
