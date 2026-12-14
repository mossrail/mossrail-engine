# Auditoria de aceite: segurança e colaboração (§13)

**Resultado: parcial.** Referência: [especificação integral](../MOSSRAIL_SPECIFICATION.md#13-segurança-e-colaboração),
SHA-256 `395bb642c4c1b72de3cc9e46bb7d6e7fc79a6e672a436e2d9bc248366cc9a5fe`.
Linha de base: código e evidências arquivadas BYOA 22–36. Esta auditoria
estática não reexecuta nem substitui os recibos arquivados e não altera
o aceite dos 65 tópicos. Uma prova vale para seu ponto de entrada,
plataforma e hipótese de confiança, não para toda a engine.

## Cláusula 1: ACL, sandbox, isolamento, credenciais e arquivos externos

| Exigência | Prova integrada e limite |
|---|---|
| Permissões por projeto, ferramenta, diretório e operação | A sessão gerenciada carrega política externa e fixa projeto e ator no lançamento. A autorização exige uma única regra abrangendo método, caminhos e operações; gravação exige habilitação adicional. A bateria `test_mossrail_managed_session.py` exerce os transportes RPC/MCP; `test_mossrail_collab_live.py` exerce a política pelo host HTTP local. As ferramentas legadas de terminal continuam fora dessa política. |
| Sandbox e isolamento | O runner vincula hash confiável ao ELF estático, restringe filesystem, rede e subprocessos com Bubblewrap/seccomp, e não repassa o ambiente. Desde BYOA 24, o pin também cobre chamadas nativas de grafo e prévia no caminho gerenciado, sem fallback se o runner falhar. `test_mossrail_managed_native.py`, `test_mossrail_bounded_engine.py` e `test_mossrail_bounded_preview.py` estão em `make test-agent-safety`. A prova arquivada é Linux x86-64. O código Python do host, os caminhos legados e os outros lançamentos da engine não estão nessa fronteira. Não há prova arquivada equivalente em AArch64. |
| Proteção de credenciais e arquivos externos | A política, a chave HMAC e os hashes de lane são entradas do operador fora do projeto; os leitores rejeitam links/arquivos inadequados nos caminhos cobertos. O host ao vivo usa identidade selecionada por token em loopback, uma cena fixa, origem exata e escopo independente na política. Os testes de caixa, sessão gerenciada, configuração das lanes e HTTP cobrem essas fronteiras. Isso não protege credenciais de outros processos rodando sob o mesmo usuário privilegiado, não autoriza compartilhar o host na rede e não substitui proteção do processo anfitrião e de seus logs. |

**Aceite que falta aqui:** definir as fronteiras para cada entrada que
execute ferramentas ou código a partir de material do projeto; isolar o
executor/worker do broker e das credenciais; provar que as permissões e o
isolamento não podem cair silenciosamente para modos legados. Não basta
acrescentar comandos ao subprocesso isolado e contar o restante como coberto.

## Cláusula 2: limites, aprovações, auditoria e recuperação

| Exigência | Prova integrada e limite |
|---|---|
| Limites de CPU, memória, armazenamento e execução | Subprocesso isolado usa prazo de parede, limites de CPU e memória de endereço, escrita desativada, entrada e saída limitadas. O host ao vivo tem limites de conexões, cabeçalhos, corpo e resposta. O journal limita a 256 snapshots e 64 MiB em bytes de snapshot por cena; a caixa limita recibos, bytes por recibo e nonces consumidos. Os testes nativos e de retenção arquivados demonstram o recorte, não cotas agregadas por projeto/ator nem um prazo de execução para o host inteiro. |
| Aprovação de operações destrutivas | BYOA 23/24 e 27: prévia pelo operador, confirmação por digest da revisão exata, emissão HMAC privada e consumo via RPC/MCP sob a trava da cena. A validade é revista dentro da trava da caixa imediatamente antes da reserva; conflitos de revisão não gastam o nonce e um rollback destrutivo exige autorização própria. `test_mossrail_approval_operator.py`, `test_mossrail_managed_approvals.py`, `test_mossrail_approval_inbox.py` e `test_mossrail_approval_retention.py`. BYOA 27 prepara nova época com par novo sem tocar a ativa (`test_mossrail_approval_epoch.py`); a troca é manual. O fluxo local funciona sem entrega remota a aprovador, e o servidor ao vivo não emite aprovações. |
| Auditoria, transações, snapshots e rollback | `scene.apply` registra pendência, snapshot anterior e recibo; `scene.audit` verifica alinhamento com bytes/revisão, continuidade e snapshots da cena. `scene.revert` registra outra transação e recompõe os bytes do snapshot. BYOA 23 referencia `test_mossrail_agent_workflow.py`, os testes de sessão e a inspeção no editor. Os recibos do journal local não são assinaturas públicas nem prova independente contra alteração pelo operador. Recuperação e rollback de cenas não são recuperação de toda a engine nem de refs Git. Uma queda depois da reserva pode gastar a autorização sem completar a edição. |

**Aceite que falta aqui:** aplicar e provar limites de recursos e retenção
de ponta a ponta também fora de um subprocesso ou cena isolados. Manter
aprovação/revisão independente em cada caminho destrutivo novo. Testar
falhas de escrita, reinício, restauração e continuidade nos novos caminhos,
sem inferir essas garantias do journal de cenas.

## Cláusula 3: concorrência, revisões, Git, atribuição e importações

| Exigência | Prova integrada e limite |
|---|---|
| Concorrência, conflitos, bloqueio seletivo e revisões | A gravação gerenciada usa trava por cena e comparação de revisão SHA-256. No handoff, duas propostas da mesma base competem no host; no editor real via loopback, dois atores podem competir e a segunda revisão velha é recusada, sem mover silenciosamente o rascunho. BYOA 25 arquiva `make test-editor-collab-handoff`; BYOA 28 arquiva `make test-editor-collab-live` e o teste HTTP com atores distintos. O editor ao vivo cobre posição em uma cena fixa; não mescla rascunhos, não cobre outras ferramentas/editor e não coordena gravadores externos que ignoram a trava. Chromium emulado não é dispositivo físico. |
| Branches e Git | `collab review` lê objetos soltos verificados e pode fixar a ponta direta do branch. BYOA 26 prova criação/avanço fast-forward em refs `refs/heads/mossrail/*` de repositório bare dedicado, com SHA exato, trava compatível com Git, recusa de divergência/recuo e verificação contra o Git local. Provas: `test_mossrail_collab_branch_cli.py`, `test_mossrail_collab_refs.py`, `test_mossrail_collab_ancestry.py`. Não cria merge divergente, não opera em refs empacotadas ou remotas e não integra branches ao editor ao vivo. |
| Atribuição por agente | No journal gerenciado, o ator é fixado pelo host; no host local ao vivo ele vem do mapeamento de credencial, não do corpo da edição. Concorrência verifica identidade do vencedor no histórico. O rótulo `--operator` do terminal Git é uma declaração, não atribuição autenticada; a inspeção de recibos importados comprova apenas consistência dos dados disponíveis. |
| Proteção contra instruções maliciosas importadas | `context gather / import-audit` trata conteúdo como dados, não confere autoridade ou execução, e por padrão não ecoa texto. `test_mossrail_import_boundary.py` passa pelo dispatcher real; as inspeções offline de colaboração e aprovação rendem dados sem os executar. Heurísticas sinalizam indícios, não atestam ausência. Falta inventariar e provar fronteira de não execução para os demais importadores e consumidores que fornecem dados a ferramentas/agentes. |

**BYOA 29:** o plano de merge classifica conflitos e fixa o escopo explícito.
O verificador confere dois pais e a escolha por conflito em um commit já
criado, sem certificar a árvore inteira. Nenhum deles materializa resultado,
atualiza a ref, atribui a gravação ou prova recuperação. Isso não substitui
a integração divergente transacional.

**BYOA 30:** no perfil de árvores soltas de arquivos regulares, a revisão
integral exige cobertura de todas as mudanças e comprova o inventário exato
e os blobs resultantes. A promoção local revalida a prévia pelo digest
sob trava, com CAS e sincronização da ref. Não cria commits ou reflog,
não vincula identidade autenticada e não oferece journal/rollback de Git.
As falhas de durabilidade após renomear exigem inspecionar a ponta.
Ver [guia da revisão integral](MERGE-ARVORE-INTEIRA.md).

**BYOA 31:** o perfil local opcional fixa projeto, ator e branch pela
configuração privada do host. Sua intenção imutável é sincronizada antes
do CAS, e o resultado é registrado separadamente. A conciliação observa
ponta original, candidata ou desconhecida; só pode registrar as duas
primeiras e nunca move a ref. As provas injetam falhas da aplicação antes
e depois da troca, não desligamento real do dispositivo. Arquivos e
rótulos do mesmo UID não autenticam um agente de forma independente.
Veja [journal local de promoção](MERGE-JOURNAL-LOCAL.md).

**BYOA 32:** o perfil de RPC/MCP exige política, ator, projeto,
executável explícito e pin. Limita quadro/bytes de transporte e tentativas
nativas por sessão, e até duas chamadas nativas concorrentes entre
sessões cooperativas do mesmo diretório privado e da mesma identidade
de workspace. A vaga cobre a execução pinada e não passa ao subprocesso.
Não limita sessões legadas, outros diretórios, processos do mesmo UID
fora do perfil nem todo o host. Esgotar saída pode impedir a entrega
da resposta, não desfaz uma transação já confirmada. Guia:
[orçamento de executor](ORCAMENTO-EXECUTOR-LOCAL.md).

**BYOA 33:** a auditoria tipada do contexto aceita texto, JSON, contêiner
PNG e HTML, sem devolver seu conteúdo ou conferir autoridade. O catálogo
distingue trilhas testadas e superfícies mapeadas em código. No Game View,
o SHA-256 do arquivo original é apenas identidade de bytes; HTML não é
anexado e o convidado WASM fica no player separado. Arquivo inválido
remove o jogo anterior. O teste é Chromium offline; não prova ausência
de falhas de navegador ou exaustão de recursos no WASM. Guia:
[fronteiras de importação](FRONTEIRAS-IMPORTACAO.md).

**BYOA 34:** `merge-rollback` reabre a intenção e o resultado do merge
anterior sob o grant exato (com permissão de rollback desde o princípio),
fixa a ponta existente e prova um commit corretivo descendente que
restaura a árvore inteira. A prévia não grava; a execução usa intenção
própria e CAS sob trava. Nenhuma atualização posterior é sobreposta.
Duas correções concorrentes produziram um único avanço, e a conciliação
distingue as pontas original, corretiva e terceira sem mover a ref.
Falhas de aplicação injetadas antes e depois do CAS comprovaram
recuperação da intenção pendente; não houve teste de perda de energia.
Esse recorte não cobre correções depois de trabalho intermediário,
rewind, remotos ou autoria independente. Guia:
[correção auditada de merge](ROLLBACK-GIT-LOCAL.md).

## O que fecha a próxima lacuna

1. **Identidade e recuperação com separação de privilégios**: separar
   a autoridade do executor, proteger um registro verificável de autoria
   de refs, e mapear a recuperação além da correção de um único merge.
   A correção já provada preserva o histórico e não sobrepõe trabalho
   posterior. O journal local registra a operação, não autentica autoria.
2. **Fronteira do executor gerenciado**: separar broker/credenciais do
   executor, mapear os lançamentos cobertos e não cobertos, provar limites
   agregados e falha fechada com caminhos reais. Não declarar portas
   legadas isoladas pela existência de uma opção.
3. **Ampliar colaboração e importação sem alargar autoridade**: cobrir
   operações relevantes do editor e fluxo de branches, mantendo revisões
   e atribuição; mapear importadores e testar seus pontos de execução/decisão.
   Aprovação remota, troca automática de chave e presença não estão
   expressamente exigidas pelo texto do §13. São lacunas de produto
   descritas nos checkpoints, não motivos isolados para redefinir o aceite.
   Qualquer futuro transporte remoto precisa de modelo e prova próprios.

**BYOA 35:** o grant v2 fixa a chave pública Ed25519 do ator para a
promoção e a correção gerenciadas. O recibo independente amarra o digest
exato, a operação e a janela curta, e é revalidado sob trava. A conciliação
relê a assinatura registrada mesmo vencida, sem reutilizá-la para gravação.
Isso atribui aprovação à chave, não identifica quem executou o CAS nem
protege o journal de um host comprometido. O perfil legado continua
disponível, não passa a exigir chaves. Guia: [aprovação assinada](APROVACAO-GIT-ASSINADA.md).

**BYOA 36:** o CLI nativo exige arquivos comuns sem links para a
entrada implícita e dependências de projetos legados, sem fallback por
entrada presente inadequada. A bateria de consumidores passa pela
leitura de contexto, importação PNG/glTF, grafo nativo, empacotamento e
editor real. Os testes não transformam o runtime direto em sandbox,
não protegem contra alterações concorrentes do filesystem por processos
externos e não cobrem todos os consumidores ou recursos de host.

## Evidências arquivadas

[22: base defensiva](evidence/BYOA-22-SAFETY-PARTIAL.json) ·
[23: transações aprovadas e inspeção](evidence/BYOA-23-SAFETY-PARTIAL.json) ·
[24: runner e retenção](evidence/BYOA-24-SAFETY-PARTIAL.json) ·
[25: handoff do editor](evidence/BYOA-25-SAFETY-PARTIAL.json) ·
[26: refs Git](evidence/BYOA-26-SAFETY-PARTIAL.json) ·
[27: operador e época](evidence/BYOA-27-SAFETY-PARTIAL.json) ·
[28: editor ao vivo](evidence/BYOA-28-SAFETY-PARTIAL.json) ·
[29: revisão de divergências](evidence/BYOA-29-SAFETY-PARTIAL.json) ·
[30: revisão integral e promoção CAS](evidence/BYOA-30-SAFETY-PARTIAL.json) ·
[31: journal privado e conciliação](evidence/BYOA-31-SAFETY-PARTIAL.json) ·
[32: orçamento cooperativo](evidence/BYOA-32-SAFETY-PARTIAL.json) ·
[33: fronteiras de importação](evidence/BYOA-33-SAFETY-PARTIAL.json) ·
[34: correção auditada de merge](evidence/BYOA-34-SAFETY-PARTIAL.json) ·
[35: aprovação assinada de refs](evidence/BYOA-35-SAFETY-PARTIAL.json) ·
[36: consumidores de importação](evidence/BYOA-36-SAFETY-PARTIAL.json).
