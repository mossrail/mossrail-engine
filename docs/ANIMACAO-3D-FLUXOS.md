# Fluxos de animação 3D (§23)

```sh
./mossrail animation3d run --plan fixtures/anim3d-flow/workshop.json > poses.json
./mossrail animation3d stream-read --file poses.json --first 5 --count 4
```

O plano `mossrail.anim3d-flow/v1` aponta para clipes JSON do amostrador
`pose3d` nativo, com duração, loop, árvore de juntas e tracks locais. Limite:
oito clipes, 32 juntas por rig e 120 poses em até dez segundos.
O motor C++ amostra os clipes e resolve as matrizes mundiais das poses
finais, e o skinning C++ deforma a malha ponderada. Os dados técnicos de
exemplo não são modelos de arte do jogo.

## Sequenciamento, blend e retarget

`segments` declara a próxima faixa em um tick e o número de quadros da
transição; a primeira começa em 0 sem blend. A posição e escala misturam
linearmente e a rotação usa o arco curto do quaternion xyzw. Capas
`overlay` usam peso e máscara; `additive` aplica a diferença para o bind.
Notifies são definidos no tick local do clipe ativo; o delta de translação
da raiz vem de poses consecutivas. Um reset de clipe também aparece como
deslocamento, portanto escolha transições coerentes para locomover.

Para trocar rig, declare mapa explícito de junta destino→fonte e
escala de translação. O retarget aplica diferenças locais ao bind de
destino; não inventa anatomia ou calibração. Um segmento pode pedir
`desired` em vez de ID fixo; o seletor escolhe a menor distância entre
vetores de features declarados, com desempate por nome.
A rota `animation3d import-samples --motion take.json` aceita uma
captura numérica `mossrail.anim3d-take/v1` já gravada/fornecida
(`fps,joints,frames` com TRS local completo) e devolve um clipe
STEP validado pela engine. Não lê sensor, câmera ou microfone.

## Restrições, deformação e distribuição

IK de dois elos posiciona cadeias rígidas de pé/mão usando alvo e polo;
até oito restrições podem atuar numa pose, incluindo look-at no eixo
local +X. O relatório distingue o alvo pedido, o alcançável e o resíduo.
A aplicação é sequencial: uma restrição posterior pode alterar uma cadeia
já resolvida. Não é um solver global de corpo inteiro.
O ragdoll opcional integra duas massas com gravidade, comprimentos e
plano de piso e mistura a pose resultante com o clipe. A prova mede massas
e comprimentos; não é um simulador 3D de corpos e contatos arbitrários.

Morphs são deltas por vértice com pesos por tick. Pesos para visemas podem
vir de um envelope de sílaba/fonema fornecido no plano; não há transcrição ou
detecção automática de fala. Deslocamentos faciais passam pelo skinning
nativo, pois as diferenças de vértices deformados são calculadas na mesma
malha ponderada. Instâncias de multidão reutilizam poses em fases diferentes
e relatam a posição raiz em suas origens, sem simular física individual
ou instancing de GPU.

O stream usa blocos zlib com SHA-256 e acesso seletivo. A leitura pula os
blocos não solicitados; os tocados precisam decodificar e verificar.
`make test-animation3d-flow` cruza as amostras com C++ nativo, testa
blends e máscaras, IK/retarget, deformação facial, ragdoll, fases de
múltiplas instâncias e stream com adulteração. Não é reprodução física ou
captura ao vivo nem migra os personagens dos templates existentes.
