# APK local da Oficina, sem Gradle

`tools/build_android_test.py` usa a mesma fonte que o exportador Android Studio e o mesmo manifesto de conteúdo Web. O APK é um aplicativo de teste com WebView e assets locais; não contém permissões de Internet, chave de lançamento ou código de atualização. O app não abre Chrome. Isso **não** converte a lógica do jogo Web em binário Android nativo.

## Compilar e verificar

Tenha Android SDK Platform 35, Build Tools 35.0.0, Java JDK 17+ com `keytool`, Python 3.9+ e Linux. Alternativamente, use um Java runtime e passe `--ecj /caminho/ecj.jar` para compilar Java 8 sem `javac`.

```sh
python3 tools/build_android_test.py /caminho/jogo \
  --manifest /caminho/game.json --sdk "$ANDROID_HOME" \
  --app-id br.oficina.meujogoteste --out /tmp/Oficina_Teste.apk
```

A ferramenta verifica o alinhamento, a assinatura APK v2, o identificador de pacote, a ausência da permissão de Internet e os bytes de cada arquivo do jogo dentro do APK. A assinatura é local e efêmera. Builds separadas assinadas assim **não** atualizam uma instalação anterior do mesmo pacote; para atualização use uma chave de desenvolvimento persistente no fluxo normal do Android Studio e preserve o identificador da variante. Não use estes APKs em produção. A instalação, se permitida pelo dispositivo, continua sujeita ao instalador Android.

A [prova de compilação](docs/evidence/android-trinca-apk.json) é da amostra offline da Clareira: sem ranking, independente do jogo publicado. Arte e regras dessa amostra rodam na camada Web. A prova não afirma que o APK rodou em um celular físico.

A [Ronda Neon](docs/evidence/android-ronda-apk.json) usa o mesmo HTML/WASM da prova Web; o APK confirma a identidade do conteúdo, não uma execução em WebView Android.
