# §76 — Direção criativa verificável

A especificação pinada da Ronda Neon registra público, fantasia, identidade,
pilares e escolhas rejeitadas. Cada pilar aponta a eventos observados
no replay existente, e quatro referências internas têm pin SHA-256.
Exporte a validação JSON com:

```sh
python3 tools/mossrail_studio_vision.py --plan fixtures/studio-grade/vision-ronda-neon.json
```

Use `--structure-only` para inspecionar sem binário, mas o recibo terá
`observed: false` e não substitui um replay. O aceite
`python3 tests/acceptance_studio_vision.py` usa o binário nativo
`build/engine` e também prova detecção de uma mecânica ausente e de um
prazo de sucesso demasiado curto. É uma fatia demonstrativa, não aceite
artístico humano nem auditoria de todas as mecânicas do runtime.
