# Personagem, rig e animação

Defina silhueta, expressão e adereço de reconhecimento. Trabalhe poses-chave antes de interpolar. Para uma aterrissagem, a intenção aparece na orientação, o peso na desaceleração e nas pernas, e o repouso na mudança de respiração. Compare a pose final à inicial de cada transição. Use apoios com tolerância lógica declarada e sockets quando o efeito pertence a um objeto.

Comece com peças rígidas e poses desenhadas. Aplique malha só à peça que pede deformação. Valide triângulos e pesos. Use uma cel corretiva quando o movimento quebrar o contorno. Eventos de regra preservam o ID no replay e não mudam se a animação for mais curta.

## Evidências

Overlay de ossos e malha, pixels 1×, diferenças de contorno, curva de contato, faixa de quadros e 1 clipe em velocidade normal. Prove o evento único e mantenha a possibilidade de reverter a skin separadamente.
