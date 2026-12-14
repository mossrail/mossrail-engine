# Compreensão semântica offline

`./mossrail --workspace PROJETO context semantic` reúne código C/C++,
documentação, cenas, projetos, rigs e estado/batches ECS declarativos.
Não importa nem executa código do projeto. O escopo é explícito, relativo
à raiz e independente de rede ou modelo.

```sh
./mossrail context semantic --source core/scene_graph.cpp --source docs/ECS.md \
  --source demos/scene-visual/clareira.json --contains "Onça"
./mossrail context semantic --source core/scene_graph.cpp \
  --kind function --contains resolve --role call --limit 8
```

- `--source` aceita arquivo ou pasta; uma pasta inclui texto suportado e
  ignora JSON (selecione cada JSON explicitamente). Fontes não cobertas pelo
  parser semântico aparecem como arquivos opacos, sem alegar análise de linguagem.
- `--kind`, `--contains`, `--property`, `--purpose`, `--role`, `--target`
  e `--incoming` compõem filtros; IDs, referências e metadados vêm no mesmo
  resultado. Cada página pode retornar até 100 itens e respeita
  `--max-bytes` (1–128 KiB). Use o `next_offset` com a revisão esperada.
- `--diagnostics` lista referências inválidas, âncoras inexistentes na
  documentação selecionada, ciclos de parentesco/rig e incompatibilidades
  declarativas reconhecidas. Alvos Markdown fora do recorte são marcados como
  não indexados, não falsamente classificados como quebrados.
- `--asset caminho` acrescenta um recurso local ao recorte de análise. Recursos
  citados cujo tipo é verificável também são descobertos por metadados. Use
  `--kind asset --usage unused-within-scope` para localizar arquivos não
  referenciados nas declarações fornecidas. Nunca interprete isso como
  autorização para remover recurso, nem como análise de uso em toda a engine.

## Revisão e mudanças

```sh
# Use exatamente o mesmo escopo nos dois comandos.
./mossrail context semantic --source core --source docs/ECS.md \
  --fingerprints --max-bytes 131072 > semantica-base.json
./mossrail context semantic --source core --source docs/ECS.md \
  --baseline semantica-base.json
# A revisão vem da consulta, não do mtime de um arquivo isolado.
./mossrail context semantic --source core/scene_graph.cpp \
  --expected-revision "$REVISAO" --wait-ms 8000
```

O baseline externo só contém hashes e caminhos do recorte; não é um
registro confiável de identidade do autor. A comparação identifica adições,
mudanças e remoções entre processos. Não salve o baseline em uma pasta que
você vá indexar explicitamente como fonte JSON. O modo de espera detecta
mudança durante uma janela de 100 ms a 15 s sem daemon. Uma revisão diferente
já na primeira leitura retorna o estado novo, mas sem inventar a lista de
mudanças intermediárias. A sessão reutiliza projeções dos bytes idênticos,
religa referências sobre o recorte atual e reporta quantas fontes reutilizou.
Não há cache persistente deste composto; o índice JSON anterior ainda tem seu
próprio cache opt-in.

## Como interpretar a prova

Código C++ usa indexação lexical: declarações, namespaces, classes, funções,
includes, herança e relações de chamada/uso com posições no arquivo. Não
resolve tipos e sobrecargas arbitrárias, pré-processador completo, includes
externos ou reflexão dinâmica. Casos não resolvidos e ambíguos continuam
rotulados como tal. Markdown identifica seções e âncoras com linhas; não
resolve URLs externas nem lê o corpo de um destino só porque foi citado.
JSON fornece ponteiros precisos para as declarações e distingue recorte,
ausência e formatos incompatíveis examinados. Sistemas ECS têm dependências
quando declarados e reconhecidos; o teste de integração usa um batch do
núcleo real, não apenas uma maquete.

Valide com `make test-agent-semantic`. Os testes usam cenas da engine,
arquivos reais de código, consultas da CLI e uma sequência de edição assistida
por relógio. Não houve alteração de arte, aplicação, implantação ou teste em
dispositivo nesta etapa.
