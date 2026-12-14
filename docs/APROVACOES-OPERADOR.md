# Aprovação local de operações destrutivas

Uma sessão gerenciada pode solicitar `scene.apply` ou `scene.revert`. Se
a política classificar a operação como destrutiva, a gravação só ocorre
com uma aprovação específica e de uso único. O comando `collab approval`
é exclusivo do **operador confiável do host**: ele oferece uma revisão e,
sob confirmação explícita, deposita a autorização. Ele não executa a
edição e não deve ser disponibilizado como ferramenta para agentes de
projeto, clientes RPC/MCP ou código do workspace.

## 1. Revisar antes de aprovar

O operador seleciona o projeto, o arquivo de solicitação e a política
externa de sua confiança. A identidade `world/ACTOR` deve ser a mesma
usada na sessão gerenciada que enviará a edição. O cliente não escolhe
as credenciais do host. Use um binário Mossrail de confiança. Se o host
opera com pin, passe o mesmo SHA-256 confiável ao subcomando com
`--pin SHA` (e o mesmo executável com `--engine ENGINE`). Não obtenha o
pin comparando o binário com um hash fornecido pelo projeto.

```sh
./mossrail --workspace PROJECT collab approval \
  --policy /privado/politica.json --project-id world --actor ACTOR \
  --method scene.apply --request REQUEST
```

O arquivo `REQUEST` contém diretamente um objeto JSON, sem envelope.
Para `scene.apply`, as chaves são `path` (caminho relativo à raiz do
projeto), `expected_revision` (SHA-256 exato dos bytes atuais da cena) e
`operations` (lista de operações da interface de cena). Para
`scene.revert`, use o mesmo caminho e a revisão atual, troque
`operations` por `transaction` e use `--method scene.revert`. Não
inclua `actor` nem `dry_run` no arquivo: a identidade vem da sessão
gerenciada e o modo de revisão vem do comando.

O JSON de saída distingue prévia (`issued: false`) de
depósito (`issued: true`). Confira `review.path`, os hashes da cena antes e
depois (`review.before` e `review.after`) e o resumo `review.effect`,
incluindo operações, contagens de nós adicionados, removidos ou alterados,
e os IDs afetados disponíveis. A lista de IDs tem limite e pode ser
truncada; ela não substitui a leitura do pedido inteiro. O digest a usar
no próximo passo é `review_sha256`, não o hash da cena ou do pedido.
Não copie esse digest do agente: confira a prévia gerada localmente.
Sem `--approve-review`, a revisão não deposita autorização nem abre
a caixa ou a chave. Se o pedido não for o que pretende autorizar, pare.

## 2. Depositar e consumir

Depois da decisão do operador, repita com os mesmos argumentos e o mesmo
pedido, acrescentando os caminhos absolutos da época selecionada e o
digest SHA-256 da revisão. A validade (`--ttl`, 1 a 300 segundos,
120 por padrão) faz parte da revisão. Se quiser um valor diferente
do padrão, informe-o já na prévia e repita o mesmo valor no depósito:

```sh
./mossrail --workspace PROJECT collab approval \
  --policy /privado/politica.json --project-id world --actor ACTOR \
  --method scene.apply --request REQUEST \
  --inbox /privado/epoch-02/inbox --key /privado/epoch-02/key \
  --approve-review SHA_DA_REVISAO --ttl 120
```

O comando deposita a autorização na caixa privada, sem imprimir o valor da
chave nem o HMAC. O JSON confirma o depósito com `issued: true` e informa
`expires_at`. Depósito não significa alteração da cena. O cliente
submete separadamente o pedido correspondente pela sessão gerenciada
RPC ou MCP com gravações habilitadas; jamais recebe a chave nem precisa
transportar o recibo privado. No lançamento da sessão, o operador fornece
`--access-policy`, `--project-id`, `--session-actor`, `--approval-inbox` e
`--approval-key` como opções globais; quando exigido, configura também o
binário confiável (`--engine`) e seu pin (`--engine-sha256`). Os caminhos
da política, da chave e da caixa ficam fora do projeto.

