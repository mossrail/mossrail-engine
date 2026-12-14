# Ciclo reproduzível de produção (§72)

Esta receita acompanha um jogo concreto: uma cópia temporária de
Ronda Neon. Ela registra o briefing e a arquitetura, prepara e corrige
uma versão jogável, valida o efeito da alteração e permite exportar um
pacote local revisado. Não gera jogos arbitrários, arte nova ou código
por interpretação do texto do briefing. Também não publica na Web ou
em loja.

## Plano e revisão

O JSON estrito usa `schema: "mossrail.production-cycle/v1"` e contém
estes campos:

- `title`, `brief`, `architecture` e `design`: documentação
  declarada do jogo e da intervenção. Não são comandos.
- `source`: projeto Ronda Neon existente e confiável, relativo ao
  workspace, com os sprites, áudio e entradas já disponíveis.
- `before_goal`, `after_goal`: posições de objetivo para as versões
  anterior e corrigida; `expected_before_goal: false` e
  `expected_after_goal: true` fixam o resultado esperado para
  o roteiro repetido. A primeira falha é deliberada.
- `dialogue: {actor,text}`: alteração declarativa na fala do ator
  existente. `frames` limita o replay; `visual_frame` escolhe
  o quadro da revisão visual.

Use o mesmo executável nativo confiável nas duas etapas. A revisão
reúne as provas da autoria em cópia, reutilização de assets, alteração
real do projeto, execução nativa, detecção de falha, correção,
validação, captura, inspeção do runtime e verificação da preparação
do pacote. Separe o que foi declarado (briefing e decisões de design)
do que realmente foi executado (replays, quadros e artefatos).
A versão anterior e a corrigida usam o mesmo roteiro; o resultado não
prova ausência de bugs em outras trajetórias, nem que toda a arte ou
o conteúdo de um jogo completo tenham sido criados por esta receita.

~~~sh
./mossrail --workspace ROOT --engine ABS cycle review --recipe FILE
~~~

O comando trabalha em dados temporários. Confira a falha deliberada,
a vitória corrigida, a captura e os hashes no resultado antes de usar
o hash de revisão. O workspace e os arquivos originais não devem ser
substituídos pelo estágio temporário.

## Exportação local com aprovação explícita

~~~sh
./mossrail --workspace ROOT --engine ABS cycle export \
  --recipe FILE --approve-sha HASH_DO_PACOTE_REVISADO --out /destino/pacote-novo.tar
~~~

Ao exportar, a CLI recompõe a revisão local e recusa um digest
diferente. Se houver mudança de receita, entrada, projeto ou build,
refaça a revisão e tome uma nova decisão; não atualize o hash
automaticamente para contornar a recusa. Escolha um nome de arquivo
novo: a exportação não sobrescreve outro pacote. O tar contém o
executável, uma cópia curada do projeto, um `play.sh` fixo e um
manifesto. A preparação do arquivo não envia dados pela rede, não
instala o jogo e não constitui publicação. A prova é do pacote
local testado, não de builds para todas as plataformas.

## Conferência das doze etapas

| Etapa da especificação | Evidência e limite nesta receita |
|---|---|
| 1. Usuário define | Briefing explícito da fixture, não interpretação livre de um pedido. |
| 2. Agente instala e compreende | O operador compila e seleciona a engine conhecida; o fluxo usa e valida esse binário. Não é instalador de dependências. |
| 3. Planeja e documenta | Plano local versionável, reproduzido no relatório. |
| 4. Cria a arquitetura | Decisão arquitetural explícita de preservar a base 2D e limitar o patch; não inventa arquitetura nova. |
| 5. Implementa mecânicas | Alterações declarativas reais no destino e na fala; movimento e interação são do motor existente. |
| 6. Produz ou importa assets | Reutiliza/importa o subconjunto de sprites, música e efeitos locais que o projeto exige. |
| 7. Constrói níveis e interfaces | Ajusta o destino da fase e o conteúdo observado pela interface de diálogo já existente. |
| 8. Executa e simula | Replays nativos das duas versões com a mesma entrada gravada. |
| 9. Inspeciona visual e técnico | Captura e evidências do runtime dentro da revisão, sem julgamento artístico automático. |
| 10. Corrige, balanceia e pole | Corrige o caso de objetivo que não fecha no roteiro e ajusta a fala; não faz balanceamento universal. |
| 11. Valida e otimiza | Verifica resultado nativo e integridade do pacote, preservando o escopo; não prova ganho de desempenho. |
| 12. Gera builds e distribui | Pacote local verificado e com promoção explícita pelo hash; sem publicação externa. |

## Exemplo de revisão local

Após `make -j2`, na raiz do pacote:

~~~sh
set -eu
lab=$(mktemp -d)
recipe=fixtures/production-cycle/ronda-neon.json
engine="$PWD/build/engine"
./mossrail --workspace . --engine "$engine" cycle review --recipe "$recipe" > "$lab/revisao.json"
python3 -m json.tool "$lab/revisao.json"
~~~

Só após conferir o relatório, no mesmo shell, use o **SHA-256 do pacote
revisado** (`package.sha256`), não `recipe_sha256`:

~~~sh
approved=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["package"]["sha256"])' "$lab/revisao.json")
./mossrail --workspace . --engine "$engine" cycle export --recipe "$recipe" \
  --approve-sha "$approved" --out "$lab/Ronda-Neon-linux.tar.gz" > "$lab/exportacao.json"
python3 -m json.tool "$lab/exportacao.json"
~~~

Para executar o pacote resultante em Linux, extraia **o tar que você
acabou de revisar** em uma pasta descartável nova e invoque o
`play.sh` com um diretório de saída novo. Ele executa o replay
headless e produz evidência de telemetria/ECS, não uma janela jogável.
Não execute binários de arquivos de origem desconhecida.
