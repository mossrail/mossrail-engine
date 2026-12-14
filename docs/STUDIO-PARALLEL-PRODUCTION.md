# Produção paralela local

`python tests/acceptance_studio_parallel.py` exercita duas instâncias reais da CLI trabalhando simultaneamente nos seletores de cena e assets do Ronda Neon. As revisões cruzadas entram no mesmo diário. O teste produz um conflito de edição atrasada, restaura somente a tarefa escolhida, preserva as alterações independentes e abre a cena recuperada no runtime.

Use um diretório privado existente por produção. Envie um objeto JSON por stdin para `python tools/mossrail_studio_parallel.py --state-dir /caminho/canonico`. A operação inicial é `{"action":"init","plan":{"bible":{"version":1,"rules":["Preserve o design aprovado."]},"budget":2,"resources":{"scene":{"ronda":{"fog":28}}},"tasks":[{"id":"nevoa","owner":"arte","reviewer":"design","branch":"studio-nevoa","selectors":["scene.ronda.fog"],"dependencies":[],"cost":1}]}}`.

- `inspect` lista fila, contratos, cabeçalhos, recursos e bloqueios.
- `claim` e `submit` exigem o dono. `submit` recebe `patch`, um mapa de seletores contratados para novos valores.
- `review` exige o revisor distinto. Informe `comment`; a CLI mescla folhas compatíveis ou indica o conflito sem alterar o resultado.
- `rebase` atualiza a base de contrato em conflito. `abandon` libera bloqueios de uma tarefa não integrada.
- `snapshot` com `head` consulta uma revisão imutável pelo hash. `restore` com `expect_head` e `comment` só devolve os valores anteriores se não remover trabalho mais novo ou quebrar dependências já em uso.

As operações de contrato recebem `task` e `actor`. Os locks são por seletor e os créditos são unidades declaradas de planejamento, não um limite do sistema operacional. O diário é local, com transações sob flock e atualização atômica; os rótulos de ator não autenticam ninguém. As branches desta fila são identificadores lógicos; o fluxo Git real existente permanece em `./mossrail collab`. A fila mescla descritores de assets por hash, não arquivos binários, e não altera arquivos do jogo automaticamente.
