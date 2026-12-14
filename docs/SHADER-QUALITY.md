# Pré-voo offline de shaders GLSL ES 3.00

Compila vertex e fragmento separadamente e faz link do par em OpenGL ES.
Não desenha, não executa shaders, não cria materiais nem altera os arquivos.
É uma ferramenta de QA isolada, não um backend GPU da Mossrail.

```sh
python3 tools/mossrail_shader_quality.py --root . \
  --vertex shaders/sprite.vert --fragment shaders/sprite.frag
python3 tests/test_mossrail_shader_quality.py
```

Informe caminhos relativos dentro do projeto. Cada arquivo precisa ser
UTF-8, ter até 32 KiB e começar (ignorando linhas vazias) por
`#version 300 es`. Não interpreta includes, múltiplas etapas, comandos do
projeto, comentários anteriores à versão ou diretivas externas. O leitor não
segue links nem caminhos com travessia. Não instala dependências, acessa a
rede ou executa o projeto.

O JSON `mossrail.shader-quality/v1` registra o compilador/dispositivo que foi
usado, hashes das fontes, os resultados por etapa, logs de até 4096 bytes e
o resultado do link (nulo se houve erro de compilação). Retornos: **0** ambos
compilaram e o link passou; **1** erro em compilação ou link; **2** entrada
inválida, backend indisponível ou timeout. Ao chamar pela API
`check(root, vertex, fragment)`, erros de entrada e backend são exceções
`InventoryError`; falhas de compilação/link retornam relatório com `ok: false`.

## Backend e evidência

O CLI local usa `libEGL.so.1` e `libGLESv2.so.2` via Python ctypes, com
Mesa surfaceless e renderização por software. Abre um pbuffer 1×1 para tornar
o contexto ES 3.x corrente, mas não envia nenhum comando de desenho. O
compilador roda em um subprocesso limitado a 15 segundos para isolar falhas;
não é um sandbox de segurança para fontes hostis.

No computador Linux cloud, a prova usou EGL 1.5, OpenGL ES 3.2 (Mesa
25.0.7) e llvmpipe (LLVM 19.1.7). Os testes compilam e ligam um par válido,
detectam um símbolo inválido no fragmento e detectam interface incompatível
(vec2 → vec3) apenas na ligação, além de rejeitar travessia, symlink, excesso
de tamanho e versão diferente. Os shaders de teste são textos descartáveis
em diretório temporário, sem produzir imagens ou alterações nos assets.

Chromium/WebGL2 não foi comprovado neste computador: o Chromium disponível
não expôs um contexto utilizável com o ANGLE SwiftShader local. Passar em
Mesa **não comprova** regras adicionais de WebGL2, compilação em navegadores,
GPU física, HLSL/Metal, execução visual ou vínculo do shader com um material
real da engine. Logs são do driver, cujos textos podem variar.
