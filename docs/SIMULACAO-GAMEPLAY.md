# Simulação headless de gameplay (§11)

O runner executa projeto nativo selado em faixas independentes, uma instância
por jogador/aparelho lógico. Não injeta eventos no sistema operacional e não
conecta a rede. Não é multiplayer com estado, física ou placar compartilhado.

```sh
D=$(mktemp -d)
cp -a demos/portable/ronda-neon "$D/ronda"
cp fixtures/sim-gameplay/ronda.json "$D/plano.json"
./mossrail --workspace "$D/ronda" project migrate --id ronda-sim --entry project.json
./mossrail --workspace "$D" --engine "$PWD/build/engine" simulate gameplay --plan plano.json --project ronda
```

O plano `mossrail.gameplay-sim/v1` declara `ticks` (2–600), `checkpoint`
interior, `seed`, `network`, `players` (1–8) e `playback`. Cada dispositivo
envia o snapshot completo de comandos mantidos no frame como
`{frame,device,state}`. Teclado, toque e virtual usam zonas/teclas nativas.
Gamepad usa `x,y` em −1000..1000, limiar 500, `a` pulo, `b` interação.
Mouse virtual usa `dx,dy` em −4096..4096, `primary` interação,
`secondary` pulo. Esses valores persistem até o próximo snapshot do
dispositivo. A união cancela direções opostas antes de emitir cada pacote.

A rede `{latency,jitter,loss_ppm}` perturba snapshots em ticks, sem
tráfego externo. A seed do plano governa a entrega, atraso e perda;
a seed nativa vem do projeto selado e não é reescrita. O recibo distingue
entregue, perdido, fora do horizonte e obsoleto. Uma entrega atrasada de
sequência antiga não revoga estado mais novo. O relatório tem inputs
originais normalizados, entregas, estados, entidades, eventos e meta
extraídos do runtime.

Cada faixa é executada sem renderização três vezes: trecho contínuo,
primeiro trecho com save e segundo trecho restaurado desse save. Todos
os frames concatenados devem corresponder à execução contínua e os bytes
do ECS final precisam coincidir. O checkpoint registra o tick seguinte e a
máscara de teclas mantidas. O executável e os arquivos do projeto são
copiados e conferidos; não são inspecionadas credenciais nem arquivos
fora da cópia selada. O hash representa consistência local, não assinatura.

`playback` visita frames já simulados: seek, pause, avanço/retrocesso por
um tick e seleção slow/normal/fast mudam a cadência de observação, não o
timestep nativo. Slow repete um quadro a cada dois pulsos; fast avança o
dobro do stride. Cada visita referencia o frame e seus eventos. Pivôs
coincidentes podem ser usados como comparação de fantasmas, mas não
são colisões reais. O relatório não substitui um teste físico nem
prova de rede/multiplayer. Rode `make test-gameplay-simulation` para
reproduzir as provas locais.
