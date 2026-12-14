![Mossrail Engine](mossrail-banner.png)

# Mossrail Engine

**Engine de jogos feita para agentes de IA.** Crie cenas, edite pixel art e teste jogos com replays reproduzíveis.

[Baixar código-fonte](https://github.com/mossrail/mossrail-engine/releases/download/art-intelligence-preview/mossrail-engine-source.tar.gz) · [Tutoriais](#tutoriais) · [Matriz dos 193 tópicos](docs/conformidade/) · [CI e benchmarks](https://github.com/mossrail/mossrail-engine/actions) · [Versões](https://github.com/mossrail/mossrail-engine/releases) · [Licença MIT](LICENSE)

![A Última Lanterna: conceito visual da partida](A-Ultima-Lanterna-Conceito-Partida.png)

*Conceito visual da partida de A Última Lanterna. Não é captura da versão jogável.*

## Rode a primeira demo

No Debian, clone o repositório ou baixe o pacote em Releases. Para clonar e executar:

~~~sh
sudo apt install build-essential zlib1g-dev python3 python3-pil
git clone https://github.com/mossrail/mossrail-engine.git
cd mossrail-engine
make -j2
./build/engine --project demos/portable/ronda-neon-gerador --input demos/portable/ronda-neon-gerador/input.json --frames 179 --visual-frame 178 --scale 1 --capture 1 --out /tmp/mossrail-ronda
~~~

Abra `/tmp/mossrail-ronda/screenshot.png` para ver o quadro capturado da demo. O pacote também inclui demos 2.5D e 3D.

## Tutoriais

1. [Compile e rode o primeiro replay](01-primeiro-replay.md)
2. [Crie seu primeiro jogo](02-primeiro-jogo.md)
3. [Abra o Workbench](03-workbench.md)
4. [Trabalhe com agentes](04-agentes.md)
5. [Valide sprites e corrija pixels sem estragar o original](05-pixel-art.md)
