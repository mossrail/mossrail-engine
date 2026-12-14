# Rastreabilidade local de produção

`tools/mossrail_production_trace.py` recebe um workspace e um plano já
validado, via `verify(workspace, plan, require_git=False)`. É uma leitura
local: não executa testes, não interpreta comandos contidos no plano,
não modifica o projeto e não publica nada.

O relatório liga cada tarefa e dependência ao milestone, ao texto e
status dos requisitos localizados em `docs/REQUIREMENTS.json`, a arquivos
da tarefa, a testes/assets/cenas e a regressões. O hash da especificação
oficial precisa corresponder ao fixado no registro de requisitos. Os
arquivos ligados têm SHA-256 e tamanho calculados no workspace;
referências de artefatos devem coincidir com o SHA-256 declarado para
crédito de `pass`. Um hash de arquivo de teste prova sua identidade,
**não sua execução**. Para evidência de execução verificável, referencie
um recibo produzido por uma rotina de aceitação controlada, como as de
[mossrail_acceptance_evidence.md](mossrail_acceptance_evidence.md).

`ok` indica integridade, não que todo o plano foi concluído. Trabalho
aberto com regressão conhecida, artefato em revisão ou evidência
pendente pode ser registrado sem simular sucesso. Uma tarefa `done`
exige requisito e arquivo ligados, teste com hash válido, dependências
concluídas, evidências ligadas em `pass` e nenhuma regressão aberta. Uma
regressão `resolved` exige que seu teste ligado esteja em `pass` e
confira pelo hash. `quality.ready` só é verdadeiro quando existem tarefas,
todas estão concluídas e não há diagnósticos. `affected_tasks` indica
quais tarefas receberam diagnósticos diretamente e quais dependem delas
transitivamente. O plano pode ser válido para um recorte de um requisito
sem declarar o requisito integralmente concluído.

## Verificação opcional de Git

Com commits no plano e um diretório Git ordinário na raiz, cada SHA-1
completo é conferido como objeto `commit` disponível localmente. Pelo
menos um caminho alterado no commit precisa constar nos arquivos ou
evidências da tarefa. O relatório não prova conteúdo do commit
equivalente ao da árvore de trabalho, nem verifica assinatura, revisão
remota ou estado de publicação. Caminhos de commits de merge são a
união das alterações em relação aos pais disponíveis, sem seguir
submódulos. O verificador não consulta rede e não resolve worktrees ou
bancos Git alternativos. Arquivos de fonte exportados sem Git não
precisam inventar commits. Em modo estrito, falta de Git ou de commit
em tarefa concluída reprova a verificação.

```sh
python3 tests/test_mossrail_production_trace.py
```

O teste usa o registro real de requisitos, arquivos isolados e um Git
temporário para conferir SHA-256, regressões, impacto em dependências,
evidência adulterada, referências indevidas e três casos de commit:
vinculado, não relacionado e inexistente/objeto de tipo errado.
