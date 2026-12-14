# Cinematografia da Ronda Neon (SG-101)

```sh
python tools/mossrail_studio_cinema.py --job fixtures/studio-grade/cinema/ronda-cutscene.json --zip >/tmp/ronda-cutscene.zip
python tests/acceptance_studio_cinema.py
```

O storyboard de três quadros veio do ImageGen; o animatic usa os quadros
no mesmo tempo da versão final. A cena final usa sprites pinados da
Ronda Neon, bloqueio e movimento em track nativo, câmera com raízes
contínuas, recorte virtual de aproximação, exposições diferentes, fades,
fala, música e SRT. O recorte é uma equivalência de enquadramento,
não simulação de lente física. Os dois MP4s têm 30 quadros em 3,75 s
com vídeo H.264 e áudio AAC.

Os eventos são marcadores inertes até a fronteira de commit validada.
A rota exibida e a rota pulada produzem o mesmo estado da cena:
briefing entregue e portão liberado. Pular não desenha frames da cena.
O estado é um recibo explícito de integração; a demonstração não modifica
um save real da Ronda Neon.
