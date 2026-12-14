# Ecossistema de extensões locais

`python tests/acceptance_studio_extension.py` cria um projeto RPG limpo, abre o SDK JSON-RPC, testa contrato inválido e instala o pacote após processar os três adaptadores. Consulte `fixtures/studio-grade/extension/manifest.json` para um exemplo, incluindo versões, licença declarada, origem e SHA de cada entrada.

A CLI `python tools/mossrail_studio_extension.py --manifest MANIFEST --project-dir PROJETO` valida e prepara o pacote temporariamente. Acrescente `--install` para gravar somente o ZIP da extensão no projeto. Uma instalação existente não é substituída. A sugestão Git é somente informativa: não cria commit, remoto ou publicação.

Os adaptadores fixos verificam e preservam um PNG, convertem WAV PCM16 para mono 24 kHz com FFmpeg local e passam uma receita de geometria por Blender headless, desabilitando scripts automáticos, depois pela importação nativa de glTF. O PNG do caso é a cartela gerada previamente por ImageGen; não há conector remoto obrigatório. O plugin não pode trazer scripts, executáveis ou comandos próprios. Não é sandbox geral para plugins arbitrários. Atribuições e licenças do manifesto são declarações, não autorização de distribuição. O identificador privado desaconselha redistribuir os assets gerados de teste sem revisão.
