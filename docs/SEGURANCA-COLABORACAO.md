# Segurança e colaboração local: BYOA 22–29 (parcial)

As fronteiras abaixo são opt-in, verificadas para os pontos de entrada
descritos, e não constituem uma garantia de isolamento em toda a engine.

## Sessão RPC/MCP gerenciada

O operador confiável inicia o processo com `--access-policy /arquivo/privado.json`,
`--project-id PROJETO`, `--session-actor ATOR` e `rpc` ou `mcp`.
O arquivo precisa estar fora do projeto; a sessão não aceita política ou
atribuição vindas de arquivos importados. Uma regra cobre o projeto, o ator, o
método, todos os diretórios necessários e os tipos de alteração. Nenhuma regra
correspondente significa negar. Para escrever ainda é necessário `--allow-write`.
No MCP a descoberta é filtrada pelas ferramentas concedidas. Por padrão,
remoções, renomeações, alterações destrutivas e reversões ficam bloqueadas.
A autorização para um agente não é herdada por outro.

Para habilitar uma mudança explícita, o operador pode iniciar o mesmo
RPC/MCP com `--approval-inbox /raiz/privada/aprovacoes` e
`--approval-key /raiz/privada/hmac.key`, além da política, projeto, ator e
`--allow-write`. Os dois caminhos são externos à raiz do projeto, escolhidos
por quem inicia o processo. O diretório e seus subdiretórios `receipts/` e
`used/` são privados (0700). A chave HMAC é um arquivo privado (0600),
binário, de 32 a 128 bytes aleatórios; nunca deve ir no argv, stdin, artefatos
do projeto ou logs. Esta fronteira supõe que a árvore privada e o processo
host estejam sob controle do operador, não de código desconhecido rodando
com o mesmo usuário.

O autorizador confiável deve revisar os parâmetros exatos e obter aprovação
independente. Ele usa `seal_approval` de `mossrail_access_policy.py` com a
chave, projeto, ator, método e parâmetros (incluindo o mesmo `actor` que a
sessão injeta); deve fixar a validade em até cinco minutos e escrever o JSON
privado (0600) sob `receipts/` com o nome retornado por `receipt_filename`
de `mossrail_approval_inbox.py`. Faça `dry_run` antes. Para publicar o
recibo já assinado, use a API Python do host, fora do stdio gerenciado:

```python
with ApprovalInbox(raiz_privada) as inbox:
    inbox.install_receipt(recibo_assinado)
```

A instalação é exclusiva, sincronizada no disco e não substitui recibos.
Instalação, consumo e manutenção usam o mesmo bloqueio da raiz privada
em sistema de arquivos POSIX local. Se o bloqueio estiver ocupado por
mais de dois segundos, a chamada falha sem conceder autorização.

A própria sessão não concede autorizações, não aceita recibos por JSON-RPC/MCP e
não abre chave nem inbox para leituras e edições não destrutivas.

O processo valida o recibo antes de executar o plano e novamente sob o
bloqueio da cena, depois das verificações de revisão e da validação do
candidato. O nonce é consumido por criação exclusiva, com validade checada já sob
o bloqueio da caixa, e sincronização com disco.
Outro processo com a mesma inbox não pode gastar o mesmo nonce; não exclua
os marcadores de uso. Um conflito de revisão ou plano sem alteração não gasta
o nonce antes do commit. Depois da reserva, uma falha de disco ou uma queda
pode gastar a autorização sem gravar a cena; em caso de dúvida, use a
auditoria da cena e peça uma nova autorização. Reverter um commit precisa de
recibo independente para o estado atual. O journal guarda a atribuição do
ator fixado pelo host e aplica a reversão como nova transação.

O fluxo recomendado de revisão manual, emissão e preparação de um
novo conjunto de chaves está em [Aprovações do operador](APROVACOES-OPERADOR.md).
A emissão é separada da execução e não instala uma sessão nova.

### Capacidade da caixa de aprovações

