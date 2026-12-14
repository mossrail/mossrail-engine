# Grafo tipado no jogo portátil Web (v1)

O interpretador de [grafo v1](VISUAL-SCRIPT.md) tem execução em Node e no
navegador. O adaptador opcional do player C++/WASM recebe eventos do
**mesmo loop que move e renderiza a Ronda Neon**, não uma simulação
duplicada em JS nem polling de telemetria. Reconhece `interact` (com
`actor`), `coin` (com `item`), `goal`, `dialogue_end` e `step`. Todos
têm argumento adicional `frame` inteiro. Eventos não declarados no grafo
são ignorados; campos mapeados são validados pela assinatura; ligação a
evento nativo não suportado falha no boot da extensão.

O grafo de exemplo exige falar com o guardião e depois chegar à saída.
A partida continua controlada pelo motor original; o grafo governa o
estado e sinal de conclusão desse objetivo adicional no HUD, não altera
posição, colisões, áudio nem a regra nativa de chegada. O HUD é texto de
estado, sem imagem nova.

## Uso e reprodução

Parta de uma pasta de build Web verificada produzida pelo procedimento
em [PORTABLE-RUNTIME.md](../PORTABLE-RUNTIME.md).

```sh
python3 tools/portable_runtime/package_visual_script.py /caminho/para/ronda-web \
  --out /tmp/ronda-neon-grafo.html
node tests/test_mossrail_visual_script_runtime.cjs
CHROMIUM=/caminho/para/chromium \
  node tests/test_mossrail_visual_script_browser.cjs /caminho/para/ronda-web
```

O empacotador verifica SHA-256 do HTML base e dos bytes WASM contra
`IDENTIDADE.json`; mantém exatamente esse WASM e incorpora os JS locais,
o grafo JSON e a saída textual no HTML novo. Não recompila nem cria
nova identidade assinada. A abertura é offline. O parâmetro `--graph`
troca o grafo, mas o texto de demonstração usa seus campos
`completed` e `briefed`; outros jogos devem fornecer seu próprio
apresentador. O compilador Python continua sendo a validação autoral,
a revisão canônica e o diff; o runtime JS expõe `compile`, `inspect`
e `run`. O grafo não é código executado pelo browser.

## Hook reutilizável e atomicidade

Antes de carregar o script do player, um build pode instalar até 8
objetos confiáveis `{id, connect}` em `globalThis.MossrailPortableExtensions`.
`connect()` retorna `{observeFrame(report), reset(), inspect()}`. O player
entrega uma cópia independente da telemetria depois de cada tick
executado, inclusive em replay. Não recebe acesso à instância WASM.
O hook é opt-in; o player sem adaptadores não coleta telemetria extra
durante a simulação ao vivo. Inspecione por
`OficinaPortable.extensions()[id]`: sucesso oferece `{ok:true,state}`,
falha oferece `{ok:false,diagnostic}`. Registro inválido ou erro de
uma extensão não desativa o resto do jogo; um reset tenta recuperar
extensões que chegaram a conectar.

`MossrailPortableVisualScript.connect(grafo, {present, maxSteps})` cria
um adaptador. Ele exige quadros consecutivos a partir de 0. As mudanças
de estado e sinais do grafo de um quadro saem juntas, ou são descartadas
juntas se um evento falhar ou o orçamento for excedido. Isto **não** é
rollback do C++ nem de efeitos externos de um apresentador confiável.
Snapshots são cópias; há um contador persistido só em memória e uma
janela de até 32 sinais recentes até o próximo reset. O HUD só recebe
snapshot após o commit do grafo. Replay e reset reiniciam sua execução.

## Evidência e limites

- **Node/Python:** diff profundo do estado/sinais/trace de 24 lotes de 12
  eventos; inclui texto Unicode. Testes de atomicidade quando o segundo
  evento do quadro esgota o orçamento, ordem de quadros, snapshots
  isolados e reset.
- **Chromium offline:** o controle de teclado do loop ao vivo aumentou
  o contador real de passos do grafo; o replay de 200 quadros manteve
  estado, pixels e áudio idênticos ao binário Linux do mesmo bundle. A
  extensão concluiu uma vez no quadro 178, com nove eventos de passo.
  Segundo replay, mesmo resultado; reset de toque, extensão defeituosa
  e tentativas de mutação de telemetria por outra extensão testados.
- Sem afirmação de Android físico ou integração nativa do interpretador.
  Ainda faltam estado persistente do grafo, hot reload, funções/subgrafos,
  editor nodal e tipos/ambientes além de gameplay (shaders, materiais,
  animação e VFX). Os tópicos 45 e 46 não ficam encerrados.
