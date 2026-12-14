# Mixagem espacial offline (§34)

A ferramenta gera WAV PCM16 estéreo a 48 kHz e um relatório local.
Não precisa de placa de som, GUI, middleware ou serviço. Não
substitui automaticamente o mixer C++ do runtime.

```sh
D=$(mktemp -d)
build/engine --project demos/portable/ronda-neon \
  --input demos/portable/ronda-neon/input.json --frames 200 --headless 1 --out "$D/replay"
python3 tools/mossrail_audio_mix.py --score fixtures/audio-mix/score.json \
  --media-root fixtures/workshop --telemetry "$D/replay/telemetry.json" --out "$D/mix"
```

Confira `audio.wav` e `report.json`. A prova usa o WAV técnico
existente e tons procedurais. O primeiro evento de interação no tick
19 entra na amostra 15.200 e o objetivo no 178 entra na 142.400.
Sem coleta observada, esse cue não é criado. A fixture rende
192.000 quadros de áudio estéreo; é uma mistura de teste, não uma
gravação de usuário.

O score v1 contém duração, um listener, obstáculos, fontes, buses e
efeitos mestre. Uma fonte sem posição usa pan 2D; uma posição XYZ
ganha pan no plano horizontal, atenuação e Doppler radial. As caixas
podem obstruir ou ocluir o segmento direto e aplicar baixa passagem.
Não simula HRTF, difração ou o formato acústico de uma sala.

Um WAV local PCM16 mono ou estéreo exige hash. O banco lê por blocos
com cache limitado; só o pan de saída usa estéreo, porque o PCM estéreo
é misturado internamente a mono. Isso é streaming de arquivo local,
não de rede. Loops têm costura curta, e sobreposição de fades permite
entradas e saídas graduais. Use tom procedural ou um PCM autorizado
para voz/efeito. A ferramenta não sintetiza fala.

Os buses oferecem filtros, EQ, delay/echo, chorus, reverb por pentes,
distorção, compressão, ducking e limiter. A compressão lateral usa o
sinal cru do bus de controle antes dos efeitos/ganho do próprio bus.
O limiter mede/limita pico por amostra, não é true peak com lookahead.

O relatório opcional `--animation` vem de `engine animation-2d sample`.
O mixer expõe cues nativos como `animation.ID_DO_CUE`; quando
combinados com telemetria ambos devem usar 60 ticks/s. O teste toca
uma voz sintética local sincronizada a um cue da Harpia. Não distribuímos
a voz de teste. O score usa somente a primeira ocorrência por tipo,
não um sequenciador de música adaptativa em tempo real.

Os picos e contadores não medem qualidade auditiva ou uso de
hardware. O caminho original de síntese e trilhas MML continua
separado, com regressões em `tests/workshop.py`.
