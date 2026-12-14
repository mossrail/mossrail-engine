# Plataformas: execução, pacote e handoff

```sh
./mossrail platforms catalog
./mossrail platforms probe
./mossrail platforms desktop --spec minha-plataforma.json --out Mossrail-desktop.zip
./mossrail platforms web --base build-arch75/ronda-neon --out Mossrail.html
./mossrail platforms apple --base build-arch75/ronda-neon --out Mossrail-Xcode.zip
./mossrail platforms inspect-android --apk /caminho/para/teste.apk --sdk /caminho/sdk --package br.oficina.rondaneonteste
```

As saídas novas não sobrescrevem os projetos. Um recibo de pacote
verifica formato, conteúdo e arquitetura; ele não equivale a rodar o jogo
nativo no aparelho de destino. Nenhuma rota publica ou instala artefatos.

- **Linux e servidor:** motor ELF x86‑64 executado e pacote headless estático
  verificado. Há receita Linux ARM64 e validação do ELF, mas o jogo inteiro
  não foi executado em ARM64. A transferência Vulkan real foi feita no
  Lavapipe em CPU; não é prova de renderer Vulkan completo ou GPU física.
- **Windows:** verificador de PE x64/ARM64, incluindo subsistema console
  no headless, receita de cross-build **apenas para replay portátil** com
  LLVM-MinGW externo e rota de jogo offline WASM no navegador. O engine
  completo ainda depende de interfaces Linux; não há DirectX ou edição
  nativa Windows testada. Para SDK e ARM64, veja a
  [documentação de desenvolvimento Windows on Arm](https://learn.microsoft.com/windows/arm/).
- **macOS, iOS e iPadOS:** handoff Xcode com fontes SwiftUI, WKWebView
  offline, WASM fixado, alvos arm64 e configuração de toque/orientação.
  Detecta disponibilidade de Metal no SDK; o renderer do pacote continua
  no WebKit, não em Metal. Compilação e assinatura oficial pendem de
  [Xcode](https://developer.apple.com/documentation/xcode).
- **Android:** APK real do jogo portátil, assinatura v2, pacote/launcher
  e manifesto verificados contra SDK Android 35; WebView offline e eventos
  de toque presentes. Não inclui ELF ARM64 próprio neste APK (DEX/WebView)
  nem valida Vulkan, toque físico ou outro telefone.
- **Web:** a ponte WebGPU apresenta a textura RGBA enviada pelo mesmo
  WASM, com shader sem suavização e fallback Canvas2D. No nosso navegador
  a prova local usou o fallback; o caminho WebGPU não foi verificado
  em aceleração física. A simulação continua no WASM.
- **Steam Deck:** empacotamento offline com a Gamepad API e opção SDL no
  Linux. Nenhuma avaliação física ou certificação da Valve foi feita.
  [Critérios oficiais](https://partner.steamgames.com/doc/steamhardware/compat).
- **VR/AR:** loader OpenXR consultado sem abrir sessão; poses e entradas
  têm adaptador por snapshots. Não se afirma passthrough, render ou
  controle físico sem runtime/dispositivo.
- **PlayStation, Xbox e Nintendo:** handoff exige acesso e aprovação
  oficiais. Nenhum SDK buscado, instalado ou contornado; nenhum binário
  produzido ou certificado.

O aceite integrado `tests/acceptance_platforms.py` usa o APK de teste
que a equipe já tem, o WASM pinado, o Chromium local e um ICD Vulkan
disponível. Caminhos configuráveis: `MOSSRAIL_ANDROID_APK`,
`MOSSRAIL_ANDROID_SDK`, `MOSSRAIL_TEST_PORTABLE_BASE`, `CHROMIUM` e
`VK_DRIVER_FILES`. Sem esses SDKs/artefatos, não invente sucesso.
