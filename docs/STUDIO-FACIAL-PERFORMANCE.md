# Atuação facial (SG-86)

```sh
J=fixtures/studio-grade/face/courier-lights.json
python tools/mossrail_studio_face.py --job "$J" --zip >/tmp/courier-closeup.zip
python tests/acceptance_studio_face.py
```

A prévia usa Flite local (voz inglesa SLT). Lê a relação real Segment do
mesmo áudio sintetizado, associa fonemas a visemas, mapeia amostras para
quadros e mistura as bordas entre duas articulações. A direção autoral
prescreve contexto emocional, pesos interpolados, marcas dramáticas,
olhar e piscadas combinadas com microgestos assimétricos. Deformações na
boca, pálpebras/olhos e sobrancelhas são aplicadas antes do skinning C++.
A aproximação de olhar move os módulos dos olhos; não é rotação de globo,
e o modelo é maquete técnica, não um personagem final.

A saída preserva WAV PCM e fornece H.264/AAC, com cadência fixa, frames
amostráveis, trilha temporal fonética e métricas de deslocamento. No
fixture, uma fala de 1,395 s com cauda curta rende 38 quadros a 24 FPS.
O maior erro de quantização foi 20,09 ms; as trilhas muxadas terminam
a menos de 1 ms de distância. Isso é sincronização com a síntese
verificada, não alinhamento fonético de uma gravação nem avaliação
humana multilíngue. O FFmpeg e o Flite são locais.
