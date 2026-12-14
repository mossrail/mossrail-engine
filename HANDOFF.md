## Oficina Preview 5 · Continuação

Faça `make test`. Depois leia [MIGRACAO.md](MIGRACAO.md) para os contratos de save e de paridade. A fonte continua sem dependência de nenhum jogo externo. Preserve os checkpoints como funcionamento local específico de palco; não prometa compatibilidade entre revisões. O próximo bloqueador principal é uma build Web autônoma do runtime (sem Python ou CLI Linux no usuário final), depois um mapa de estados e saves de campanha e a comparação com a versão aprovada do jogo.

# Handoff da Pixel Engine 1.0.3

A origem é o pacote `pixel-engine-1.0.2-fonte.tar.gz` com SHA-256 `ecdc3e3c9c660af2d1bbd4d99612f492fdaf41e05b30dbb7f4a349f64105f9bc`. A build estática foi produzida no Debian 13 amd64 com GCC 14.2 e zlib.

Leia [o contrato de produção](WORKSHOP.md) e [o papel para agentes](agents/PRODUCAO.md). O projeto mantém os caminhos originais de autoria e os contratos legados. Os novos mecanismos são opt-in nos manifests de stage e campanha.

```sh
make -j4 test
./build/engine scene render --in fixtures/workshop/kiln.scene.json --tick 23 --out /tmp/olaria
./build/engine scene render --in fixtures/workshop/mill.scene.json --tick 23 --out /tmp/moinho
./build/engine review character --in fixtures/workshop/lino.review.json --out /tmp/lino
```

Os oráculos estão em `tests/workshop.py`. A prova cobre duas rotas sem bloqueio em cenas distintas, separação de água na máscara de massa, material e oclusão do stage, contato e pausa de diálogo, layout em quatro tamanhos, revisão cega, edição de um áudio com reaproveitamento seletivo, duas terminações de Lume, minijogo com falha e checkpoint e trailer derivado de replay.

Antes de aumentar a complexidade de arte, repita a revisão sem luz e em tamanho nativo. Os limites atuais incluem máscara por viewport, a resolução e as regras próprias da campanha de espelhos, segmentação de texto adequada ao escopo latino do exemplo e revisão editorial externa para originalidade, legibilidade final, ritmo dos ciclos e avaliação auditiva. Para comparar com a 1.0.2, use o pacote de entrada e preserve os goldens das quatro suítes anteriores.

## Handoff: Oficina preview 1

A entrada foi o pacote fonte Pixel Engine 1.0.3. Leia OFICINA.md para comandos, oráculos, compatibilidade e escopo que não foi implementado. As adições estão em author/workshop_world.cpp, nas operações de author/edit.cpp e nos fixtures/testes da Oficina. A edição conserva o nome de versão 1.0.3 para os contratos legados; capabilities identifica oficina-preview.1.

## Handoff: Oficina preview 2

O pacote da preview 1 fica intocado. Consulte INTEGRACAO.md e testes em tests/oficina.py. A pureza RGBA do asset fonte é preservada; o palco indexado recusa alteração de cor por padrão. Continue com preparação de colisão composta/navegação e ferramentas de interface interativa antes de compor o mundo privado solicitado.

## Handoff: Oficina preview 3

SESSAO.md documenta a sessão, o cliente local, o atlas animado e nd-view. O teste privado Rota do Viveiro não integra esta distribuição. Nenhum PNG de terceiros entrou no pacote fonte.
