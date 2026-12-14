"""Read-only specialized world workbench jobs backed by existing CLI tools."""

TOOLS = {
    "terrain": {
        "title": "Terreno: prévia de regiões, níveis de detalhe e cache",
        "argv": ["world-stream", "run", "--plan", "{plan}"],
        "sample": {"plan": "fixtures/open-world/regions.json"},
        "schema": "mossrail.open-world-report/v1",
    },
    "tilemap": {
        "title": "Tilemap: montar blocos, auditar células e testar portais",
        "argv": ["level", "blockout", "--spec", "{spec}"],
        "sample": {"spec": "fixtures/level-blockout/courtyard.json"},
        "schema": "mossrail.level-blockout-report/v1",
    },
    "navigation": {
        "title": "Navegação: verificar rotas por célula e linhas de visão",
        "argv": ["level", "check", "--project", "{project}", "--rules", "{rules}"],
        "sample": {"project": "demos/portable/ronda-neon/project.json",
                   "rules": "fixtures/level-check/ronda-neon.json"},
        "schema": 1,
    },
    "input": {
        "title": "Entrada: simular o curso com comandos e contatos por tick",
        "argv": ["controller", "run", "--course", "{course}"],
        "sample": {"course": "fixtures/controller/side-course.json"},
        "schema": "mossrail.controller-report/v1",
    },
}