São aceitos até 256 recibos de até 4 KiB e 8.192 marcadores duráveis de
nonce gasto. Esses tetos são de entradas, não de blocos do sistema de
arquivos. O operador pode pré-visualizar a limpeza em
`inbox.prune_expired_receipts()` e aplicá-la com `dry_run=False`; a
limpeza verifica até 1.024 entradas e nunca apaga `used/`. Uma entrada
malformada deixa a limpeza em falha fechada; trate eventuais recibos
incompletos, por exemplo após uma queda, offline e com auditoria.
Use somente a API para publicar/manter com sessões ativas. Se a caixa
de nonces esgotar, encerre todas as sessões antigas e migre para
**um novo diretório e uma nova chave**. Não reutilize a chave anterior
numa caixa vazia nem apague marcadores para abrir espaço.

## Auditoria de importações

Uma operação `{"op":"import-audit","path":"arquivo.md"}` em
`mossrail context gather` audita Markdown/texto local e explícito. O resultado
contém limite, hash, linhas e contagem de indícios, sem ecoar o texto.
Os indícios são heurísticos: ausência de indício nunca dá autoridade a um
arquivo. Dados importados não podem autorizar operações ou disparar comandos.

## Validação nativa isolada

`./mossrail collab native-check --sha256 HASH_FIXADO --operation version`
valida um ELF estático conhecido. Somente três operações fixas: consulta de
versão, verificação do runtime e resolução de uma cena copiada como bytes.
No Linux x86-64/AArch64, exige bubblewrap, seccomp e ELF estático compatível;
sem isolamento, recusa a execução. O teste aqui foi em x86-64. Limita CPU,
memória/endereço, escrita, tempo e saída. Não monta o projeto no sandbox,
não passa ambiente de trabalho ao motor e não aceita binário enviado por RPC.

O operador pode estender essa proteção aos **subprocessos nativos da sessão
gerenciada** usando `--engine-sha256 HASH_FIXADO`, antes de `rpc` ou `mcp`,
com as demais opções gerenciadas. Resolução e validação de grafo (inclusive
durante alteração, diff e reversão), e a simulação rígida na prévia, usam
a mesma fronteira Linux e não voltam ao subprocesso legado se esta falhar.
As operações continuam passando pela política de acesso; o pin é definido
somente no lançamento. Chamadas sem o pin preservam o comportamento anterior.
O motor recebe apenas os dados necessários e devolve no máximo 512 KiB
por subprocesso; o código Python anfitrião e os outros pontos de entrada
do motor não são isolados por esta opção.

## Revisão Git local

`./mossrail --workspace PROJETO collab review --commit SHA1 --path CAMINHO`
revisa caminhos explícitos contra um commit pinado. Lê objetos Git soltos,
verifica hashes e compara bytes/modo sem executar Git nem abrir hooks,
configuração ou índices. Não segue diretórios Git externos nem objetos
somente em packs; isso é um limite deliberado. O recibo não comprova autoria
e não substitui branches, merges ou atribuição auditável de edições em equipe.

A opção `--branch feature/exemplo` só aceita um branch local direto e solto
(`refs/heads/…`) cuja ponta coincida com o SHA completo pinado antes e depois
da leitura. Não resolve referências indiretas, packs ou remotos, nem cria,
move ou mescla branches. A procedência descreve somente o observado no clone.

### Manutenção de branches isolados

Em um repositório **bare** local, dedicado e provisionado pelo operador,
o Mossrail aceita apenas refs diretas em `refs/heads/mossrail/NOME`. Use
SHA-1 completo de objetos locais soltos e precrie esse diretório. Não
use um checkout de trabalho ou um repositório com referências empacotadas.

```sh
./mossrail --workspace BARE collab branch-create \
  --branch revisao --target SHA_INICIAL --operator editor-um
./mossrail --workspace BARE collab branch-advance \
  --branch revisao --expected SHA_ATUAL --target SHA_DESCENDENTE \
  --operator editor-um
```

O padrão é validar e apresentar a prévia sem mudar a ref. Depois de
revisar, repita a mesma operação com `--commit`. A criação não substitui
branch existente. O avanço confere o tip exato sob o lock do Git,
verifica a descendência dentro do orçamento e recusa divergência ou
volta de histórico. O recibo declara o operador local como rótulo,
não como identidade autenticada. Preserve o repositório sob controle
do operador; esta interface não aceita execução remota nem autentica
quem pode invocar o shell.

