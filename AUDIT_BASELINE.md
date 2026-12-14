# Auditoria da Pixel Engine 1.0

A revisão usou o código existente no workspace. A imagem de execução era Debian 13 amd64, com GCC 14.2.0, GNU Make e `zlib1g-dev` 1.3.dfsg+really1.3.1-1+deb13u1. O binário foi compilado a partir do fonte com `make -j4 BUILD_DIR=build/baseline`, sem instalação privilegiada. `readelf` confirmou a ausência de interpretador e seção dinâmica no executável distribuído. O runtime mínimo é C++20, zlib e os parsers já vendorizados.

Antes das alterações, foram salvas fixtures em `tests/fixtures/`. O teste `tests/legacy.py` cria os três templates com o binário sob teste, valida e aplica os roteiros 1.0 congelados, e executa duas vezes cada um sem display. O resultado é comparado a `legacy-1.0.json`, que foi gerado pelo build limpo anterior à implementação. Os checksums são de RGBA decodificado para cada quadro GIF e para o PNG final, amostras PCM e uma serialização canônica da telemetria. Os eventos ordenados e o último estado também são valores explícitos na fixture. Alterar o encoder sem mudar pixels ou PCM não exige regravar esses goldens.

| Template | Quadros | Captura | Critério |
| --- | ---: | ---: | --- |
| platformer | 120 | 60 quadros a 4× | saltos, pousos e objetivo |
| topdown-rpg | 192 | 60 quadros a 4× | diálogo, deslocamento e objetivo |
| roguelike | 120 | 60 quadros a 4× | loot, turnos e objetivo |

O código 1.0 tinha framebuffer indexado, paleta fechada, Blob 47 gerado por regra, diagnóstico de sobreposição, física dos três templates, MML e WAV mono. As matrizes de sprite tinham pivô, hitbox e duração, com seleção de pose por tick global. Não havia documento de arte em camadas, rig, timeline dirigida, EDL ou buses. Os novos caminhos são opcionais. Os três replays legados passam contra os goldens sem alteração intencional de pixels, PCM, eventos ou estado.

```sh
make -j4
python3 tests/legacy.py ./build/engine
make test
readelf -d build/engine
```

Os testes Python usam Pillow para decodificar PNG e GIF. O instalador usa o verificador C++ incluído no mesmo executável e não depende de Pillow. Os dados de tempo desta máquina estão em [evidence/benchmarks.json](evidence/benchmarks.json).
