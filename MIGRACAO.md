# Oficina Preview 5 · Preparar migração sem acoplar a engine a um jogo

## Checkpoint nativo 2D

```sh
mkdir -p saves
build/engine scene session --in CENA.json --saves saves
```

Cada linha é um pedido JSON independente. Exemplos:

```jsonl
{"action":"e","ticks":12,"audio":true}
{"inspect":true}
{"save":"slot-1"}
{"action":"interact"}
{"load":"slot-1"}
{"end":true}
```

- Há três espaços manuais e o nome reservado `auto`, acessível pela CLI e API local. Não há autosave por padrão. O diretório deve existir e ser dedicado ao jogo/sessão.
- Salvar substitui somente o espaço selecionado, com escrita temporária, sincronização do arquivo e publicação por rename. Não houve teste de queda de energia. Uma sessão não recebe caminhos do navegador.
- A essência do checkpoint é uma sequência compactada de entradas por tick. O motor reconstrói todos os estados (inclusive poses, diálogo, partículas e mixer) num palco novo e só troca a sessão ativa após validar a revisão e reconstruir o percurso. A restauração não reproduz áudio antigo pelo cliente, nem reemite eventos de interação anteriores. O replay também permite auditar como se chegou ao ponto.
- A revisão inclui cena e a lista de dependências encontrada pelo motor. Um checksum detecta danos acidentais, não autentica resultados. Esses saves são locais e não servem para validar placar público. Alterar a cena ou uma dependência impede reaproveitar automaticamente aquele save. Não há conversão de saves entre edições.
- O envelope é limitado a 256 KiB. O replay respeita o limite autorado de até 3.600 ticks, e a retomada tem custo proporcional aos ticks gravados. Não é uma serialização compacta de sessões longas, nem um save de campanha entre cenas.
- Com `--out`, um carregamento reinicia o registro no ramo carregado. A trilha exportada contém o estado daquele ramo, sem passos descartados pela retomada. Checkpoints preservam a flag debug por trecho; o roteiro de produção exportado, assim como antes, não é uma gravação de overlays de debug.

### Cliente local

```sh
python3 tools/oficina_player.py --scene CENA.json --saves saves
```

Abra o endereço local impresso. Com saves habilitados, a sessão abre pausada: use **Retomar** ou **Carregar**. Pausar impede novas entradas e interrompe áudio do cliente; ocultar a aba pausa sem retomar automaticamente. Um pedido já em trânsito pode terminar. Esse cliente exige o processo nativo e fica restrito a 127.0.0.1. Não publique esse servidor. Não é Web export.

## Portão de paridade

Use `python3 tools/migration_gate.py plano.json`. Exporte trilhas do jogo de referência e do candidato rodando o mesmo roteiro, cada qual com suas próprias regras. Não use a saída do candidato como referência. Cada linha é um snapshot JSON de um tick lógico, em ordem crescente e sem duplicatas. O plano indica ponteiros JSON para os campos correspondentes, mesmo quando os nomes diferem:

```json
{
  "version": 1,
  "cases": [{
    "id": "escolha_e_retomada",
    "baseline": {"path": "antes.jsonl", "tick": "/tick"},
    "candidate": {"path": "depois.jsonl", "tick": "/tick"},
    "fields": {"escolha": ["/state/choice", "/save/branch"]},
    "coverage": [{"field": "escolha", "equals": "aceitar", "min": 1}]
  }]
}
```

O relatório grava SHA-256 do plano e das trilhas, tamanho de cada sequência, primeiro desvio e cobertura dos comportamentos obrigatórios. Um campo ausente não vira nulo. A igualdade é estrita: booleano não equivale a número. Códigos de saída: 0 para paridade e cobertura, 1 para divergência ou cobertura insuficiente, 2 para entrada inválida. Um replay curto que ignora um comportamento obrigatório pode mostrar frames iguais e ainda falha.

## O que ainda impede substituir um jogo publicado

| Prova necessária | Estado nesta versão |
|---|---|
| Retomar um palco em diálogo ativo com a mesma imagem, estado e áudio seguinte | Testado em processos nativos separados |
| Salvar e carregar pelo protocolo HTTP local | Testado em loopback |
| Recuperar campanha longa entre mapas, com schema de economia/roster e migração entre versões de save | Pendente |
| Runtime Web autônomo, instalação zero, assets e áudio empacotados | Pendente |
| Validar regras de tabuleiro, CPU, auto-batalha, repetição, reset e progressão contra a versão de referência | Ferramenta de paridade testada com dados sintéticos; compatibilidade do jogo não executada |
| PC, Android em retrato/paisagem e tablet, incluindo foco de diálogo e gesto de áudio | UI local alterada; validação visual e física pendente |
| Ranking validado do lado do servidor, isolado de saves, com regras idênticas | Pendente; nenhuma alteração em servidor existente |

Não declare migração pronta com uma linha pendente que afete o jogo. Depois de provar todas as linhas aplicáveis, compare um build privado com a referência aprovada e tenha rollback antes de trocar a publicação.
