# Fronteiras de segurança da Mossrail

## Uso local

Execute agentes com o mínimo de permissões do sistema, em uma cópia ou
projeto dedicado. A CLI local e os protocolos stdio descritos no
[manual de agentes](docs/AGENT-SURFACE.md) não abrem portas de rede.
O serviço de cenas fixa um único workspace no início e não trata dados
de cena como comandos executáveis. JSON-RPC e MCP começam em modo somente
leitura. Use `--allow-write` só em uma sessão local confiável, quando
necessário para editar cenas dentro desse workspace.

Use um sistema de arquivos local confiável. Mantenha credenciais, tokens,
arquivos pessoais e dependências externas ao projeto fora do workspace de
edição. O journal local oferece evidência de revisões e reversão, mas quem
controla o workspace pode modificá-lo. Não exponha journal, snapshots ou
pipes do processo a terceiros.

Os comandos legados e as ferramentas independentes têm fronteiras próprias,
descritas nos respectivos manuais. O serviço de cenas não é um sandbox do
sistema operacional, não protege o host de processos locais concorrentes
hostis e não atesta renderizadores, rede ou plugins futuros. Veja o
[guia de contribuição](CONTRIBUTING.md) para testes locais e revisão de
[procedência de materiais](ASSET_PROVENANCE.md) antes de empacotar.

## Relatar uma falha de segurança

Envie o relato em particular ao responsável pelo checkout ou ao mantenedor
por um canal previamente verificado. Este pacote de fonte não define
endereço público para relatos nem prazo de resposta. Não inclua dados de
projeto, credenciais, journals ou assets de terceiros. Informe a revisão,
qual interface foi afetada, ambiente e passos mínimos usando dados próprios
ou uma fixture não sensível. Não publique o relato nem arquivos do projeto
por conta desta orientação.
