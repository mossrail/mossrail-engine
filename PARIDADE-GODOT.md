# Oficina: paridade por capacidade, não por contagem de recursos

A Oficina continua sendo a engine C++ e o ambiente de produção para agentes. Godot 4.x é uma referência e um oráculo de testes, não uma dependência para rodar a Oficina. Referência de escopo: https://docs.godotengine.org/en/stable/about/list_of_features.html.

## Primeira entrega — navegação em grade 2D
- A* determinístico no motor em C++, com CLI JSON e API `pixel::navigation::findPath`.
- Movimento ortogonal ou diagonal sem atravessar quinas. Custos 1000/1414; não oculta bloqueios nem devolve caminho parcial.
- Entrada: linhas de pontos (livres) e cerquilhas (sólidas), coordenadas [x,y] a partir de zero, até 512 por eixo.
- Caminho inclui origem e destino. Sem caminho: `found=false`, `cost=0`, `cells=[]`. Origem igual ao destino livre custa zero e retorna uma célula.
- Teste compara possibilidade de chegar e custo sob as mesmas regras, não o desenho do caminho quando duas rotas empatam. Validação do percurso usa oráculo Dijkstra independente.
- Ainda não há malha de navegação, agentes de evasão, pesos por terreno, recálculo incremental nem integração com a IA de combate do Trinca.

```sh
make -j4
build/engine navigation path fixtures/navigation/clareira-grid.json
make test
# Comparação opcional; requer Godot 4 no PATH (ou GODOT=/caminho/executável).
python3 tests/navigation.py build/engine --godot
```

## Matriz de gates
| Frente | Base conhecida da Oficina | O que precisa rodar e ser comparado |
|---|---|---|
| Cenas / dados | Cenas declarativas, editor e diagnósticos por comando | Hierarquia e instâncias reutilizáveis, edição e recarga, referências e migração de versões; teste ida e volta |
| Física 2D | Colisões AABB/tiles e plataforma | Camadas, áreas, raios, corpos dinâmicos e juntas; teste por contato, túnel e timestep |
| Navegação | Grade 2D com A* | Terrenos, malhas, obstáculos móveis, múltiplos agentes; comparar custo, caminhos válidos e tempo |
| Animação | Quadros, rigs e ferramentas de captura | Timeline do runtime, trilhas de propriedades, mistura/transições e eventos de áudio/contato; teste por frame |
| Render/2.5D | Pixel art e composição de camadas; estágio tridimensional inicial | Materiais, luz, máscaras, shaders, pós-processamento e ordenação; captura nativa pixel a pixel |
| Interface e entrada | Interfaces declarativas e sessões Web específicas | Layout responsivo, foco, gamepad/toque, remapeamento e acessibilidade; uma cena testada em telas reais |
| Áudio | Síntese, trilhas, montagem e zonas | Mixer em tempo real, ônibus, efeitos, espacialização; referências e medição de latência |
| Inspeção e extensão | CLI, validações, replays e relatórios | Inspetor do jogo em execução, perfil por sistema, plugins versionados, recuperação e diagnósticos reproduzíveis |
| Distribuição | Builds nativas e adaptadores Web por projeto | Exportadores e testes do mesmo jogo em Web/desktop/Android; orçamento por dispositivo |
| 3D | Maquetes, projeção e billboards/sessões experimentais | Importação glTF, materiais, câmeras, malhas, rigs, iluminação e dinâmica; comparar cenas reais |
| Multiplayer | Não avaliado para paridade | Replicação, sincronização, reconexão e teste sob latência sem alterar o ranking do Trinca |

Próxima integração sugerida: uma arena jogável da Clareira com o visual intacto, caminhos e obstáculos, física, eventos de animação e teste de toque. Medir correção, tempo de quadro p95, uso de memória e custo de edição pelo agente versus um recorte equivalente no Godot. Não aceitar o vídeo pré-renderizado como prova do runtime.

## Evidência desta entrega

- Godot local 4.7.2: 250/250 casos com mesma alcançabilidade e custo; Dijkstra independente conferiu os caminhos; as repetições da Oficina produziram a mesma saída.
- Suíte completa `make test` passou. Não houve benchmark de velocidade nem teste em celular.

## Segunda entrega — núcleo 2D reutilizável

- **Cenas:** hierarquia e composição de transformações locais 2D. O comando resolve as coordenadas no mundo e valida relações antes de rodar. Não é um editor gráfico nem um sistema de instâncias de recursos.
- **Linha do tempo:** trilhas numéricas, cinco curvas, repetição e marcadores por intervalo. A animação fornece valores; quem consome a API decide onde aplicar esses valores. Ainda não há blend, IK ou editor visual.
- **Colisões:** consultas AABB com camadas, máscaras, exclusões, raio mais próximo e monitoramento de entrada/saída de áreas. Não substitui o solver de movimento existente. Não tem corpos rígidos, juntas nem malhas de navegação.
- **Integração:** `runtime-check` anima o eixo X local de um filho. O pai gira 90°, então a animação se torna deslocamento em Y global, fazendo o personagem de teste atravessar uma área. O relatório confirma posição, contato, entrada, saída e um marcador sem depender de render.
- **Compatibilidade:** a Oficina continua executando independentemente do Godot, que só é necessário para `make test-parity`. O comando compara perfis bem definidos; não demonstra equivalência global nem velocidade.

```sh
make -j4
build/engine scene-graph --help
build/engine timeline --help
build/engine physics-query --help
build/engine runtime-check
make test
make test-parity  # opcional: Godot 4 no PATH ou variável GODOT
```

### Resultado verificado (segunda entrega)
- A suíte de regressão da Oficina passou; a navegação da primeira entrega manteve 250/250 resultados de alcançabilidade e custo.
- O oráculo de física 2D do Godot concordou em 15 consultas AABB que compartilham semântica; convenções de borda e eventos são testadas internamente.
- No teste integrado, 9/9 quadros concordaram com o Godot em posição global e sobreposição AABB. A Oficina também conferiu entrada, saída, marcador e repetição determinística.
- Não se mediu tempo de quadro em partida real ou celular. Nenhuma build do Trinca foi alterada.
