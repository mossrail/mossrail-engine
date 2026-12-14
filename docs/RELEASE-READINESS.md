# Auditoria de escopo e evidência de aceite

Use após passar os gates funcionais e revisar o escopo de cada tópico.

```sh
python3 tools/mossrail_release_readiness.py --workspace .
python3 tools/mossrail_release_readiness.py --workspace . --require-complete
```

O comando só lê. Verifica o digest da especificação oficial congelada, todos
os 75 títulos/IDs, o conjunto original de 65 IDs, estados e contadores. Para
cada tópico marcado como completo, exige critérios distintos, marcados como
aprovados, e um JSON da prova sob `docs/evidence/`, vinculado à mesma seção e
especificação. O relatório inclui o SHA-256 das provas lidas. Os caminhos não
seguem links; o leitor tem limite de 2 MiB por arquivo e 16 MiB no total.

Formato de prova da seção: `section`, `specification_sha256`, `clauses` e
`programs`, que é uma lista de comandos registrados com `argv` e `exit:0`.
Esses comandos são dados. Nada do manifesto ou dos recibos é executado.
Saída 0: integridade estrutural verificada. Com `--require-complete`, saída 3
se o escopo ainda estiver aberto. Saída 2 indica inconsistência ou erro de leitura.

A ferramenta detecta discrepâncias formais e fornece rastreabilidade. Não
prova que comandos declarados chegaram a rodar, nem que um critério cobre a
seção toda; a conclusão ainda depende de testes reproduzíveis e revisão. O
resultado não autoriza publicação nem substitui o recibo de gates catalogados.

Teste: `python3 tests/test_mossrail_release_readiness.py`.