A sessão revalida política e aprovação independentemente. A aprovação
corresponde ao projeto, ator, método e parâmetros exatos, incluindo a
revisão-base. A edição só pode gastar o recibo depois da validação sob
trava da cena e antes da mutação. O nonce usado tem marca durável no
armazenamento da caixa. Se a gravação falhar depois do consumo, não
presuma que é seguro repetir: consulte a revisão atual, revise o estado
e siga o procedimento de manutenção do host. Em conflitos, faça nova
revisão; não transforme silenciosamente a solicitação já aprovada.

## 3. Preparar nova época e trocar manualmente

Em um sistema de arquivos POSIX local, sob a conta do operador, escolha
um diretório absoluto, ainda inexistente e fora de qualquer projeto.
Seu pai deve existir, pertencer ao operador e ter permissão `0700`.
Não use links ou componentes `..`.

```sh
python3 tools/mossrail_approval_epoch.py /privado/epoch-03
```

O retorno bem-sucedido relata `status: prepared` e `active: false`, e
indica os caminhos da nova caixa e chave. A época contém caixa e
subdiretórios privados (`0700`) e uma nova chave aleatória binária de
48 bytes (`0600`); não imprime o valor da chave e nunca altera a época
em uso. Se a preparação falhar, não use nem reaproveite o diretório:
prepare outro caminho ainda inexistente.

1. Pare todas as sessões antigas e desabilite seus caminhos de
   lançamento, incluindo reinício automático e processos que poderiam
   manter configurações antigas. Nenhum processo da época anterior deve
   poder aplicar uma aprovação anterior.
2. No lançador confiável, selecione **juntos** a nova caixa
   (`--approval-inbox`) e a nova chave (`--approval-key`) e reinicie os
   serviços gerenciados. Use o mesmo par no comando de depósito. Revise
   e emita novamente somente os pedidos que ainda precisar autorizar.
3. A época anterior pode ser preservada offline conforme a retenção do
   operador. Não misture caixas e chaves entre épocas, não reutilize a
   chave, não copie recibos para a nova caixa e não remova marcas de
   consumo para reabrir slots. Não reinicie sessões pela configuração
   antiga como forma de fallback.

Preparar outra época não invalida por si só nenhuma sessão antiga
nem muda arquivos do lançador. A revogação depende de parar os processos
e desabilitar o lançamento antigo. Não há corte automático, failover,
migração de recibos ou rotação distribuída.

## Limites e ameaça coberta

O modelo protege uma sessão local gerenciada contra aprovações
forjadas ou reaproveitadas por um cliente sem acesso à chave, e reduz
trocas inadvertidas de pedido e gravações sobre revisões erradas.
SHA-256 identifica a revisão do pedido; não autentica uma pessoa nem
representa uma assinatura pública. O HMAC autentica o recibo apenas a
quem controla a chave local. A conta do host, a política, os lançadores,
o relógio e os caminhos privados de armazenamento fazem parte da base
confiável. Use IDs de projeto distintos para raízes distintas em um
mesmo domínio de aprovação; separe caixa e chave entre domínios de
confiança. O recibo vincula o ID do projeto configurado pelo host,
não o diretório físico. Não use a mesma conta para código arbitrário do
projeto:
permissões POSIX privadas não isolam outros processos com o mesmo
usuário ou com privilégios acima dele.

Este fluxo não é entrega remota para um aprovador, autorização
multiusuário, colaboração de edição ao vivo nem resolução de merges
divergentes. Não fornece autoria autenticada de histórico, isolamento
de toda a engine ou revogação instantânea global. O §13 permanece
parcial. Veja também [Segurança e colaboração](SEGURANCA-COLABORACAO.md).
