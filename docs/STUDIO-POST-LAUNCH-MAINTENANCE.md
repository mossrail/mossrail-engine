# Manutenção local de releases

Rode `python tests/acceptance_studio_maintenance.py` para reproduzir atualização com save legado, mod declarativo, DLC de texto, interrupção e rollback. A engine abre os dois releases do projeto; o cenário de prova não instala um binário histórico nem publica conteúdo.

Use `tools/mossrail_studio_maintenance.py --capabilities` para o contrato de versões e depreciações. A CLI recebe uma requisição JSON por stdin e um `--state-dir` privado existente. O diretório guarda um release ativo e o anterior:

- `init`: recebe um snapshot v1 local com projeto pinado, configurações, mods e save. `inspect` mostra o ativo e diagnóstico de recuperação.
- `project`: recebe o JSON original cuja representação canônica corresponde ao SHA do projeto e devolve o projeto com configurações aprovadas; o caller decide onde materializar. A query `content` expõe DLC instalada por ID e idioma.
- `patch`: compara versão e hash do release de partida, valida e fixa conteúdo por SHA, migra save v1 → v2 e aplica o release completo atomicamente. O DLC deste contrato é texto localizado autenticado por hash de integridade do payload, sem código.
- `recover`: remove o marcador pendente somente quando corresponde à versão íntegra conhecida, antes ou depois do commit. `rollback`: exige o hash atual e restaura o snapshot anterior inteiro.

Mods são dados locais, com somente três parâmetros de apresentação permitidos. Não rodam scripts, não abrem paths e não redefinem controles, save ou binário. O rollback é de uma geração; preserve outros checkpoints se precisar de um histórico maior. Não usa store, assinatura ou serviço externo, e não migra checkpoints binários arbitrários.
