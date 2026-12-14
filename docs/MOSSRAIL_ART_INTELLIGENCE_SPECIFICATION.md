# Mossrail — Art Intelligence
## Especificação técnica complementar · tópicos 154–193

**Status:** requisitos de implementação, não funcionalidades verificadas. Complementa os 153 tópicos anteriores sem substituí-los.

## Objetivo e arquitetura
Transformar imagens geradas por ferramentas externas em assets nativos, editáveis, consistentes e jogáveis. A Mossrail deve implementar algoritmos próprios quando adequado, com núcleo independente de modelos, operação headless Debian e paridade CLI/API/editor. A geração artística inicial deve usar ferramenta de imagem; operações algorítmicas de reconstrução, edição, renderização e validação são permitidas e necessárias. Não substituir geração artística por desenhos improvisados. Se a ferramenta estiver indisponível, registrar bloqueio. Não confundir uma prancha conceitual com spritesheet pronto.

### Contrato transversal obrigatório
- Cada operação recebe IDs estáveis, versão do asset, perfil artístico, parâmetros, seed quando aplicável e região opcional. Retorna JSON com status, métricas, unidades, confiança, violações, coordenadas, sugestões, artefatos e versão resultante.
- Separar análise de mutação: dry-run, patch revisável, aplicação atômica, hash de precondição, undo/redo e histórico. Nunca alterar referência original.
- Armazenar raster nativo RGBA/indexado, camadas, máscaras, pivôs, paleta, grade, clips e metadados em formato versionado; exportar PNG e atlas com manifesto.
- Executar sem GUI; oferecer previews offscreen, diffs, recortes ampliados por nearest neighbor e capturas em escala nativa. CPU como fallback quando viável.
- Métricas objetivas não substituem julgamento artístico. Limiares configuráveis por projeto, calibrados em exemplos aprovados. Resultados ambíguos exigem revisão; não inventar confiança.
- Cada tópico exige testes unitários, integração, regressão, documentação de API e evidência reproduzível. Os nomes de comandos abaixo são propostas, não APIs existentes.

```json
{"asset":"hero","revision":"sha256:...","grid":{"width":32,"height":32,"origin":[0,0]},"palette":"world-v1","region":[0,0,32,32],"mode":"dry-run","seed":42}
```

## Requisitos técnicos

### 154. Reconstrução de pixel art verdadeira

**Implementação:** Estimar passo e origem da grade por autocorrelação de bordas e busca robusta; reconstruir células por mediana de cor e cobertura alfa; preservar original e mapa de confiança.

**Aceitação e testes:** Testar escalas inteiras, ruído, compressão e grades ambíguas; rejeitar reconstrução sem confiança suficiente.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.154`.

### 155. Detecção de grades inconsistentes

**Implementação:** Medir resíduos de bordas em relação à grade global e localizar mudanças de fase e tamanho por janela; emitir máscara de violações.

**Aceitação e testes:** Detectar deslocamentos de um pixel em fixtures sintéticas sem marcar bordas válidas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.155`.

### 156. Normalização da resolução nativa

**Implementação:** Definir dimensões, origem, pivô e pixels por unidade; reamostrar por nearest neighbor quando aplicável e reconstruir quando necessário.

**Aceitação e testes:** Exportar PNG nativo e verificar ampliação inteira sem interpolação.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.156`.

### 157. Análise de clusters de pixels

**Implementação:** Extrair componentes conexos por cor, contornos, área, perímetro e adjacência; distinguir conectividade 4 e 8.

**Aceitação e testes:** Comparar clusters esperados em sprites com diagonais e buracos.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.157`.

### 158. Correção de pixels isolados

**Implementação:** Detectar componentes pequenos e outliers cromáticos; propor patches condicionados a máscaras de detalhes intencionais.

**Aceitação e testes:** Preservar olhos, brilhos e partículas aprovados; desfazer patch exatamente.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.158`.

### 159. Controle de antialiasing artístico

**Implementação:** Classificar pixels de transição por posição e rampa; permitir AA manual estilizado conforme perfil, bloquear suavização subpixel não autorizada.

**Aceitação e testes:** Validar diagonais com e sem AA e transparência nas bordas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.159`.

### 160. Controle de dithering

