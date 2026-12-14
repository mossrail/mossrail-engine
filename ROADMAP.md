# Estado de entrega e próximos critérios de aceite

## Implementado e verificado no Debian 13 amd64

| Marco | Evidência e critério |
| --- | --- |
| P0 · Arte sem perda | RGBA da amostra PNG igual após importação. Patch com hash-base escreve uma variante, preserva cels irmãos e só altera pixels selecionados. Exportação de atlas, poses, silhueta, onion skin, guias e comparação por clusters. |
| P0 · Interface e tipografia | Lua, broto e brasa lado a lado a 24, 32 e 40 px. Onça e marca ARCO em folha a 1×. Atlas bitmap com métricas, kerning e fallback exibiu “Trinca de Barro · Coração da Mata” sem glifos substituídos. |
| P1 · Rig e regras | Harpia, humano e quadrúpede são amostras próprias. Travas de apoio atingem tolerância de 1 px nos contatos da cena Ponte das Raízes. Eventos e estados observáveis por tick. Piloto 3×3 registra dois empates, ficha, dano e vitória. Alterar o comprimento de uma animação mantém os resultados. |
| P2 · Cena dirigida | Mapa de colisão separado da arte, variantes Blob 47, transições e substituição local. Ponte e Coração da Mata com camadas, dossel, água e oclusores. Busca determinística reproduz o pixel do tick exato. |
| P3 · Som e trailer | Quatro buses e stems. Fixture normal sem clipping e fixture saturada acusada antes do clamp. EDL contém replay de jogo, piloto e cena dirigida, em 16:9 e 9:16. MP4, quando habilitado, é medido com ffprobe. |
| Base e entrega | Goldens RGBA/PCM/telemetria dos três templates 1.0, hashes dos elementos de replay e smoke do instalador pela decodificação nativa. |

## Depende de material ou validação externa

- As amostras de Harpia, onça, lua e marca são próprias deste projeto. Para validar a identidade existente, são necessários os PNGs e metadados aprovados, além de referências dos ângulos da ponte e da árvore. O aceite é importar sem perda, comparar as poses no tamanho lógico e aprovar o clipe em reprodução.
- As regras do piloto 3×3 são provisórias. A paridade depende do código ou de fixtures do Trinca original, especialmente desempates, ficha, dano e ordem de aplicação. O aceite é replay compartilhado com o mesmo estado de partida em cada jogada. Campanha e ranking originais ficam fora desse piloto.
- A CI foi configurada e os mesmos comandos foram executados localmente. Execuções hospedadas, outros toolchains/arquiteturas e ensaios em navegador ficaram sem validação neste ambiente. A prévia entregue é mídia estática e vídeo.

## Extensões ainda abertas

- Malha triangular, pesos e corretivos continuam posteriores ao caso de uso que provar que peças rígidas e cels autorais são insuficientes. O aceite deve medir continuidade da máscara, apoio e proporções.
- O cache atual é por conteúdo do documento de arte e da revisão de seu render. Invalidação e rebuild incrementais de um grafo completo de assets de cena e EDL exigem cache separado e um teste que mude uma dependência indireta.
- O layout de cenas mantém canvas lógico 320×180. O enquadramento vertical explícito está no EDL. Uma cena nativa vertical com rearranjo de UI e teste de navegador é um marco distinto.
- Os presets de água usam campo vetorial por regiões, máscara e obstáculos. Ferramentas de spline, simulação avançada de respingos em geometria e composição em malha não fazem parte desta etapa.
- As transições atuais do EDL incluem corte ou dissolve a partir do último quadro/amostra anteriores. Um crossfade de dois planos móveis e trilhas independentes com sobreposição de tempo precisa de uma política explícita de duração e teste de áudio.
- A revisão de arte anota quadros-chave e verifica critérios mensuráveis. A aprovação editorial e a revisão artística independente, com reprodução de cada corte, continuam pendentes.
