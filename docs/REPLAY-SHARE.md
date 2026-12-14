# Reprodução mínima de replay para compartilhar

A cápsula de replay local contém telemetria e pode expor dados internos.
Use este fluxo para exportar **outro** JSON com o mínimo necessário:
contagem de quadros, controles permitidos nos ticks e, quando derivado de
uma cápsula, hashes da engine, do lock do projeto, da telemetria e do
ECS final. Não inclui título, ID/entrada do projeto, caminhos, eventos de
telemetria, assets, código, pilhas de crash, binário ou baseline bruto.
Nada é enviado pela ferramenta.

```sh
# Remetente: fornece explicitamente a cápsula local a converter
python3 tools/mossrail_replay_share.py --root . export \
  --capsule replay-privado.json --out reproducao.json

# Destinatário: verifica e desempacota sem cápsula, projeto ou engine
python3 tools/mossrail_replay_share.py --root . verify --share reproducao.json
python3 tools/mossrail_replay_share.py --root . unpack \
  --share reproducao.json --out controles.json

# Teste opcional: projeto selado e engine locais, já confiáveis
python3 tools/mossrail_replay_share.py --root . reproduce --share reproducao.json \
  --project /copia/selada --engine build/engine
```

Para exportar somente controles, use `export --input input.json --frames
200 --out reproducao.json` no mesmo CLI. A entrada só aceita os eventos
padronizados do replay (frame único ordenado e teclas conhecidas), sem
comentários/labels ou propriedades arbitrárias. Essa variante não afirma
um baseline, e não é aceita no subcomando `reproduce`; descompacte a
entrada e rode o seu próprio replay confiável.

O formato é `mossrail.replay-share/v1`. A verificação tolera apenas campos
previstos e exige JSON canônico, hash dos controles e hash do payload.
O CLI também informa o hash dos bytes do arquivo; `verify`, `unpack`
e `reproduce` aceitam `--expect-sha256` para verificar um hash adquirido
por outro canal confiável. Hashes internos não são assinatura de autoria:
quem troca o conteúdo pode recalculá-los. Mesmo no formato mínimo,
a sequência de controles ainda revela como alguém jogou, e hashes
podem ligar a reprodução a versões conhecidas. Revise antes de enviar.

Caminhos relativos não seguem links nem atravessam a raiz do projeto
de arquivos do share. O unpack só cria um JSON novo de entrada no caminho
explicitamente escolhido; nunca sobrescreve. Nenhum caminho/comando de
execução vem do share. A execução opcional usa a engine Linux explicitamente
escolhida ou seu build local padrão, e a cópia verificada do Kit selado
fornecido; confere os pins exatos e compara hashes de telemetria e ECS,
sem expor estados. A localização do Kit pode mudar. A divergência devolve
qual dos hashes mudou, mas não qual tick: o baseline detalhado fica na
cápsula privada.

Limites: 1–3.600 ticks, até 4.096 eventos (também limitados ao número de
ticks distintos), controles de até 512 KiB e share de até 516 KiB.
Retornos: 0 sucesso, 1 replay executado mas os bytes divergem, 2 arquivo,
entrada, pins/projeto ou execução inválidos. Nenhum asset é levado
pelo share v1; sem o Kit e binário originais não se promete reconstruir
o estado esperado em outro computador.

`python3 tests/test_mossrail_replay_share.py build/engine` exporta a captura
nativa de 200 ticks de Ronda, comprova minimização/resultado determinístico,
remove a cápsula e repete a execução com o Kit em outro caminho. Exercita
hash divergente, rejeição de adulteração, campos extras, symlinks e
sobrescritas. Não testa replay de rede ou uma plataforma diferente.
