# Editor unificado local

Abra `tools/creative-studio/workbench.html` em um servidor estático local apontado à raiz do workspace (sem publicação). Clique **Projeto de exemplo** ou abra arquivos `mossrail.creative-core/v1`; as abas mantêm estados e históricos independentes. A referência gerada é `fixtures/studio-grade/unified-editor/reference-imagegen.png`. A captura desktop implementada pode ser comparada em `docs/evidence/studio-115-editor/desktop.png`. A implementação segue posição dos painéis, contraste, tipografia, fundo escuro e acento menta; não é cópia pixel idêntica do mockup.

Painéis: hierarquia, cena, inspector, timeline de revisões e assets. **Alternar lado** reposiciona inspector e hierarquia. O viewport tem editor de pixel, deslocamento e gizmo de plano; **Profundidade** altera Z na projeção. O atalho configurável alterna ferramenta contextual; Ctrl/⌘+Z e Ctrl/⌘+Shift+Z desfazem/refazem. A timeline navega pelas revisões, preservando o núcleo transacional; não é a timeline de animação. **Abrir segunda janela** espelha o viewport em tempo real e pode ser levado pelo usuário a outro monitor. Não solicita permissões para mover janelas automaticamente.

Repita com `node tests/acceptance_creative_editor.cjs` em Playwright/Chromium. O teste usou 1280×800 e retrato 480×760, duas abas de documentos e uma segunda janela real do navegador. Percorre seleção, gizmos, foco, hover, controles desabilitados e restauração da timeline. Não validou múltiplos monitores físicos.

## Revisão pela referência enviada

A referência principal passou a ser `fixtures/studio-grade/unified-editor/user-reference.png`. A interface real segue seu cabeçalho em duas faixas, cena central, hierarquia à esquerda, inspector alto à direita e Assets/Timeline embaixo. O logotipo usa o recorte da referência, e o bosque foi gerado separadamente sem controles/pixels de personagens sobrepostos. O canvas renderiza sprites, grade, translação, rotações de plano, escala e gizmo em camadas reais. As áreas de navegação abrem os painéis correspondentes; não representam implementação completa de cada ferramenta futura. A timeline demonstra revisões do documento e exportação JSON, não simula clipes de animação fictícios. Os screenshots de revisão usam 1672×941 e retrato 480×760, com popup sincronizado e sem hardware de múltiplos monitores.

A partir do tópico 123, a aba **Animação** ao lado de **Timeline / Revisões** mostra cels vinculadas, durações e reprodução, com áudio opcional. O histórico de edições permanece separado.
