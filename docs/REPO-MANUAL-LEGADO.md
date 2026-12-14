# Mossrail Engine

**An AI-native game engine built for agents to build, test, and ship games.**

Mossrail gives AI agents versionable scene files, a command-line workflow, deterministic replays, and visual and audio proofs they can check before exporting. The 2D runtime is the most mature part; 3D tools are experimental.

Engine AI-native para agentes de IA criarem jogos. Monte cenas e áudio a partir de arquivos de texto e use renders, replays e telemetria para iterar. O nome anterior era Oficina; comandos, formatos de arquivo e projetos existentes continuam compatíveis.

O [guia de produção 1.0.3](WORKSHOP.md) traz o fluxo de direção, revisão e captura e liga as provas reproduzíveis aos arquivos que o agente edita.

## Abrir e verificar um projeto

O [kit de projetos](docs/PROJECT-KIT.md) cria a estrutura de produção e os
arquivos `mossrail.toml` e `mossrail.lock` sem substituir fontes legados.
Use `./mossrail --workspace JOGO project check --strict` antes de executar
`./build/engine --validate JOGO` ou `./build/engine --project JOGO`.
A entrada JSON/TOML antiga continua disponível.

## Stack

**C++20, GCC, GNU Make e zlib.** O GCC padrão do Debian oferece ligação estática da biblioteca C++, da libc e da zlib, com diagnósticos de compilação por arquivo, linha e coluna. Os módulos recompilam separadamente, o Make rastreia as dependências dos cabeçalhos e a configuração Release usa `-O2`. O binário usa um framebuffer de índices de 8 bits e um mixer PCM em memória. O código da engine escreve PNG indexado, GIF com LZW e WAV. A zlib compacta o PNG. Os parsers de JSON e TOML são cabeçalhos MIT incluídos no repositório, portanto a compilação funciona offline depois de instalados os pacotes Debian.

Rust com uma toolchain musl e Zig também seriam opções para gerar um ELF estático. Para este projeto, o GCC permitiu usar diretamente a toolchain disponível no Debian e manter o instalador em dois pacotes. C reduziria o custo de compilação dos parsers, mas exigiria gerenciar manualmente a memória e os tipos das estruturas de projeto. O tempo de exportação varia conforme a escala, o tamanho da janela do GIF e a cena.

## Árvore

A [estrutura canônica e seus pontos de entrada](docs/ENGINE-LAYOUT.md) estão
indexados por namespace, sem remover endereços anteriores. O guia de
[contribuição](CONTRIBUTING.md) descreve testes locais e artefatos revisáveis.
A árvore abaixo resume os diretórios de implementação C++ legados.


```text
pixel-engine/
├── author/                 # assets, rigs, direção, mistura e EDL
├── audio/
│   ├── audio.hpp
│   ├── mml.cpp
│   └── synth.cpp
├── cli/
│   └── main.cpp
├── core/
│   ├── project.hpp
│   ├── render.cpp
│   ├── run.cpp
│   ├── scene.cpp
│   ├── scene.hpp
│   └── types.hpp
├── graphics/
│   ├── export.cpp
│   ├── graphics.hpp
│   ├── renderer.cpp
│   └── text.cpp
├── parsers/
│   ├── data.cpp
│   ├── data.hpp
│   ├── project.cpp
│   └── toml.cpp
├── physics/
│   ├── aabb.cpp
│   ├── dungeon.cpp
│   └── physics.hpp
├── templates/
│   ├── platformer.cpp
│   ├── roguelike.cpp
│   ├── scaffold.cpp
│   ├── template.hpp
│   └── topdown.cpp
├── third_party/
│   ├── nlohmann/
│   ├── tomlplusplus/
│   └── zlib.LICENSE
├── demos/
├── evidence/
├── schemas/
├── tests/
├── AI_AGENT_GUIDE.md
├── install.sh
├── LICENSE
├── Makefile
└── README.md
```

## Debian

Com `build-essential` e `zlib1g-dev` instalados, execute `make -j2` e use `./build/engine`. O instalador usa `PREFIX` ou `~/.local` por padrão. Use `./install.sh --prefix "$PWD/local"` para um destino próprio. `--apt` autoriza instalação de pacotes ausentes e `--global` escolhe `/usr/local/bin/engine`. O smoke decodifica os arquivos de mídia e confere quadros, amostras e objetivo antes de instalar. `make test` usa Python 3 e Pillow como ferramentas de desenvolvimento.
```sh
engine --new meu_jogo --template platformer
engine --validate meu_jogo --input meu_jogo/input.json
engine --project meu_jogo --frames 120 --input meu_jogo/input.json --out renders
```

O [manual para agentes](AI_AGENT_GUIDE.md) descreve o esquema de projeto, a notação musical, os presets e a saída JSON. O código da engine, os exemplos de arte e os projetos gerados são distribuídos sob a licença MIT. As licenças das dependências estão em `third_party/`.


A extensão de autoria preserva os templates e comandos 1.0. Consulte o [changelog](CHANGELOG.md), a [auditoria de compatibilidade](AUDIT_BASELINE.md), os [jogos e pilotos](demos/README.md) e o [estado dos marcos](ROADMAP.md).

## Licenciamento

O código novo segue MIT, com os avisos das bibliotecas vendorizadas em `third_party/`. Os clipes, desenhos e layouts de demo foram criados para a engine e têm procedência declarada nos projetos. O exportador opcional usa um FFmpeg instalado à parte por linha de comando. O binário da engine não incorpora FFmpeg ou x264. FFmpeg pode ser LGPL ou GPL conforme o build local e libx264 é GPL no build FFmpeg usado. O encoder não é incluído na distribuição da engine. As condições de uso e redistribuição dos codecs variam com build, modalidade de distribuição e jurisdição.

## Ateliê de produção

Veja o [manual do ateliê](STUDIO.md), o [contrato de direção visual](DIRECAO_DE_ARTE.md) e o [inventário de gates](GATES.md). O comando `engine atelier run --in atelier.json --out NOVO_BUNDLE` produz a prova de ambiente, capa, interface e animação com os passes editáveis. A versão 1.0 permanece no caminho legado.

## Oficina preview 1

Veja [OFICINA.md](OFICINA.md) para desenhar, atravessar e revisar a mesma planta com os comandos nativos novos.

Veja [PARIDADE-GODOT.md](PARIDADE-GODOT.md) para a navegação em grade e os critérios de comparação.

Veja [Paridade 06](PARIDADE-06.md) para as provas da Mesa, runtime, APK de teste e benchmark.

[Versioned agent reference](docs/REFERENCIA-AGENTES.md): local CLI/MCP, schemas, diagnostics and executable recipes.
[Mossrail Scene Editor](docs/MOSSRAIL-EDITOR.md): offline editor, asset browser and illustrated sample.
[Scene authoring and spatial tools](docs/EDITOR-SCENE-AUTHORING.md): transforms, prefab pins, terrain and runtime effects.
[Spatial scene editor](docs/EDITOR-SCENE-SPACE.md): native Space3D and Maquette editing offline.
[Replay and diagnosis](docs/REPLAY-WORKFLOW.md): record, investigate divergences, seek checkpoints and export a minimal local reproduction.

## AI-native development

The [official specification](MOSSRAIL_SPECIFICATION.md) describes the complete target, while the [75-topic register](docs/REQUIREMENTS.md) tracks what is partial or pending. Build with `make -j2`, then use `./mossrail capabilities`. The [agent surface](docs/AGENT-SURFACE.md) works via local CLI, JSON-RPC and optional MCP stdio, without a model or network. See [llms.txt](llms.txt) for a compact document map.
