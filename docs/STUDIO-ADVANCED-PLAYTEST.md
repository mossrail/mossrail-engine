# Playtest avançado local

Rode `python tests/acceptance_studio_playtest.py`. Para coletar relatórios, inputs, telemetria nativa e mapa de ocupação dos quatro perfis, use `python tools/mossrail_studio_playtest.py --job fixtures/studio-grade/playtest/ronda-profiles.json --zip > playtest.zip`. Sem `--zip`, a CLI devolve o relatório estruturado.

Os perfis incluem rota guiada por regras, exploração randômica, perturbações adversariais de controle e busca limitada de estados terminais observados. A busca altera dois pontos de timing, deduplica estados observados por posição, saída e interação, e não demonstra cobertura exaustiva. Seeds do explorador são registradas separadamente da seed nativa do projeto. Cada corrida conta visitas em células de 16 px e pode ser reexecutada com o input gravado. O teste reproduz o caso sem chegada da seed 7 com input e telemetria byte-idênticos.

Fricção e conclusão são métricas comportamentais do bot no horizonte fixo; não equivalem a dificuldade humana, diversão ou intenção de abandono. Uma coorte humana opcional deve usar apenas sessões fornecidas explicitamente com consentimento, no formato do agregador local, com suporte mínimo por grupo. Nenhuma avaliação humana foi simulada nem incluída no fixture.
