# Ronda Neon: trailer de demonstração local

`python tests/acceptance_studio_store_trailer.py` captura e verifica os vídeos reais da engine. Para um pacote privado, execute `python tools/mossrail_studio_store_trailer.py --job fixtures/studio-grade/trailer/ronda-trailer.json --zip > ronda-trailer.zip`. Requer build nativo, FFmpeg e Pillow.

As duas cartelas de 0,5 s são a arte do gerador de imagens, não gameplay. Os quatro trechos de 1 s são quadros reais do replay; cada quadro é rastreável ao tick nativo por SHA-256. A lista de planos é declarativa; os cortes caem sobre a grade do instrumental de 120 BPM. O banner usa a cartela de título. O teste confere duas saídas H.264/AAC em 16:9, título legível e metadados PT-BR/EN. O pacote usa perfis locais 1080p e 720p; não foi entregue a nenhuma loja nem auditado contra políticas externas.
