# Efeitos 2D autorais consumidos pela cena jogável

No editor aberto localmente, use **Editar → Prévia de efeitos** e escolha um
ponto da cena, um raio/cor para a luz, uma emissão de partículas e/ou uma nota
chiptune. Salve e exporte a cena. Em um projeto de plataforma ou RPG top-down,
indique o JSON exportado no campo `collision_scene` do manifesto.

`editor_effects` v1 aceita uma origem mundial, uma luz radial, um emissor e uma
nota. O runtime valida toda a receita antes de iniciar. A luz usa Screen com
intensidade quantizada na paleta nativa; partículas de dois pixels são calculadas
analiticamente no tick. A reprodução usa o Mixer e onda quadrada, em ciclos da
duração autoral (dois segundos sem timeline, mínimo de meio segundo para o retrigger
de áudio). Os efeitos não alteram o estado de simulação nem requerem som headless.
Emissões não têm estado acumulado a restaurar; o checkpoint fixa a configuração.
A saída Web WASM utiliza o mesmo código do runtime, não uma reimplementação JS.

A prévia Canvas/Web Audio no editor não é o renderer indexado do jogo. Para
avaliar cores e áudio finais, abra a build portátil na aba **Jogo** ou renderize
pelo CLI. A prévia permite ouvir a nota por ação explícita. Nenhuma luz 3D,
mistura de múltiplos emissores ou integração com sombras nativas é implícita.

## Verificação

```sh
python3 tests/runtime_scene_effects.py build/engine
CHROMIUM=/caminho/chromium node tests/test_editor_scene_effects.cjs tools/scene-editor.html build/engine --runtime-roundtrip
```

O primeiro teste separa luz, partículas e áudio em saídas nativas reais da Ronda
Neon, repete a receita e verifica que o estado jogável não mudou. O segundo edita
a receita pelo formulário, faz o download e usa esse JSON na execução nativa.

Para juntar efeitos e volumes no teste portátil, gere uma cópia de teste:

```sh
python3 tests/runtime_scene_effects.py --fixture-dir /tmp/scenefx-project --include-volumes
python3 tools/build_portable_runtime.py /tmp/scenefx-project --wasi-sysroot /caminho/sysroot --out /tmp/scenefx-web
CHROMIUM=/caminho/chromium python3 tests/portable_runtime.py --engine build/engine --project /tmp/scenefx-project --input /tmp/scenefx-project/input.json --build /tmp/scenefx-web --frames 200
```
