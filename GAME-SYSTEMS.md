# Sistemas de jogo Web

A biblioteca reutilizável `tools/game-systems-web-runtime.js` expõe
`OficinaGameSystems` no navegador e CommonJS no Node. Ela é incremental: não
substitui os saves de jogos existentes nem a lógica de campanha do motor C++.

- **Salvamento.** Injete um armazenamento com `getItem/setItem`, uma chave
  por projeto/perfil, a versão de dados, estado inicial, validador e migrações
  puras por versão. Chame `load()` no início, trate o `status` e depois
  chame `save(progress)`. Escritas alternam dois slots e conferem o resultado
  por leitura: se uma cópia estiver danificada, a outra continua disponível.
  A migração é aplicada em memória; o seguinte salvamento grava a versão
  nova. A aplicação nunca sobrescreve automaticamente os dois slots quando
  há uma versão futura ou quando ambos são inválidos. Status `conflict`
  significa que uma aba mudou a cópia válida desde o último load/save desta
  aba. Isso detecta desatualização, mas não é um bloqueio atômico entre abas.
  Limite em número de caracteres UTF-16, sem criptografia, sincronização
  remota, detecção de alterações válidas ou importação de formatos antigos
  fora do envelope da biblioteca. Não armazene credenciais.
- **Ações.** Crie `actions()`, conecte `connectInput` a um elemento que
  contém botões `data-action`, configure códigos de teclado, botões e eixos
  de gamepad padrão. Em cada frame, use `pollGamepads()` e `sample()` para
  obter conjuntos independentes com ações mantidas, recém-pressionadas e
  soltas. Pressionar dois dispositivos não conta duas vezes. Pressionar e
  soltar no mesmo frame preserva os dois eventos. Não captura atalhos com
  Ctrl/Meta/Alt nem o teclado de campos/botões em foco. Integre a ativação
  nativa dos botões por teclado/leitor de tela com `click` de detalhe zero,
  como a demo. Use `dispose()` ao desmontar a cena. O módulo não remapeia
  controles não-padrão, não emula repetição e não testa hardware por si só.
- **Texto.** [Catálogos Web](docs/LOCALIZATION.md) com fallback por escrita e
  idioma, plural e formatação Intl, pseudolocalização, diagnóstico de chaves
  e placeholders, troca de idioma e resolução de mídia relativa.

## Prova executável: Trilha de sementes

No diretório da fonte:

```sh
node tests/game_systems.cjs
python3 -m http.server 8796 --bind 127.0.0.1
# Abra http://127.0.0.1:8796/demos/game-systems/
# Em outro terminal, com Playwright instalado:
node tests/game_systems_browser.cjs
```

O teste de navegador aceita `OFICINA_CHROMIUM`, `OFICINA_SYSTEMS_URL` e
`OFICINA_SYSTEMS_SCREENSHOT`. A demo permite jogar com teclado, toque ou
controle com mapeamento padrão, alternar português e inglês e continuar
depois de recarregar. Tem botões nativos rotulados, foco visível, texto de
estado anunciado e localização da peça marcada sem depender da cor.

Verificado em Chromium com toque emulado: migração v1→v2, persistência,
recuperação de cópia, teclado, foco e toque. O Gamepad API passou por fixtures
de botões, eixo/deadzone e desconexão no Node, sem controle físico. Não
verificado com leitores de tela reais nem celulares físicos. Áudio,
rede e integração com o runtime nativo não foram feitos nessa frente.