**Implementação:** Detectar padrões periódicos, densidade e ruído; oferecer Bayer e difusão de erro com restrições de região e paleta.

**Aceitação e testes:** Verificar padrões e impedir vazamento entre materiais.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.160`.

### 161. Ciência das cores

**Implementação:** Converter sRGB linear e OKLab; medir distância perceptual, luminância e contraste; respeitar perfis de cor.

**Aceitação e testes:** Testar conversões, gamut e contraste em referências conhecidas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.161`.

### 162. Paleta global compartilhada

**Implementação:** Criar registro versionado de cores por função e material; quantizar com pesos perceptuais e cores bloqueadas; permitir exceções justificadas.

**Aceitação e testes:** Contar cores RGBA reais e detectar cores fora da paleta; preservar cores semânticas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.162`.

### 163. Rampas de cores e hue shifting

**Implementação:** Representar rampas ordenadas por luminosidade, temperatura e material; detectar degraus redundantes e oferecer remapeamento seletivo.

**Aceitação e testes:** Testar monotonicidade quando exigida e preservar contraste de leitura.
**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.163`.

### 164. Consistência de materiais

**Implementação:** Definir assinaturas de madeira, pedra, metal, água e pele por rampas, textura e resposta à luz.

**Aceitação e testes:** Comparar objetos do mesmo material em cenas distintas e sinalizar desvios.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.164`.

### 165. Consistência de escala

**Implementação:** Registrar pixels por unidade, dimensões físicas, pivôs e referências de altura; visualizar assets lado a lado.

**Aceitação e testes:** Verificar portas, avatar, inimigos e objetos na mesma escala de mundo.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.165`.

### 166. Consistência de perspectiva

**Implementação:** Definir projeção, ângulo de câmera, eixos e planos de apoio; medir alinhamento de arestas e pontos de contato.

**Aceitação e testes:** Testar objetos top-down, isométricos e híbridos com projeções conhecidas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.166`.

### 167. Consistência de iluminação

**Implementação:** Registrar direção, intensidade, temperatura e regras de sombra; comparar regiões iluminadas e oclusas.

**Aceitação e testes:** Detectar inversões de luz em fixtures; permitir emissivos e exceções.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.167`.

### 168. Preservação da identidade

**Implementação:** Manter ficha versionada com silhueta, marcas, proporções, acessórios e referências por direção; comparar frames alinhados.

**Aceitação e testes:** Detectar perda de acessórios e mudanças de identidade sem penalizar poses válidas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.168`.

### 169. Preservação anatômica

**Implementação:** Registrar landmarks, esqueleto, limites articulares e proporções específicas da espécie; permitir estilização explícita.

**Aceitação e testes:** Testar poses válidas e membros ausentes ou duplicados; revisão externa para casos ambíguos.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.169`.

### 170. Análise de silhuetas

**Implementação:** Gerar máscaras binárias, contornos e ocupação; comparar formas em escala nativa e contra fundos variados.

**Aceitação e testes:** Medir distinção entre personagens e inimigos em poses de combate.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.170`.

### 171. Legibilidade em resolução nativa

**Implementação:** Renderizar sem zoom, medir contraste local e separação de elementos importantes; testar fundos reais.

**Aceitação e testes:** Identificar olhos, armas, perigos e itens sem depender de ampliação.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.171`.

### 172. Economia de detalhes

**Implementação:** Medir densidade de bordas, entropia local e frequência espacial por região; propor simplificação sem apagar marcas.

**Aceitação e testes:** Comparar variantes com avaliação contextual e preservar pontos focais.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.172`.

### 173. Intenção artística

**Implementação:** Registrar finalidade narrativa, função de gameplay e justificativa de decisões em manifesto de asset.

**Aceitação e testes:** Exigir critérios explícitos e revisão por agente distinto; não inferir intenção apenas por métricas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.173`.

### 174. Hierarquia visual

**Implementação:** Mapear contraste, tamanho, posição e saliência aproximada; associar prioridades a elementos interativos.

**Aceitação e testes:** Testar leitura de ameaças, objetivos e HUD em capturas reais.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.174`.

### 175. Composição e enquadramento

**Implementação:** Analisar distribuição de massas, áreas focais, recortes e equilíbrio em câmeras de jogo.

**Aceitação e testes:** Verificar cenas em múltiplas proporções e estados de câmera.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.175`.

