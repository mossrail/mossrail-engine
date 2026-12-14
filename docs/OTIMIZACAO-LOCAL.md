# Otimização local com comparação antes/depois

```sh
MESA_SHADER_CACHE_DISABLE=true ./mossrail optimize compare --plan fixtures/optimization/lab.json
./mossrail optimize compare --plan fixtures/optimization/lab.json --part stream
```

O plano `mossrail.optimization-plan/v1` reúne casos declarativos limitados,
sem editar a origem, fazer conexões ou publicar. A saída diz o que foi
executado, mostra antes/depois e recomenda mudanças quando a métrica
observada realmente diminuiu. Tempos em nanossegundos são observações
do processo local e não predição de FPS.

| Caso | O que executa | Prova do exemplo |
| --- | --- | --- |
| `render` | Culling hierárquico antes de submeter, pool de comandos, instancing GLES de sprites existentes. | Cinco vistas iguais byte a byte; 4.320 registros criados no baseline, 40 vagas reutilizadas no pool, 138 comandos visíveis e 4 chamadas instanciadas via Mesa. A API de raster CPU não é a de GPU; compare trabalho e pixels, não os contadores como se fossem a mesma chamada. |
| `stream` | Cache LRU por bytes e prefetch em threads, com validação SHA-256. | A mesma sequência da Ronda Neon: 9 → 4 leituras, 4.452 → 1.800 bytes, 3 prefetches usados e pico de cache de 1.090 bytes. Prefetch tem limite separado do cache residente. Não é prova de economia de I/O físico, pois o SO também pode cachear. |
| `media` | Codecs sem perdas para pixels RGBA e PCM, com decodificação e verificação de conteúdo. | 263 → 217 bytes para textura e 96.044 → 61.836 bytes para o trecho WAV. A igualdade é dos pixels/amostras, não dos contêineres PNG/WAV. |
| `geometry` | Deltas de malha e animação, quantização só se reversível e fallback IEEE exato. | Malha 247 → 127 e animação 498 → 223 bytes em binário. Os envelopes JSON cresceram nesses exemplos pequenos; o relatório separa os dois tamanhos. |
| `schedule` | Sleep com wake imediato de colisores em repouso, atualização distante mais espaçada, cache de vizinhança e agrupamento de entregas virtuais. | Trajetória física, proximidade crítica e ordem virtual iguais; 29 integrações, 20 consultas, 60 verificações, 12 lotes virtuais e 8 atualizações de fundo evitadas. Escopo laboratorial inteiro em piso plano, não todos os solvers, navmeshes ou sockets. |
| `quality` | Histerese e piso de qualidade; raster direto reduzido para cena simples e resample posterior para grafo geral. | Num quadro do exemplo, 29.968 → 16.857 pixels processados no passe simples; retorna à resolução original. Timings de entrada simulam condições, não FPS observado. |
| `effects` | Executa VFX com orçamento menor e reutiliza saída validada do compilador de HUD em estados repetidos. | 141 → 94 passos com partículas vivas, contato prioritário intacto; oito estados exigiram só três compilações únicas de HUD, HTML final igual por quadro. |
| `hlod` | Substitui grupos estáticos cutout distantes por textura proxy hierárquica, com composição exata. | 90 → 37 comandos incluindo gerar a textura; 203.616 → 179.616 pixels de trabalho; saída RGBA idêntica. Não é simplificação HLOD de malha 3D. |
| `precompile` | Compila o probe C++ real em diretório temporário, valida artefato e repete com cache. | O probe ELF se manteve idêntico, sem nenhum artefato recompilado na segunda execução. Não modifica o cache do projeto. |
| `prune` | Desenha a clausura declarada, complementada por includes locais e dependências de cena auditadas. Empacota e mede a versão original e a candidata. | 8 → 6 arquivos, 5.125 → 3.375 bytes gzip, nenhum arquivo apagado. Não remove símbolos de binários nem presume que importação dinâmica não declarada seja descartável. |

Use `fixtures/optimization/lab.json` como exemplo dos contratos de campo.
Entradas referenciadas permanecem no workspace; o relatório não apaga o
original. O modo comparativo não grava pacote candidato. Para medir
profundamente seu projeto, use uma carga real e escolha separadamente a
métrica relevante (bytes, memória, comandos, integração ou wall time).
Não houve GPU física, teste em Android ou benchmark de FPS nesta prova.
