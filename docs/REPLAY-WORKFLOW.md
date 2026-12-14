# Gravar, reproduzir e investigar uma partida

## Jogo Web offline

Na página Web exportada para jogar, pressione **Reiniciar e gravar**.
O jogo começa do quadro zero e registra as teclas reais, incluindo
mudanças de controle por teclado ou toque; não lê outros apps. Pressione
**Parar gravação** e **Baixar replay**. O arquivo contém estados internos e
hashes por quadro. Revise-o antes de compartilhar. A gravação é opt-in,
em memória, até 3.600 quadros ou ~4 MiB; não envia nada. Dentro da aba Jogo
isolada no editor, o download permanece bloqueado.

Use **Ferramentas → Abrir inspetor de replay** no editor. Abra a captura
portátil, uma cápsula verificada ou a telemetria nativa; a comparação aceita
dois arquivos e mostra o primeiro tick e caminho divergentes. Avance, volte
ou marque um tick; rode em 0,25× a 4×. A interface inspeciona amostras
gravadas, não executa novamente o jogo nem revela fotos/áudio brutos.

## CLI nativa e agentes

```sh
./mossrail --workspace PROJETO replay capture --input PROJETO/input.json --frames 200 --out /tmp/privado.json
./mossrail --workspace PROJETO replay reproduce --capsule /tmp/privado.json
./mossrail --workspace PROJETO replay travel --capsule /tmp/privado.json --plan /tmp/posicoes.json
./mossrail replay compare --baseline base.json --current atual.json
```

- [Cápsula](REPLAY-CAPSULE.md): entradas, seed, telemetria e hash do ECS
  fixados ao projeto e à engine. O runtime testa novamente os mesmos ticks.
- [Cursor de checkpoints](REPLAY-VIAGEM-NO-TEMPO.md): para retroceder, o
  runtime restaura checkpoint real e reexecuta o trecho com entradas
  rebased, compara com o estado original e entrega snapshots inspectáveis.
  Não altera a partida original.
- [Compartilhamento mínimo](REPLAY-SHARE.md): `replay share`,
  `verify-share`, `unpack-share` e `reproduce-share`. O pacote mantém
  controles e hashes, sem assets, binário, nomes de arquivos do projeto
  ou telemetria bruta. O destinatário usa cópias confiáveis equivalentes.
- [Captura de falhas](REPLAY-CRASH.md): `replay crash` e
  `reproduce-crash` fixam controles, versão, código/sinal/timeout e último
  tick íntegro quando disponível. Não coletam core dump, stack de memória,
  textos de log nem diretórios pessoais.

O fluxo de depuração reversa é para simulações determinísticas locais,
não é um debugger arbitrário de C++ nem um gravador de partidas em rede.
O inspector mostra os hashes audiovisuais, não reproduz som ou vídeo já
gravados. O jogo reexecuta entradas para verificar imagem e áudio.
