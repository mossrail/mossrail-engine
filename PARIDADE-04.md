# Oficina · Paridade 04

## Mesa de cenas

Foi redesenhada como uma bancada de desenho técnico, com papel claro,
prancheta azul, símbolos próprios e seleção em terracota. No celular, a
barra inferior dá acesso direto ao palco, à hierarquia e ao inspetor. A
prancheta agora diferencia raízes e filhos por símbolos, realça as conexões
da seleção e tenta evitar a sobreposição de etiquetas. A arte do jogo não é
renderizada por este editor de transformações.

A mesma cena JSON continua sendo a fonte para a interface e para os comandos
dos agentes. São mantidos arrasto, transformação, parentesco, desfazer/refazer
e importação/exportação. O fluxo passou no Chromium desktop e com toque
emulado (390 × 844). O modo paisagem (844 × 390) foi inspecionado sem rolagem
horizontal. Não houve teste em aparelho físico.

## Colisões antecipadas

O `rigid-2d` agora elimina candidatos cujas caixas varridas não se cruzam
antes do cálculo preciso de impacto. A ordem determinística e a correção
posicional continuam iguais. Cenas muito densas recorrem ao caminho antigo;
o limite de trabalho e o comportamento de saturação do solver continuam.

- 28 cenários A/B: estados amostrados e contatos idênticos ao modo exaustivo.
- Cena esparsa de 98 corpos: 7 testes detalhados de impacto contra 33.271 no
  original; 28.518 verificações posicionais em ambas.
- Cena densa: fallback e 2.340 testes detalhados em ambas.
- Regressões e comparações das capacidades anteriores passaram.

```sh
make test
make test-parity
python3 tests/rigid2d_broadphase.py build/engine
```

Use `"measure_pairs":true` no JSON de simulação para ver os contadores e
`"broadphase":false` no objeto `config` para comparar com o modo exaustivo.
A contagem de testes não é medida de FPS nem prova que a Oficina supera o
Godot. Esta revisão não foi aplicada ao Trinca de Barro.
