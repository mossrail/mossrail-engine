# Oficina integrada ao palco (preview 2)

O editor/replay de planta e o palco de produção usam agora o mesmo motor de movimento em modo Oficina. Não há segundo script de animação para fingir a travessia. O palco ainda usa paleta indexada: use `exact` para nunca trocar uma cor visível, ou opte por `nearest` para uma revisão temporária com contagem dos pixels mapeados. A importação fiel da Oficina não é alterada pelo palco.

No JSON entregue a `engine scene render`, inclua:

```json
{
  "workshop": {
    "world": "planta.json",
    "input": "trajeto.json",
    "camera": "follow",
    "palette_mode": "exact",
    "dialogue_events": {
      "lantern_checked": {
        "speaker": "Nilo",
        "text": "Luz na mão.",
        "ticks": 24,
        "reveal": 2
      }
    }
  }
}
```

Este é um trecho de configuração; o palco ainda exige `version`, `ticks` e sua `palette`. `input` usa o formato do replay de Oficina. Só a entrada `steps` participa da simulação no palco; asserções próprias da gravação, sons da captura direta e blocos de contato não são vetados nem executados pelo palco. Execute `workshop replay` se precisar desses oráculos. O palco recusa truncar o roteiro; uma duração maior completa o resto com repouso.

- **Câmera:** `follow` acompanha o avatar com limites e centraliza mapas menores que a tela. `authored` usa a trilha `camera` normal do palco. Nenhum desses offsets muda a planta ou o corpo do avatar.
- **Som e comportamento:** `event_cues` e `actors[].event_inputs` aceitam o nome específico de um evento de Oficina (por exemplo, `lantern_checked` ou `grass_step`) e o tipo genérico (`interact` ou `step`). No som, a chave específica tem precedência; no comportamento, a chave específica tem a última palavra se as duas escreverem a mesma variável. A amostra sonora é alinhada ao tick da interação. Os passos da captura continuam a ser marcas simples de locomoção, não inferência biomecânica.
- **Diálogo:** `dialogue_events` liga uma ação real à fala, usando o layout do `dialogue_ui` ou a caixa básica do palco. A fala disparada tem prioridade sobre a fala agendada enquanto estiver ativa; novo disparo válido substitui a fala anterior. Segurar a mesma tecla não gera interação repetida; solte e volte a acionar. Opções nomeadas podem escolher o próximo nó ou encerrar a fala.
- **Geometria:** polígonos simples opcionais e até oito vazios por volume usam o mesmo recorte para física e pintura. O contorno é amostrado no centro de cada pixel. A peça retangular continua suportada. Pisos podem definir `step` para vincular som por superfície. O ID do chão e a chave usada são registrados no replay.
- **QA:** o trace expõe eventos, corpo, pose, nível e posição, além de câmera, comportamento e fala. A gravação integral do palco pode ser validada pelo EDL. `--tick` ainda produz só a imagem selecionada e não um vídeo completo. O palco guarda a revisão da planta, dos dados/arte utilizados e o hash do roteiro. Mantive o modo original compatível.
- **Limites:** a planta não pode ser combinada no mesmo palco com a composição indexada anterior, replay legado ou tabuleiro-piloto. As camadas e atores dirigidos do palco podem coexistir, acima da pintura da planta. Ainda faltam oclusão mútua genérica entre atores e todas as camadas, integração com campanha/web no runtime, controle de escolhas em toque/gamepad no runtime, edição colaborativa e ferramentas avançadas de 3D e direção.

A prova automatizada usa apenas fixtures de regressão já locais. `make test` cobre travessia, caminho bloqueado, área vazada, replay equivalente, evento único ao segurar, ligação de fala/comportamento/som, câmera e recusa de cor ausente. Nenhum pack de terceiros é incluído.

## Verificação de travessia por busca

`workshop path --in PLANTA.json --input ALVO.json --out NOVA_PASTA` recebe `{"target":[130,46],"level":0,"diagonal":false}`. Usa a mesma função de movimento do avatar ao buscar uma rota determinística em coordenadas nativas e níveis. Não teleporta, não atravessa quinas e recusa alvo na água ou sem espaço. `budget` limita a quantidade de nós visitados. Diferencia alvo bloqueado, sem rota e busca truncada por orçamento. Uma rota curta gera `replay.json` com a asserção de chegada, pronto para executar no simulador. Não é ainda uma malha de navegação, nem controle em tempo real de personagens não jogáveis.

## Escolhas com roteiro e UI reutilizável

Na fala acionada por evento, declare até quatro `choices`. Cada escolha tem `label` (texto), `signal` (evento para áudio e comportamento) e opcional `next` (chave de outra fala). O layout escolhido em `dialogue_ui` pode vincular textos `choice1` até `choice4` e mostrar cada um com `when: "choice1_visible"` e equivalentes. Nada é desenhado se o layout não consumir esses tokens.

No roteiro do palco, `dialogue_next` revela o resto da fala, ou fecha uma fala simples já completa; `dialogue_skip` a fecha; `choice_1` a `choice_4` selecionam somente opções já reveladas. Segurar o comando não duplica a escolha. O evento `dialogue_choice` inclui chave, índice, amostra de áudio e nó de origem. Na Oficina sem palco, esses comandos não movem o avatar. Isso não instala um cliente gráfico nem substitui a UI da campanha existente.
