# Fundação AI-native e propriedade do projeto

A Mossrail permite a agentes externos operar um projeto sem incorporar um
modelo, serviço de IA, conta ou rede ao núcleo. O fluxo de fundação abaixo
mede estados reais da engine e separa fontes de projeto e fontes do motor.

```sh
./mossrail foundation verify --plan fixtures/foundation/principles.json
./mossrail foundation verify --plan fixtures/foundation/principles.json --part compat
```

- **Interfaces:** CLI, RPC, SDK e MCP usam o mesmo contrato e retornam a
  mesma consulta e a mesma revisão candidata, sem gravação.
- **Retrocompatibilidade:** JSON v1, TOML v1 e manifesto Mossrail v1
  reproduzem o mesmo replay nativo, estado final e objetivo.
- **Custódia:** a alteração num diálogo ocorre em cópia. Um novo arquivo
  editável contém o projeto e seus assets, sem runtime ou segredo, e pode
  ser reaberto e reproduzido num ambiente separado. O motor não é alterado.
- **Paralelismo modular:** jobs de dados de componentes, assets e NPCs
  produzem o mesmo resultado em série e em paralelo, com áreas privadas.
- **Custo:** o agente pode selecionar campos e obter uma saída menor sem
  mudar a projeção, com custo do processo medido (não tokens estimados).
- **Build:** três compilações com fonte/toolchain pinados verificam
  reprodução e cache incremental real. Não promete determinado tempo.
- **Proteção e documentação:** verificação nativa pinada em sandbox Linux,
  ambiente sem credenciais herdadas e socket bloqueado. Índice de docs e
  fontes do núcleo sincronizados; seu conteúdo permanece intacto.

Os testes usam projetos existentes e programas fixos. A paridade é das
operações exercitadas, não uma certificação global de todas as plataformas.
A integração de geradores ou editores opcionais não passa a ser dependência
obrigatória. Não há publicação, serviço remoto ou envio dos seus projetos.
