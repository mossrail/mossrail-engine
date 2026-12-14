# Abrir um jogo pelo manifesto Mossrail

O runtime e o validador nativos aceitam tanto a pasta do jogo quanto seu
`mossrail.toml`. Exemplo usando o manifesto v1 emitido pelo Kit:

```sh
./mossrail --workspace meu-jogo project migrate --id meu-jogo
./mossrail --workspace meu-jogo project check --strict
build/engine --validate meu-jogo/mossrail.toml
build/engine --project meu-jogo --frames 200 --headless 1 --out /tmp/replay-do-jogo
```

- Na abertura por pasta, `mossrail.toml` presente toma precedência. Erro no
  manifesto não provoca fallback silencioso. Sem manifesto, permanece
  `project.json` primeiro e `project.toml` como alternativa.
- Abrir `project.json` ou `project.toml` diretamente mantém o comportamento
  antigo, mesmo na presença de um manifesto; serve para verificar a entrada
  legada explicitamente.
- O manifesto usa `schema = "mossrail.project/v1"`, `id`, `entry` e
  `legacy_roots`. A entrada pode ser `project.json`, `project.toml` ou um
  arquivo JSON/TOML em `scenes/`, `settings/` ou `data/`. No modo manifesto,
  os caminhos de assets são sempre relativos à **raiz do jogo**, mesmo
  quando a entrada está aninhada. `--input` e `--out` são argumentos da CLI
  e não mudam em função da raiz.
- O modo manifesto recusa caminhos absolutos, componentes ocultos ou de
  subida, caracteres de controle, caminhos privados conhecidos, links
  simbólicos e hard links, inclusive nos assets carregados pelo jogo.
  Aceita apenas manifesto de até 16 KiB. Os diagnósticos começam por
  `MR_PROJECT_`.
- Essa validação não é um sandbox de SO. Em especial, a checagem de tipo
  e a leitura são operações distintas: não abra projeto que outra pessoa
  possa alterar durante a execução. O loader não verifica o
  `mossrail.lock` nem impõe o layout completo. Use o `project check --strict`
  do Kit para verificar o lock e diagnosticar divergências antes de executar.

Prova reproduzível: `python3 tests/native_project_manifest.py build/engine`.
O teste migra Ronda Neon pelo Kit, valida a entrada e compara byte a byte a
telemetria de 200 quadros e o ECS final ao abrir pela pasta, pelo manifesto,
por entrada TOML aninhada e pelos formatos antigos. Também verifica
manifests malformados, ausência da entrada e caminhos não permitidos.

O loader cobre apenas uma parte do tópico 71: não acrescenta migração
automática de versões, validação de plataformas ou empacotamento de jogos.
