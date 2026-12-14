# Acessibilidade no jogador Web portátil (§39)

A edição acessível é um HTML offline separado. Conserva o módulo WASM
do jogo e acrescenta controles locais opcionais; não modifica o
export original, o projeto nem as regras espaciais. Use uma exportação
local confiável. Os hashes em `IDENTIDADE.json` provam correspondência
dos bytes, não autoria ou segurança. O empacotador reaproveita o WASM,
não os scripts nem a marcação do HTML de entrada.

## Empacotar e abrir

Use a saída local do `tools/build_portable_runtime.py`, que contém
`index.html` e `IDENTIDADE.json`. Se for compilar uma nova base,
use o compilador e sysroot de WASI disponíveis no seu computador.

~~~sh
python3 tools/portable_runtime/package_accessibility.py DIRETORIO_BASE \
  --out ronda-acessivel.html --title 'Ronda Neon · acessível'
~~~

Opcionalmente, `--transcripts falas.json` fornece um mapa local de
identificadores de personagens para falas já revisadas. O jogador só
associa o texto à presença observada do falante na telemetria.
Sem o mapa, a região anuncia o falante sem inventar o que ele disse.

A pasta pai da saída deve existir e o arquivo não pode existir.
Abra o HTML localmente no navegador e escolha **Acessibilidade**.
Use Tab para navegar e Esc para cancelar a captura de uma tecla.

## Controles

- **Tela e leitura:** escala 100%, 125% ou 150% para texto HTML, alto
  contraste e filtros alternativos de cor no quadro do jogo.
  O texto desenhado dentro do canvas não é reescrito. Os filtros
  não garantem leitura de todas as pistas baseadas só em cor.
- **Movimento visual:** reduzir movimento e vista estável simplificam
  a apresentação da página. A opção de limitar flashes suaviza
  mudanças bruscas de luminosidade no quadro inteiro. Não desliga
  todos os efeitos nativos, nem garante segurança a pessoas com
  sensibilidade a flashes.
- **Comandos e ritmo:** remapeie o teclado ou use toque. Um controle
  reconhecido como `standard` usa D-pad/analógico esquerdo para
  direção, botão 0 para pulo e 2 para interação. Há alternância de
  direção sem manter botão pressionado e ritmo em 50%, 75% ou 100%.
  O ritmo só altera a cadência ao vivo, não os passos do replay,
  a geometria ou as regras de jogo.
- **Legendas:** região de estado anunciável para falar do objetivo,
  dos personagens e dos eventos conhecidos, como salto, passo e
  coleta. Esses eventos vêm da telemetria, não do reconhecimento
  de voz ou da leitura da onda de áudio.

As preferências são locais e o jogador continua funcionando quando
o armazenamento do navegador não está disponível. O teste examina
Chromium offline, controles e semântica de acessibilidade pelo
navegador, em viewport de desktop e móvel, com gamepad simulado.
Não é certificação, validação clínica, teste com leitor de tela
instalado ou teste em telefone/controle físico.
