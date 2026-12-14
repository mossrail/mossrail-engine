# Decisão da CPU na Clareira Web
600 decisões na mesma arena entregue (SHA-256 f3a794554361945c27f7ecbd86a5d828a7df60d793040519d13bd375729c0827), oito posições de tabuleiro,
dificuldade Impossível apenas no microbenchmark. 100 decisões de aquecimento
descartadas. Chromium 131 headless, emulação 390×844; relógio limitado a 0,1 ms.
O teste chama somente o cálculo síncrono da próxima casa, sem render,
animações, espera da CPU nem toque. Zero no traço significa abaixo da resolução,
não custo zero. Não é FPS nem comparação com o Godot.

```sh
node tools/profile_arena_web.cjs Trinca_de_Barro_Arena_Oficina_Web.html /tmp/trace.jsonl
python3 tools/perf_budget.py /tmp/trace.jsonl --warmup 100 --min-samples 500 --max-p95-ms 1
```
