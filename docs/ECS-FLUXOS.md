# Fluxos de sistemas ECS (§3)

```sh
./mossrail ecs-flow run --plan fixtures/ecs-flow/workshop.json
```

O plano `mossrail.ecs-flow/v1` usa comandos de inicialização da
[biblioteca ECS nativa](ECS.md) e sistemas com dependências explícitas.
A consulta declara `all`, `none` e `select`. Cada sistema pode consultar,
somar um escalar (literal ou recurso compartilhado), escrever/remover uma
linha, criar/destruir entidades ou resolver hierarquia 2D. Os recursos são
valores imutáveis por execução, não variáveis globais de outros projetos.
Tags são componentes de esquema vazio; os templates de tags compartilham
a mesma forma de valor. Um tipo personalizado é aceito pelas mesmas
definições refletidas usadas pela engine nativa.

O escalonador agrupa sistemas prontos cujas leituras/escritas de
componentes não conflitam. As consultas da onda usam cópias do mesmo
snapshot e podem executar em até quatro processos simultâneos. Os
comandos são reunidos em ordem estável e validados em um batch nativo
antes de publicar a próxima revisão em memória. Criação, remoção de entidade
e resolução hierárquica são barreiras isoladas. Uma consulta para sistema
mutante com mais de 250 resultados é rejeitada, não truncada.

O relatório contém as ondas, consultas observáveis, grupos por assinatura de
componentes, links de pai com geração e eventos entre ondas. O índice de
arquétipos inspeciona os dados efetivos, não reimplementa o armazenamento
tipado da simulação 2D. Uma tag `Temporary` pode ser usada em sistemas de
limpeza sem reutilizar o handle anterior. `select` exporta um snapshot só
com os tipos pedidos, preservando slots e gerações e passando por
reimportação nativa.

A replicação deste fluxo é local e independente de transporte. Um delta
estrutural liga o hash base ao hash alvo e indica slots, gerações,
remoções e linhas alteradas. Aplicar na base errada, adulterar o resultado
ou reutilizar uma geração antiga causa erro. A prova reimporta a réplica
pelo motor e compara com o estado final nativo. Não abre sockets nem
substitui o sistema de multiplayer.

No exemplo, `advance` e `recharge` escrevem em tipos disjuntos. Em três
ticks, a posição chega a 19 e a carga a 8. O slot temporário é destruído e
fica vago com geração 2. `make test-ecs-flows` testa uma reutilização real
e falhas por colisão de dependências, ciclos, projeção e delta.
