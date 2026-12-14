# Governança de produção Studio

`python tools/mossrail_studio_governance.py --plan fixtures/studio-grade/governance/workflow.json` produz o relatório estruturado. `python tests/acceptance_studio_governance.py` verifica escopo, critérios, vínculos, backlog, decisões, riscos e rejeição de um stub que tentou usar uma prova de outra implementação.

O plano fixa a especificação e o escopo de cláusulas. Cada alteração de escopo precisa apontar para uma decisão; cada cláusula precisa de tarefa. A tarefa tem dependências, disciplina, critério e custo em créditos de planejamento. Para contar, a tarefa precisa de três arquivos pinados (código, teste e artefato), entrada de código que não seja stub aparente, asserções no teste e evidência JSON que satisfaça o critério, além de revisão da disciplina para a revisão daquele teste. O relatório separa aceitas, pendentes e bloqueadas. Credenciais de revisão são rótulos locais, não assinaturas; a checagem de AST é filtro de stubs evidentes, não prova geral de correção. O teste específico permanece a fonte de verificação reproduzível.

O exemplo audita só nove cláusulas de trabalho: oito têm provas verificadas; o benchmark segue no backlog, sem crédito de entrega. Não mede o projeto inteiro nem certifica paridade.
