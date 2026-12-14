# QA multidisciplinar local

`python tools/mossrail_studio_qa.py` executa a matriz e retorna 3 se o gate negar aprovação. `--report-only` devolve o mesmo diagnóstico sem usar o resultado como exit code. `--case` roda uma sonda individual, nunca aprova a matriz. `python tests/acceptance_studio_qa.py` confere execução real, injeção de um caso crítico sem saída e validade das exceções.

A matriz fixa cobre comparação de render, mix de áudio, narrativa, física, entrada com latência simulada, saves nativos, preferências de acessibilidade, localização e uma sessão headless de 2.400 ticks. A sessão longa verifica ticks consecutivos, evento único de saída, estado final estável e alertas do runtime. A validação de rede é local e não equivale a multiplayer real; a de acessibilidade cobre preferências de software, não tecnologias assistivas físicas. O hash identifica o binário de QA; a aprovação é deste conjunto de verificações, não uma certificação geral nem publicação.

Exceções são dados explícitos em um JSON com lista de objetos contendo `case`, `reviewer`, `reason` e `expires` (ISO YYYY-MM-DD). A matriz conserva e lista as exceções aplicadas; expiradas, críticas e verificações que nem executaram continuam bloqueando. O rótulo de revisor é local, não uma assinatura. Nenhuma aprovação depende de exceções no caso de referência.
