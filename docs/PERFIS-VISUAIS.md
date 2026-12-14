# Perfis visuais declarativos (§46)

Use um grafo de valores tipados para preparar e inspecionar um resultado de animação, material, VFX, comportamento ou shader. O comando emite um relatório JSON. Não instala a receita na cena, não inicia gameplay e não executa código que venha do plano.

## Fluxo reproduzível

Da raiz da Mossrail, com `build/engine` compilado pelo `make`:

```sh
./mossrail --workspace . visual-script profile --plan fixtures/visual-profile/animation.json
./mossrail --workspace . visual-script profile-diff \
  --before fixtures/visual-profile/animation.json \
  --after fixtures/visual-profile/animation.json
PIN=$(sha256sum fixtures/visual-profile/animation.json | cut -d' ' -f1)
./mossrail --workspace . visual-script profile-edit \
  --plan fixtures/visual-profile/animation.json --node origin --value 141 --expected-sha "$PIN"
```

O exemplo usa a cena Clareira existente e seu nó Onça. O grafo calcula X em 137 e 161 nas amostras 0 e 2.400 ms. Confira `artifact.motion` para a animação emitida e `artifact.preview` para as duas capturas nativas temporárias (hash, tamanho, tempo e se os bytes mudaram). O diff acima não deve apontar mudanças. A edição devolve o documento em `candidate`, sem sobrescrever a fixture: salve separadamente se desejar, faça o diff estrutural e rode `profile` novamente para validar o domínio e a prova. O `profile_sha256` fixa os bytes exatos do plano, inclusive espaço em branco; não autentica autor. Uma revisão divergente falha com `MR_PROFILE_CONFLICT`. Só constantes únicas no grafo principal podem ser editadas, sem trocar número por booleano ou vice-versa.

## Contrato do grafo

O JSON exige exatamente `schema: "mossrail.visual-profile/v1"`, `domain`, `graph`, `samples`, `scene` e `target`. Use caminhos relativos ao workspace. Cada amostra é `{"time_ms":0,"bindings":{"stride":0}}`; as chaves de `bindings` devem casar com todas as portas declaradas, e tempos inteiros entre 0 e 120.000 ms devem crescer estritamente. Há 1–32 amostras, plano de até 128 KiB e até 128 nós por escopo, 16 subgrafos e 4.096 unidades de avaliação por amostra.

- `graph.inputs` declara portas `number` ou `bool`; `graph.outputs` mapeia nomes de saída a IDs de nó; `graph.nodes` é a lista de nós do escopo principal.
- Constante: `{"id":"gain","op":"const","value":3}`. Entrada: `{"id":"value","op":"input","name":"stride"}`. Operação: `{"id":"result","op":"mul","args":["value","gain"]}`.
- Operações do avaliador: `add`, `sub`, `mul`, `div`, `lt`, `eq`, `and`, `or`, `not`, `clamp` (valor, mínimo, máximo), `select` (condição, sim, não). `repeat-add` soma o segundo argumento ao primeiro por `count` iterações (inteiro de 0 a 32). Não há repetição ilimitada.
- `graph.subgraphs` mapeia o nome de cada subgrafo a `{params,nodes,result}`. Os parâmetros se tornam portas locais com acesso por `input`; invoque com `{"id":"combined","op":"call","name":"adjust","args":["value"]}`. Sem subgrafos, use `{}`.
- O avaliador rejeita referência ausente, ciclo/recursão, tipo incompatível, divisão por zero e número não finito. A seleção de valor não pula a avaliação dos ramos. O relatório devolve saídas e trace por amostra com operações e valores efetivamente avaliados.

## Destinos e limites

| Domínio | Saída |
| --- | --- |
| `animation` | Exige cena v1, alvo existente, duas ou mais amostras e saídas `x,y,rotation,scale_x,scale_y`. Emite `visual.motion` compatível com o renderizador e comprova a prévia em cópia temporária, sem alterar a fonte. |
| `material` | Regras de cor/luz, saturação e contraste; com cena, prévia de grade de uma captura nativa na primeira amostra. Não é um material executado a cada quadro. |
| `vfx` | Propriedades do contrato nativo `editor_effects` na primeira amostra: âncora, luz, cor, partículas e áudio. A emissão das propriedades não liga o efeito em nenhuma cena. |
| `behavior` | Intenção tipada na primeira amostra: saídas `enabled,intent,priority`. Não move atores nem executa IA de gameplay. |
| `shader` | Gera etapas GLSL ES 3.00 de um subconjunto tipado do grafo, com entradas UV numéricas permitidas e saídas numéricas `red,green,blue,alpha`. Exige compilação e link no verificador local EGL/GLES (Mesa no ambiente de regressão); não recebe GLSL arbitrário do plano nem instala shader novo no renderer. |

No perfil sem cena nem alvo, use `"scene":null,"target":null`. O domínio decide quais saídas são úteis e quais são obrigatórias; passar pelo avaliador não garante passar pelo adaptador e pelo backend. `visual-script run` continua sendo o caminho do grafo de eventos já suportado: não confunda seus eventos com os perfis de preparação acima. Não há alteração no editor de nós nem aplicação automática desses artefatos ao runtime.
