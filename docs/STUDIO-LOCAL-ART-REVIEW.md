# Revisão e correção localizada

Consulte os limites por disciplina com `python tools/mossrail_studio_local_review.py --criteria`. Use `--job fixtures/studio-grade/local-review/ronda-local-review.json` para o relatório JSON; some `--zip > ronda-review.zip` para obter também antes, depois, zoom lado a lado e overlay. Verificação em uma execução: `python tests/acceptance_studio_local_review.py`.

As imagens são fixadas por SHA-256 e não sofrem reamostragem. A correção copia da proposta somente na interseção da região de interesse e máscara de edição, menos a máscara protegida. O overlay marca correções de magenta e proteções de ciano. O relatório mede cores RGB, silhueta (alfa maior que zero), mudanças de alfa e planos de uma placa de profundidade declarada. Não tenta estimar profundidade de uma imagem RGB. As regras quantitativas são guardas, não um julgamento estético automático. O comentário e perfil da revisão entram no histórico encadeado; para continuar, a próxima imagem inicial deve coincidir com o RGBA final da revisão anterior. Os hashes identificam a sequência, não autenticam a pessoa.

O caso usa a rua original do Ronda Neon, com um defeito magenta injetado propositalmente. A proposta traz mudanças indevidas em uma região protegida e fora da janela, que são descartadas. O RGBA final é byte a byte igual ao asset original. Não altera os arquivos do jogo.
