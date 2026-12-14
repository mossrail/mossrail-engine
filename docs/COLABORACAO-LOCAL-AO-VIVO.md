# Colaboração local ao vivo: posição em uma cena

Duas ou mais sessões do editor podem ler e propor alterações de posição
na mesma cena por meio de um host Mossrail local. O editor conserva o
layout existente; a sessão é aberta manualmente pelo menu do editor.
A gravação usa o mesmo despacho gerenciado e a mesma revisão de cena
do fluxo offline. Não há sincronização silenciosa de outras edições.

## Preparação pelo operador

1. Selecione um workspace e **uma** cena, pelo caminho relativo. Use uma
   política externa ao workspace, de propriedade do operador. Na regra
   de cada ator para o ID de projeto escolhido, conceda `scene.query`
   para leitura e, se necessário, `scene.apply` com operação `set_local`
   no diretório da cena. Não conceda ferramentas ou diretórios extras
   apenas para habilitar a colaboração.
2. Gere um token novo e independente para cada ator usando um gerador
   criptográfico: 32 bytes aleatórios representados por 64 caracteres
   hexadecimais minúsculos. Calcule SHA-256 sobre o texto ASCII exato de
   64 caracteres, sem quebra de linha. Compartilhe o **token** só com
   o ator correspondente pelo canal privado já controlado pelo operador.
   Não o coloque na URL, em argumentos do shell, nos arquivos do projeto,
   em capturas de tela ou em logs. O arquivo de configuração guarda
   somente o hash, nunca o token.
3. Salve a configuração em um arquivo regular privado (por exemplo,
   modo `0600`), pertencente ao operador, fora do workspace e sem
   links. São aceitas de 1 a 16 entradas. Exemplo de **formato**, com
   marcador que deve ser substituído pelo SHA-256 real:

   ```json
   {
     "schema": "mossrail.live-lanes/v1",
     "lanes": [
       {"actor": "editora-um", "token_sha256": "SUBSTITUA_PELO_SHA256"}
     ]
   }
   ```

4. Inicie o host com binário confiável e seu SHA-256 obtido de fonte
   confiável pelo operador. O pin é obrigatório; não use o hash indicado
   pelo projeto. Em `--port 0`, a porta disponível é escolhida localmente.

   ```sh
   python3 tools/mossrail_collab_live.py \
     --workspace PROJECT --policy /privado/politica.json \
     --project-id world --lanes /privado/lanes.json \
     --scene rooms/demo.json --engine ENGINE --pin SHA --port 0
   ```

Abra a **URL exata** mostrada na saída do host. Não troque o nome do
host ou a porta: o editor e as requisições POST precisam usar a mesma
origem local. Não publique essa porta, não monte proxy reverso e não
habilite encaminhamento ou túnel. O serviço é para loopback, não para
acesso remoto.

## No editor

1. Abra a ferramenta de colaboração local ao vivo pelo menu e conecte
   manualmente com o token do ator. Use perfis ou sessões de navegador
   que correspondam ao uso autorizado; o token é uma credencial de
   posse, não uma prova de identidade pessoal.
2. Leia a cena oferecida pelo host. Prepare a posição de um nó. O fluxo
   cobre **posição**, não a exportação da cena inteira, rotação, escala,
   novo nó, exclusão ou pedidos de aprovação. Confira o nó e a posição
   antes de enviar.
3. Se outra sessão já alterou a base, o host recusa a gravação
   desatualizada. Releia a cena explicitamente, confira o que mudou e
   prepare novamente só se a edição ainda for apropriada. Não há rebase,
   merge, retry de gravação nem sobrescrita automática.

## Desativação e limites

Para desativar, pare o processo do host e feche as sessões no editor.
Para substituir credenciais, mantenha o host parado, gere tokens novos,
substitua seus hashes na configuração privada e só então reinicie.
Não redistribua os tokens anteriores nem deixe rodar instâncias antigas
com a configuração anterior. A leitura de um token não amplia as
permissões da política nem permite que o cliente escolha uma cena ou
um ator diferentes do escopo configurado.

O host aceita até 100 nós na leitura e até 32 mudanças de posição
por pedido, em nós distintos. A interface do editor prepara a posição
de um nó por envio. O transporte limita cabeçalhos a 8 KiB, pedidos
JSON a 128 KiB, respostas da API a 512 KiB e conexões atendidas em
paralelo a 8. Pedidos que excedem o limite são recusados; não há
paginação nem quebra automática em lotes neste fluxo.

Este recorte usa HTTP no loopback, uma cena fixa, atores predefinidos e
política local. Não substitui TLS, identidade de rede ou isolamento
contra software arbitrário rodando com a conta do operador. Não cobre
edição colaborativa remota, resolução de merges divergentes, presença,
cursores compartilhados, autoria autenticada ou colaboração geral para
todas as ferramentas do editor. O §13 segue parcial.

Veja também [Segurança e colaboração](SEGURANCA-COLABORACAO.md) e
[Aprovações do operador](APROVACOES-OPERADOR.md). Aprovações continuam
fora desta sessão ao vivo.