### 176. Espaços negativos e respiro
**Implementação:** Calcular ocupação, distância entre elementos e regiões livres; reservar áreas de navegação e UI.

**Aceitação e testes:** Detectar sobreposição, poluição visual e bloqueio de caminhos.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.176`.

### 177. Continuidade temporal

**Implementação:** Alinhar frames por pivô e landmarks; medir diferenças, fluxo e mudanças cromáticas por região.

**Aceitação e testes:** Detectar flicker e saltos não intencionais; respeitar smear frames e efeitos.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.177`.

### 178. Preservação de volumes

**Implementação:** Comparar área projetada e segmentos corporais por pose; registrar limites de squash and stretch.

**Aceitação e testes:** Detectar deformação acidental sem impedir antecipação e impacto estilizados.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.178`.

### 179. Avaliação de peso e movimento

**Implementação:** Analisar trajetória do centro de massa aproximado, contatos dos pés, timing, aceleração e recuperação.

**Aceitação e testes:** Testar foot sliding, ciclos de caminhada e ataques com antecipação e impacto.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.179`.

### 180. Prevenção de deformações

**Implementação:** Validar continuidade de contornos, articulações, proporções e interseções; gerar mapa de suspeitas.

**Aceitação e testes:** Detectar membros extras e distorções em fixtures, com revisão de exceções.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.180`.

### 181. Validação de spritesheets

**Implementação:** Definir células, duração, pivôs, margens, padding, ordem e eventos; extrair frames sem texto ou UI da referência.

**Aceitação e testes:** Verificar contagem, recorte, transparência, bleeding e reprodução de todos os clips.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.181`.

### 182. Validação de tilesets

**Implementação:** Definir conectores de borda, regras de vizinhança, colisão e oclusão; testar combinações por enumeração e seeds.

**Aceitação e testes:** Detectar costuras, tiles ausentes e incompatibilidades de borda.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.182`.

### 183. Correção de transições ambientais

**Implementação:** Analisar interfaces água-terra, pisos, alturas e materiais; editar bordas e metadados de navegação em conjunto.

**Aceitação e testes:** Testar pontes, margens, portas e copas com avatar em movimento.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.183`.

### 184. Revisão artística contextual

**Implementação:** Capturar asset no jogo em múltiplos fundos, iluminação, escalas e estados; associar achados a coordenadas e IDs.

**Aceitação e testes:** Comparar referência aprovada e execução real; registrar diferenças justificadas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.184`.

### 185. Correção regional não destrutiva

**Implementação:** Aplicar patches por máscara, camada e região com precondição de hash; proteger pixels aprovados.

**Aceitação e testes:** Garantir igualdade bit a bit fora da máscara e rollback exato.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.185`.

### 186. Memória artística persistente

**Implementação:** Versionar guia de estilo, decisões, exemplos aprovados, exceções e dependências em arquivos consultáveis.

**Aceitação e testes:** Recuperar regras por asset e detectar referências obsoletas.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.186`.

### 187. Aprendizado por referências autorizadas

**Implementação:** Extrair estatísticas de paleta, clusters, proporções e composição de referências licenciadas; armazenar proveniência.

**Aceitação e testes:** Bloquear referências sem autorização conforme política do projeto; testar transferência de regras sem cópia indevida.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.187`.

### 188. Revisão independente entre agentes

**Implementação:** Separar criação e aprovação por sessões; registrar evidências, críticas, patches e resolução de conflitos.

**Aceitação e testes:** Impedir autoaprovação quando política exigir revisão independente; registrar indisponibilidade de revisor.
**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.188`.

### 189. Prevenção de regressões artísticas

**Implementação:** Versionar golden images, hashes, métricas e exceções; executar diffs regionais em CI.

**Aceitação e testes:** Detectar alterações fora do escopo e exigir aprovação para atualizar baseline.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.189`.

### 190. Originalidade e identidade visual

**Implementação:** Manter vocabulário visual próprio; comparar similaridade com referências autorizadas e assets internos como sinal de revisão.

