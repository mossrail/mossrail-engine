# CI/CD da Mossrail

O comando usado pelos workflows também roda localmente. O perfil `validate`
produz um recibo JSON, e `package` produz um candidato local que pode conter
ELF e fonte, com changelog, versões e SHA-256. Não há criação de release,
deploy, assinatura, credencial de distribuição ou upload pelo CLI.
Escolha um diretório de saída absoluto que ainda não existe, fora do checkout.

```sh
python3 tools/mossrail_ci.py run --profile validate --out /tmp/mossrail-validacao
python3 tools/mossrail_ci.py run --profile package --compiler gcc \
  --version 0.1.0-ci --out /tmp/mossrail-candidato
python3 tests/acceptance_ci.py
```

## Isolamento, cache e revisão

1. O runner constrói uma cópia de fonte em staging privado, confere os
   checksums e rejeita caminhos perigosos. Compilador/verificações nativas
   recebem ambiente mínimo, área de trabalho temporária, logs com orçamento
   e filtro Linux libseccomp: não abrem sockets de rede, não iniciam
   listeners nem conectam a sockets de serviços do host. O socketpair
   privado permanece disponível. Não é isolamento completo de filesystem
   contra código hostil; a CI hospedada deve usar runner efêmero.
2. Sintaxe e formatação são conferidas no escopo de arquivos da pipeline,
   sem executar fontes analisadas e sem reformatação automática. Uma segunda
   etapa checa padrões conhecidos de segredos nos arquivos declarados e
   permissões/pins dos workflows. As ocorrências registram só tipo,
   caminho e linha; não é prova universal de ausência de segredos.
3. Cada chave de cache fixa perfil, toolchain, snapshot e receita: uma
   chave parecida não restaura. Cada cópia tem hash, é ELF e vira arquivo
   novo com modo privado; corrupção vira cache miss. Só habilite cache
   de executáveis sob a mesma administração; não confie em cache externo
   nem use cache de PR para promover binários.
4. Um único cenário local passa pelo compilador, três oráculos de regressão
   e benchmark (incluindo 200 quadros da Ronda Neon), cache e verificação
   do pacote. Os benchmarks usam conteúdo dourado e reportam tempos
   medidos, sem converter variações de velocidade do host em falso
   resultado semântico. O relatório registra fase, códigos e hashes;
   não replica stdout bruto de código ou compilador.
5. O SBOM inventaria dependências declaradas e licenças/fontes de evidência;
   não é atestação legal sobre a cadeia inteira. Fontes externas excluídas
   não viram parte do pacote por estarem presentes no computador. Os
   assets e componentes sem licença/distribuição confirmada ficam no
   relatório de revisão. O bundle local fica **candidato**, não promoção.

## GitHub Actions

- PRs e pushes de branch acionam a matriz GCC 13/14 com runner efêmero,
  permissão de conteúdo somente leitura, ações de terceiros fixadas por
  SHA, sem checkout persistente de credenciais e sem cache de binários
  partilhado. Relatórios e diagnóstico das etapas podem ser retidos no
  Actions, inclusive em falhas.
- Um evento em tag existente (release já publicado por alguém, ou execução
  manual explícita) monta o candidato após a matriz passar. A receita não
  edita release nem faz deploy. Um candidato que ainda precisa de revisão
  fica na área privada temporária do runner; só há retenção de seu arquivo
  como artefato do Actions se a política estiver resolvida e o ledger dos
  65 tópicos estiver completo. Logs curtos e recibos podem ser retidos sem
  levar o candidato junto. O verificador do ledger lê evidências registradas
  sem executar seus comandos.
- Os workflows foram preparados e inspecionados aqui. Não foram publicados,
  acionados ou validados por um runner hospedado nesta rodada. Os builds
  locais não provam disponibilidade dos executores remotos.

Referências: [libseccomp](https://github.com/seccomp/libseccomp/blob/main/include/seccomp.h.in),
[checkout v6.0.2](https://github.com/actions/checkout/commit/de0fac2e4500dabe0009e67214ff5f5447ce83dd) e
[upload-artifact v6.0.0](https://github.com/actions/upload-artifact/commit/b7c566a772e6b6bfb58ed0dc250532a479d7789f).
