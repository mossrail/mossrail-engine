# Procedência dos materiais

| Conteúdo | Origem nesta entrega |
| --- | --- |
| `fixtures/workshop` | Olaria, moinho, personagens, fontes de áudio e interfaces originais da prova 1.0.3, gerados pela fonte editável `tools/workshop_fixture.py` em MIT. O atlas de letras deriva do pacote original de Lume. |
| `fixtures/art-studio/{river,orchard}.original.png` | Fontes originais criadas por ImageGen nesta sessão. Sem sprites, logotipos ou capturas reaproveitadas de jogos de terceiros. Use o SHA-256 para confirmar a fonte. |
| Máscaras, luzes, crops, layout e relatórios do ateliê | Autoria declarativa neste projeto. Os PNGs compostos são derivados das fontes, com os efeitos e graus de movimento registrados pelos passes. |
| `demos/studio` | Arte original da entrega anterior e nova variante de malha da ave. A geometria de teste e a apresentação permanecem distinguíveis da placa artística. |
| `games/lume` | Pixel art e UI próprias em scripts de autoria, sons sintetizados, partituras MML, regras e história de fixture. As imagens de estudo acima carregam o nome de ambientação por continuidade conceitual. Não são frames do gameplay jogável. |
| Quatro imagens do usuário, material oficial de jogos e artigos | Referência para análise visual e princípios. As imagens do usuário e screenshots de terceiros ficam fora do pacote. As fontes estão em `DIRECAO_DE_ARTE.md`. |

A licença do código é MIT. Avisos e textos das bibliotecas estão sob `third_party/`. A geração de fontes é uma etapa de produção externa ao runtime instalado. O binário estático não contém backend de geração, rede de modelo ou chave de API.
