# Benchmark e distribuição da Oficina

Esta revisão mede uma tarefa real e comparável: obter caminhos 2D em grade na biblioteca C++ da Oficina e em `AStarGrid2D` do Godot. Não mede FPS, renderização, o Trinca inteiro nem desempenho em celular.

## Reproduzir

Com Python 3.9+, g++ com C++20 e Godot 4 no PATH:

```bash
python3 tools/benchmark_nav.py --godot godot --launches 3 --out /tmp/nav.json
```

- Um único fixture versionado pelo SHA-256: três grades de 96 × 96, cada uma com 120 pares fixos (aberta, com obstáculos, com partição).
- Ambos devolvem o caminho inteiro; o runner exige que os dois concordem com a busca em largura independente sobre a existência e o custo. São quatro direções, sem diagonais e custo uniforme. Empates podem produzir rotas igualmente ótimas diferentes.
- Por motor, cada inicialização executa dois lotes descartados como aquecimento e cinco lotes cronometrados. A ordem dos dois motores alterna entre inicializações. O relatório preserva versões, flags, hashes, amostras brutas e mediana/mínimo/máximo de cada lote de 120 consultas.
- Não entram no relógio inicialização do processo, preparação da grade, configuração de obstáculos, leitura de JSON nem o oráculo. Entra o custo de chamadas nativas ou por GDScript e o tratamento mínimo do resultado. O Godot reaproveita a grade pré-configurada; a função C++ recebe a mesma grade, mas aloca os vetores de busca em cada chamada. Comparação de APIs como disponibilizadas, não microbenchmark das mesmas instruções.
- A medição sofre influência de hardware, escalonamento e versões. Para decisão de regressão, faça antes/depois na mesma máquina, com carga semelhante e compare a variação. A CI não reprova por comparação de velocidade com outro produto.

### Resultado registrado

Veja [os dados brutos](docs/evidence/navigation-benchmark-06.json) para ambiente e identidade do código. Medianas em milissegundos por 120 consultas:

| Grade | Oficina original | Oficina `prefer_goal` | Godot | Resultados conferidos por estratégia |
| --- | ---: | ---: | ---: | ---: |
| Aberta | 13,23 | 1,04 | 0,96 | 120 |
| Obstáculos | 11,30 | 6,36 | 6,93 | 120 |
| Partição | 33,79 | 37,11 | 38,68 | 120 |

`prefer_goal` prioriza o nó mais avançado dentro de uma fronteira com mesmo custo estimado. A grade aberta ficou cerca de 12,8 vezes mais rápida que o modo original na mesma sessão; na partição, ficou mais lenta que o original. As pequenas diferenças com o Godot não são vantagem geral. A opção é explícita para não alterar as rotas de replays existentes: use `"tie_break": "prefer_goal"` no JSON de `engine navigation path` ou `TieBreak::preferGoal` em C++. Os dois modos preservam custo ótimo; podem escolher caminhos diferentes entre empates. O teste Dijkstra cobre também diagonais, separadamente do benchmark cardinal.

## Fonte verificável

Execute no diretório raiz do projeto:

```bash
python3 tests/source_release.py
python3 tools/source_release.py ../Oficina_Fonte.tar.gz
mkdir -p /tmp/oficina-limpa
tar -xzf ../Oficina_Fonte.tar.gz -C /tmp/oficina-limpa
cd /tmp/oficina-limpa/pixel-engine-oficina
sha256sum -c OFICINA-MANIFEST.sha256
make -j2 && make test && make test-tools
```

A distribuição normaliza ordem, data, metadados tar e gzip. O teste cria dois arquivos em caminhos diferentes, exige igualdade byte a byte e verifica cada arquivo com seu SHA-256. A garantia é para os mesmos bytes, modos executáveis e versão do compressor, não para executáveis compilados em plataformas diferentes. O pacote não inclui a saída de build, caches conhecidos, APK nem extensões comuns de credenciais. Revise os conteúdos dos diretórios de projeto antes de distribuir: o empacotador não é scanner de segredos.

A receita `.github/workflows/oficina-quality.yml` roda compilação, regressões nativas, ferramentas e teste da distribuição no Linux. A execução local não comprova que um job hospedado já rodou: a receita não foi publicada em nenhum repositório. O teste do Godot acima é separado, precisa de um binário 4.x instalado. Testes em Android real, comparativo ponta a ponta da arena, desempenho entre plataformas e compatibilidade pública de API continuam pendentes.