**Aceitação e testes:** Avaliar variedade e coerência; não tratar similaridade como prova jurídica ou originalidade garantida.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.190`.

### 191. Procedência, licenciamento e transparência

**Implementação:** Registrar ferramenta, versão quando disponível, fontes, licença, transformações e aprovações; exportar inventário de direitos.

**Aceitação e testes:** Bloquear publicação com origem desconhecida quando política exigir; preservar trilha de auditoria.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.191`.

### 192. Eficiência computacional

**Implementação:** Cache por hash, processamento em lote, geração regional, limites de tentativas e medição de CPU/GPU e tempo.

**Aceitação e testes:** Comparar custo e qualidade antes/depois; não inventar consumo energético sem medição.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.192`.

### 193. Benchmarks artísticos comparativos

**Implementação:** Executar tarefas fixas com referências autorizadas, mesmos orçamentos e hardware; medir qualidade técnica, revisão cega, tempo e retrabalho.

**Aceitação e testes:** Publicar fixtures, versões, resultados, falhas e intervalos de incerteza; não declarar paridade sem evidência.

**Interface:** expor análise, relatório estruturado e preview; quando houver correção, expor patch reversível conforme contrato transversal. Identificador sugerido: `art.193`.

## Pipeline de produção obrigatório
1. Definir guia artístico, resolução nativa, escala, paleta e critérios de aprovação.
2. Gerar referências com ferramenta de imagem, incluindo personagem, ambiente, inimigos, boss, UI e estados visuais.
3. Segmentar imagens; remover fundos e rótulos; reconstruir grade e paleta; extrair assets, camadas e frames. Não presumir que partes ocultas podem ser recuperadas fielmente: gerar referências adicionais quando necessário.
4. Inspecionar e corrigir seletivamente; validar identidade, materiais, movimento, tiles e legibilidade.
5. Integrar sprites, colisões, pivôs, animações, eventos, efeitos e navegação à engine.
6. Capturar execução real e comparar com referências; revisão independente e regressão antes da aprovação.

## API e organização propostas
`mossrail art inspect`, `art grid reconstruct`, `art palette validate`, `art animation validate`, `art patch preview`, `art patch apply`, `art review`, `art benchmark` — todos com JSON, códigos de saída e documentação. Bibliotecas sugeridas: MossPixelGrid, MossPixelCluster, MossPalette, MossStyle, MossIdentity, MossSilhouette, MossComposition, MossAnatomy, MossTemporal, MossLighting, MossPerspective, MossRetouch, MossCritic, MossArtMemory, MossProvenance e MossArtBenchmark. Reutilizar módulos existentes antes de duplicar código.

## Benchmark integrado: jogo inspirado em Forager
Usar as quatro referências aprovadas (personagem branco com mochila, ambiente de ilha, slime e Guardião Corrompido) fornecidas separadamente. Criar jogo executável com coleta, exploração, combate, boss em três fases, HUD, áudio e animações. Validar escala compartilhada, oclusão, colisões, paleta útil, uniformidade real da grade, transições e fluidez. Capturar gameplay real, não mockup. Comparar regiões correspondentes às referências, registrar diferenças de design e defeitos. As referências conceituais não são garantia de grade uniforme ou contagem real de cores.

## Metas de escala e aprovação
Metas propostas: 100 assets, 1.000 frames, 500 tiles, 50 personagens, 30 interfaces e 10 ambientes. Executar primeiro amostra pequena, depois ampliar. Medir cores reais, violações de grade, costuras, regressões, tempo de produção, retrabalho e avaliações cegas com critérios publicados. Exigir zero violações de invariantes rígidos configurados (por exemplo, pixels fora da paleta bloqueada), sem impor zero alertas subjetivos. Registrar falsos positivos e negativos em fixtures rotuladas.

## Ordem de implementação sugerida
Fundação: 154–163 e 185–186; coerência: 164–176; animação e ambiente: 177–183; revisão e governança: 184 e 187–192; benchmark integrado: 193. Ajustar dependências após auditoria dos módulos existentes.

## Definição de concluído
Cada requisito deve ter implementação real, API descobrível, testes executados, documentação, exemplos e relatório de evidências. Não marcar como concluído apenas por compilar ou criar stubs. Registrar limitações e falhas. A qualidade profissional e a aceitação pública não podem ser garantidas por algoritmos; validar com jogos reais e avaliações independentes, respeitando direitos e transparência.

