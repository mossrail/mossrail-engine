# Seis projetos de referência
`python tools/studio_production_gate.py --manifest docs/evidence/studio-152-projects/manifest.json --evidence resultado.json --replay` depois de `make -j4`. Rodadas independentes usaram workspaces descartáveis e o build restaurado das três camadas. As receitas foram reexecutadas pelo gate. O manifesto fixa fontes, receitas, recibos e arquivos por SHA-256; há notas de intervenção, latência/tempo, falhas e fronteiras por projeto. O teste de restauração isolado também confirmou os checkpoints nativos e a troca visual do sprite preservando o save.

| Projeto | Resultado no runtime nativo |
| --- | --- |
| Personagem pixel art animado | 8 exposições em 44 ticks; 200 capturas diferentes do controle, ECS e objetivo no tick 178 preservados |
| Tileset RPG | Entrada idêntica: saída no tick 75, depois rota bloqueada na célula editada e reaberta após restauração; 1.024 pares de emenda coincidem por fase |
| Ilustração multicamadas | Três camadas RGBA reabertas em ORA/MossCanvas, 5.588 pixels diferentes no jogo; 200 ticks com a mesma telemetria |
| Rig 3D texturizado | GLB rig/textura no Blender, bake em cinco poses 40×40, depois playback de sprites dentro do replay nativo; não é skin de GLB rodando ao vivo |
| Cenário procedural | Seed 109 reproduz mapa, telemetria e captura; seed 110 acrescenta 14 tiles e bloqueia a rota em x=172 |
| Sequência híbrida 2.5D | 12 quadros recompostos, rastro de oclusão sob cobertura e 139 pixels diferentes do controle congelado; telemetria igual |

Arte inicial é ImageGen já preservada, sem criar material novo à mão; houve adaptação de paleta/alpha e composição para a engine. Estes resultados validam os fluxos técnicos e **não** constituem avaliação artística humana, jogos novos terminados com qualidade comercial ou testes em hardware físico. Nenhum envio público.
