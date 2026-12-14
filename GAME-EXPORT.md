# Exportar um jogo Web da Oficina

`tools/export_game.py` empacota **um jogo Web já executável**, incluindo
seus recursos locais explicitamente declarados. Não transforma projetos C++
arbitrários em WebAssembly e não publica nada.

Manifesto separado da pasta do jogo:

```json
{"version":1,"title":"Trinca de Barro · Clareira","entry":"index.html","files":["index.html"]}
```

Inclua no vetor cada script, folha de estilos, som, imagem e arquivo acessado
via JavaScript. O empacotador valida as referências declaradas em HTML;
dependências dinâmicas em CSS ou JavaScript exigem teste do jogo empacotado.
Use somente arquivos que você tem autorização para distribuir.

```sh
python3 tools/export_game.py web pasta-do-jogo --manifest jogo.json --out jogo-web.zip
python3 tools/export_game.py android-project pasta-do-jogo --manifest jogo.json --out jogo-android-fontes.zip --app-id br.oficina.jogo
```

- **Web:** extrair e servir em HTTP estático na raiz da pasta. Um HTML
  autocontido pode também abrir diretamente em um navegador compatível.
- **Android:** o ZIP é um projeto Android Studio, não um APK. O invólucro
  offline mantém o conteúdo num WebView, com origem HTTPS local interceptada
  pelo próprio app, sem permissão de internet e sem ponte JavaScript–Java.
  Não serve para rankings, login ou outros jogos que exigem rede.
  Para compilar, instale SDK 35 e JDK 17 e use Gradle 8.9 com AGP 8.7.3;
  `gradle assembleDebug` cria um APK de teste. O Android Studio pode buscar
  as dependências de compilação. O pacote não contém assinatura de produção.
- **Limite:** os pacotes carregam o jogo Web. Não se trata de uma versão
  Android com renderizador nativo ou de um substituto para exportar gameplay C++.
- **Teste nesta máquina:** geração determinística, entradas inválidas,
  hashes dos recursos, execução da amostra Web com toque emulado, estrutura
  Android inspecionada. Sem toolchain Android completa; APK não compilado nem
  executado nesta máquina.

Referência: [Android Developers: carregar conteúdo local](https://developer.android.com/develop/ui/views/layout/webapps/load-local-content).
