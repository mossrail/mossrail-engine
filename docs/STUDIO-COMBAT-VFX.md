# Efeitos visuais de combate (SG-89)

```sh
python tools/mossrail_studio_vfx_combat.py --job fixtures/studio-grade/vfx/orchard-vfx.json --zip >/tmp/orchard-vfx.zip
python tests/acceptance_studio_vfx_combat.py
```

A arena ficcional emite eventos de luta reais; o adaptador usa seu relógio
de apresentação (inclui hitstop) para disparar os emissores da engine e
o aviso de ataque entre o início e a liberação. A folha ImageGen pinada
fornece impacto, magia, fumaça, fogo, água e o aviso. As capturas mesclam
rastro, decalque e refração radial sobre uma arena estacionária de prova.

O modo de brilho reduzido desativa refração/rastro e sobe menos o brilho
dos sprites, sem reduzir o aviso. O teste mede luma, área positiva e
contraste do aviso; não certifica fotossensibilidade. O LOD limita estados
ativos e o compute Mesa/EGL compara integração numérica com CPU;
não mede tempo em GPU física. O fixture simulou combate real da arena
local, não integra automaticamente esta direção de VFX ao runtime final.
