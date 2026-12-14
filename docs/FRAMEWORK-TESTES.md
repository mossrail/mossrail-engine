# Framework de testes

```sh
CHROMIUM=/caminho/para/chromium ./mossrail test-framework run
./mossrail test-framework catalog
```

Uma execução integra os grupos conhecidos e separa `passed`, `failed` e
`blocked`, com fatos e versão do executável. Ela não executa comandos
descritos em relatórios. A execução local verificou casos nativos,
pixels e áudio, propriedades de física, replay, etapas de rede local
e persistência, CPU/memória/carregamento, linhas/branches de uma unidade
original e navegador offline com localização e acessibilidade. A falta
do Chromium correto não aciona nova bateria: só o grupo web foi
reaberto com o executável local informado.

## Aparelho real

O perfil padrão não conecta ao celular e não conta Chromium emulado
como aparelho. Um operador pode submeter evidência externa de um
aparelho USB já autorizado via `./mossrail test-framework device --help`.
O operador escolhe explicitamente ADB, serial, artefato, instrumentação
e recibo fixados por SHA. A ferramenta só observa o dispositivo, sem
instalar aplicativo ou fazer login, e confere o vínculo do recibo.
Não é atestação criptográfica de hardware nem repetição do teste.

Um coletor opcional gera uma página offline para o jogo WASM existente:

```sh
python3 tools/mossrail_test_phone.py --base build-arch75/ronda-neon --out Mossrail-teste-celular.html
```

A página mede entrada por toque confiável do navegador e deslocamento
real em retrato e paisagem. O JSON é baixado localmente, não enviado
a ninguém. Navegador nenhum distingue automaticamente um aparelho real
de toda emulação disponível; a testemunha do usuário e a evidência USB
são rótulos distintos. Nenhum teste físico foi executado nesta entrega.

A cobertura é do arquivo original `core/timeline.cpp`, não da engine toda.
Rede usa AF_UNIX privado. Os tempos pertencem ao host observado. O workflow
CI existente liga o pipeline local; não houve execução GitHub ou matriz
multiplataforma física nesta rodada.
