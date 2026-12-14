# Prefabs vinculados e fixados por revisão

Um manifesto fora do JSON da cena conserva os vínculos autorais
sem depender da cópia editável do editor. O manifesto contém o caminho
da cena-base e o de cada prefab, com SHA-256 dos bytes exatos. Duas
instâncias podem apontar para o mesmo prefab e ter pais ou transformações
diferentes. Se a fonte mudar, a materialização falha até que o autor
revise e aprove o novo hash. Não há atualização silenciosa.

## Formato v1

```json
{
  "schema": "mossrail.linked-prefabs/v1",
  "scene": {"path": "scenes/base.json", "sha256": "<hash de pin>"},
  "instances": [
    {
      "id": "Farol do pátio",
      "parent": "Pátio",
      "source": {"path": "prefabs/farol.json", "sha256": "<hash de pin>"},
      "local": {"position": [7, 20], "rotation_degrees": 15}
    }
  ]
}
```

Paths são relativos à raiz do workspace explícito. Use o resultado de
`pin` como o objeto `scene` ou `source`. O prefab é um JSON v1 com uma
raiz, como os ramos salvos pelo editor. Pode ter filhos, colisores,
sprites PNG embutidos e timeline. Camera e mapa são da cena-base. O pai
de uma instância é um ID da cena-base ou `null`. Uma transformação
omitida é identidade. A saída inclui um nó-contêiner por instância e
remapeia seus descendentes para IDs de namespace `instância::nó`;
IDs muito longos recebem um sufixo de hash estável. Colisões de ID
falham em vez de ocultar objetos. Os vínculos da imagem e da timeline
seguem os novos IDs. Não há grafos de manifestos aninhados em v1.

## Operação

```sh
./mossrail --workspace PROJETO prefab pin prefabs/farol.json
./mossrail --workspace PROJETO prefab validate links.json
./mossrail --workspace PROJETO prefab materialize links.json > cena-local.json
build/engine scene-graph resolve cena-local.json
```

`validate` faz a mesma materialização sem emitir os dados da cena.
Produz hash do resultado e um resumo com IDs e revisões; a cena original
e os prefabs não são escritos. A saída de `materialize` é um JSON v1
comum e é validada pelo C++ real. Se a cena-base já segue o contrato visual
do editor, a saída pode ser aberta nele. Guarde o manifesto
como fonte de autoria; edição da saída materializada não volta ao
prefab. O visor Web não mantém uma conexão ao manifesto nem ao arquivo.

Para atualizar uma referência, obtenha o hash anterior do manifesto e
gere uma proposta. Todas as ocorrências daquele path na proposta
recebem a mesma revisão nova. A CLI só emite a proposta após validar
toda a cena expandida; revise a proposta e aplique-a ao arquivo por
fora da ferramenta.

```sh
./mossrail --workspace PROJETO prefab repin links.json \
  --path prefabs/farol.json --expect-old HASH_ANTERIOR > proposta.json
```

O hash é controle de revisão e não assinatura. A CLI é offline, usa o
binário C++ local de confiança, rejeita links simbólicos e físicos,
arquivos especiais e paths fora do workspace. O limite é 512 KiB por
manifesto, 128 instâncias, 16.384 nós e 8 MiB na cena materializada.
Há limites adicionais de memória e do editor para sprite e poses.
A CLI não roda nada definido por um prefab ou manifesto.

## Prova

```sh
python3 tests/test_mossrail_linked_prefabs.py build/engine --dispatcher
```

Sem `--dispatcher`, a suíte cobre a CLI Python autônoma. Ela instancia
duas vezes o mesmo prefab real, mede mundo e AABB
pelo C++, conserva as referências de sprite e poses, verifica bytes
idênticos em duas materializações e faz um re-pin explícito diante de
mudança na fonte. Também verifica recusa sem saída parcial para drift,
path de fora, symlink, pai inválido, ciclo primário e colisão de ID.
