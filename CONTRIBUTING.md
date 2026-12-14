# Contribuir com a Mossrail

Comece pelo [contrato para agentes](AGENTS.md), pela [especificação oficial](MOSSRAIL_SPECIFICATION.md)
e pelo [registro de aceite](docs/REQUIREMENTS.md). O registro separa o que já
funciona do que falta. Uma mudança de diretório, demo ou teste isolado não
encerra um requisito inteiro.

## Preparar e testar uma cópia local

Use Linux, compilador C++20, GNU Make e cabeçalhos do zlib. Para as suítes, tenha
Python 3 com Pillow e Node.js; os testes de exportação multimídia usam FFmpeg.
As receitas nas automações [Headless](.github/workflows/headless.yml) e
[Oficina Quality](.github/workflows/oficina-quality.yml) registram os pacotes e
comandos de referência. Para trabalhar no fonte, não instale globalmente nem
use credenciais ou serviços externos.

```sh
make -j2
./mossrail capabilities
make test
make test-tools
```

Uma prova rápida usa um projeto novo, em uma pasta temporária, sem sobrescrever
as fixtures do repositório:

```sh
work="$(mktemp -d)"
./build/engine --new "$work/check" --template platformer
./build/engine --validate "$work/check" --input "$work/check/input.json"
./build/engine --project "$work/check" --frames 120 \
  --input "$work/check/input.json" --headless 1 --out "$work/replay"
```

Para mudanças em navegação, física ou pose, o alvo `make test-parity` é
opcional e usa uma instalação do Godot, selecionável por `GODOT`. Para o
runtime Web, siga os passos do [replay portátil](PORTABLE-RUNTIME.md), com
toolchain WASI e Chromium quando necessário. Teste no ponto de entrada
que mudou: CLI nativa, editor/browser, JSON-RPC ou MCP. Diferencie
emulação, replay automatizado e teste num aparelho físico.

## Fazer uma mudança revisável

1. Fixe a revisão de entrada e preserve uma cópia antes de editar. Mantenha
   a alteração no módulo responsável, sem copiar lógica para um segundo ponto
   de entrada nem reescrever código fora do escopo. Preserve caminhos públicos
   e compatibilidade, ou documente e teste a migração.
2. Acrescente um caso reproduzível que demonstre o resultado e, quando
   pertinente, a falha anterior. Preserve os [goldens 1.0](AUDIT_BASELINE.md):
   não atualize saídas de referência só para fazer a suíte passar. Para mudança
   visual, inclua captura em escala nativa e um diff que possa ser conferido.
3. Para uma edição de cena por agente, trabalhe numa cópia, comece pela
   descoberta de capacidades e pela leitura da revisão e use
   `scene apply --dry-run` antes de gravar. Use a mesma revisão no commit e
   confira o histórico ou a reversão. O [manual da superfície de agentes](docs/AGENT-SURFACE.md)
   documenta caminhos, contratos de igualdade e modos somente leitura.
4. Na entrega local, indique arquivos e cláusulas afetados, comandos executados,
   resultados e limites conhecidos. Atualize a documentação e o registro de
   aceite quando a evidência mudar. Não publique código ou uma release como
   parte desta rotina. Para validar o pacote de fonte local, use
   `python3 tests/source_release.py`; o teste gera cópias temporárias e
   confirma o manifesto e a reprodutibilidade.

## Licenças, arte e segurança

O código próprio segue a [licença MIT](LICENSE). Preserve os avisos e licenças
em [third_party](third_party/). Registre origem, autorização e licença de
arquivos novos no [registro de procedência](ASSET_PROVENANCE.md). Não inclua
arquivos privados, material de terceiros sem permissão, binários externos ou
credenciais no fonte ou no pacote de revisão. Novas ilustrações, sprites,
ícones e referências visuais seguem a regra de geração de imagens do contrato
para agentes; capturas da engine servem de evidência, não de substituição da arte.

Leia as [fronteiras e orientações de segurança](SECURITY.md) antes de habilitar
escrita para um agente, abrir um projeto não confiável ou preparar um relato
de segurança.