O fluxo não cria commit de merge, não toca `HEAD`, checkout, remoto ou
hooks, e não faz push. Quando o histórico divergir, resolva a integração
em uma revisão local separada e ofereça um novo commit que descenda do
tip atual. Não rode migração, compactação ou manutenção estrutural do
repositório simultaneamente ao fluxo Mossrail.

A [integração Git local](INTEGRACAO-GIT-LOCAL.md) compara divergências
por caminho e verifica candidatos de merge já criados, sem gravar refs.

## Inspeção no editor

Em **Ferramentas → Inspecionar colaboração**, carregue um recibo Git, um recibo de
transação de cena ou um plano. Para uma transação, os arquivos antes/depois
são opcionais e permitem conferir os hashes localmente. O inspetor apresenta
dados como texto e exporta um resumo: não aplica uma edição e não trata um
hash consistente, metadados importados ou o nome do autor como autenticação.

## Entrega de edições do editor ao host gerenciado

Em **Ferramentas → Preparar entrega de edição**, selecione os bytes da
cena do projeto, informe seu caminho relativo e fixe o SHA-256 retornado
pelo inspetor. Escolha o nó e informe a alteração de posição, escala ou
rotação. O editor baixa um plano explícito de revisão `mossrail.editor-edit/v1`.
O painel não altera a cena aberta, não transmite arquivos e não tem
credenciais nem poder para gravar o projeto.

O operador que controla a política e a identidade seleciona o arquivo
local e roda, primeiro sem alterar o projeto:

```sh
python3 tools/mossrail_collab_handoff.py \
  --workspace PROJETO --access-policy /caminho/privado/politica.json \
  --project-id mundo --session-actor editor-um \
  --engine-sha256 HASH_CONFIAVEL plano.json > resultado.json
```

Use `--commit` somente após revisar o plano e a simulação. O host
revalida política, ator e revisão e serializa a gravação com a trava da
cena. Só a sessão controlada pelo operador pode fornecer uma caixa de
aprovação para operações destrutivas; o plano não pode escolher a
identidade nem carregar seu próprio recibo de autorização. O seletor de
edição do editor só prepara transformações; o host aplica a política a
qualquer plano aceito pelo contrato de operações.

Importe `resultado.json` no mesmo painel para ler a simulação, o recibo de
transação ou o conflito. É um relatório local, não assinado. Se a base
ficou velha, obtenha os bytes e a revisão novos, confira as mudanças e
prepare outro plano; não há rebase automático. O editor não sobrescreve
a cópia local ao importar um resultado. O histórico do projeto registra
o ator da sessão anfitriã, não um valor fornecido pelo arquivo. Clientes
offline podem preparar edições concorrentes na mesma base; só a revisão
atual pode ser gravada.

Verifique o fluxo com `CHROMIUM=/caminho/para/chromium make test-editor-collab-handoff`
e o contrato de sessão com `make test-agent-safety`.

## Edição local ao vivo

O operador pode iniciar um servidor de loopback para uma cena fixa e
entregar credenciais locais distintas por ator. O navegador observa a
revisão sem sobrescrever um rascunho preso à base, e só grava mediante
ação explícita e política. Veja [Colaboração local ao vivo](COLABORACAO-LOCAL-AO-VIVO.md).

## Lacunas

O §13 permanece parcial: falta entrega remota de aprovações a pessoas,
troca automática de sessões, histórico de integração autenticado e
resolução de merges divergentes. O avanço fast-forward offline está limitado ao
repositório bare provisionado descrito acima. A edição ao vivo é restrita
ao loopback, a uma cena e a posições locais; não é colaboração remota.
Recibos importados não autenticam autoria.
A opção de pin isola os subprocessos nativos da sessão, não o código
anfitrião ou a engine inteira. Um único euid para servidor e arquivos
não isola código arbitrário iniciado fora desse servidor.

A [auditoria do §13](AUDITORIA-SEGURANCA-13.md) relaciona os testes existentes às lacunas de aceite.
