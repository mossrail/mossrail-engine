# Núcleo nativo e replay por relógio

```sh
./mossrail kernel replay --project demos/portable/ronda-neon/project.json \
  --schedule fixtures/kernel/ronda-200.json \
  --input demos/portable/ronda-neon/input.json
```

Este é um ponto de entrada alternativo do binário nativo para executar a
cena real com uma agenda explícita. A rota anterior continua compatível.
Não abre tela, áudio ou GPU; os caminhos de início e limites são explícitos.

- Cada entrada declara o tempo em nanossegundos e uma máscara de pausa.
  Simulação física usa passos fixos, com orçamento de recuperação de
  atraso, e apresentação acumula passos variáveis. O relógio carrega a
  fração da escala temporal e dá a razão de interpolação. Pausa de uma
  trilha não atrasa a outra e não cria ticks futuros para recuperar.
- Workers C++ têm fila limitada, snapshots de trabalho e a entrega por
  ticket. O controlador aplica a sequência de eventos/comandos na ordem
  de envio, não na de chegada dos workers.
- Um snapshot virtual nomeado contém os recursos da sessão. A recarga
  usa um worker e compare-and-swap; leitores antigos mantêm sua versão.
  O limite refere-se a dados, não a recarga de bibliotecas dinâmicas.
- O registro tipado expõe tipos, IDs persistentes, componentes e os
  sistemas consumidores. Restauração inválida não altera o estado
  ativo. Checkpoints da cena nativa são lidos e regravados na mesma
  representação, como verificação de recuperação sem escrever arquivos.
- Arena alinhada, pool de objetos com gerações e soma saturante SSE2
  são exercitados com valores reais. O fallback escalar tem a mesma
  semântica. O build separado de ARM64 prova compilação dos tipos de
  configuração/abstração da plataforma, não execução em hardware.
- A seleção de módulos confere dependências antes de rodar, e a extensão
  é de dados. Não carrega código arbitrário de plugins. Os logs são
  estruturados e emitidos por um destino explícito, sem relógio do host.
