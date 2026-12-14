"""Read-only specialized design workflows backed by the local Mossrail CLI."""
TOOLS = {
    "ui": {
        "title": "Interface de jogo: compilar HUD interativo offline",
        "argv": ["game-ui", "render", "--scene", "{scene}"],
        "sample": {"scene": "fixtures/game-ui/hud.json"},
        "format": "html",
    },
    "dialogue": {
        "title": "Diálogo: executar e inspecionar uma escolha declarada",
        "argv": ["components", "run", "--plan", "{plan}"],
        "sample": {"plan": "fixtures/reusable-components/beacon.json"},
    },
    "quest": {
        "title": "Missão: verificar objetivos e recompensa dependente",
        "argv": ["components", "run", "--plan", "{plan}"],
        "sample": {"plan": "fixtures/reusable-components/courier.json"},
    },
    "behavior-tree": {
        "title": "Árvore de comportamento: simular e inspecionar decisões",
        "argv": ["npc", "simulate", "--scenario", "{scenario}", "--require-goal"],
        "sample": {"scenario": "fixtures/npc-simulation/watchpost.json"},
    },
}
