# MossUV

`python tools/mossrail_creative_uv.py --job fixtures/studio-grade/mossuv/technical-unwrap.json --zip > uv.zip` gera camadas UV por canto, áreas ocupadas, diagnóstico e um diagrama técnico por canal. Costuras cortam a adjacência inclusive quando seus dois lados compartilham o mesmo vértice 3D. Os canais usam LSCM esparso ou projeção planar, relaxamento com bordas fixas, densidade em texels/unidade e prateleiras com padding em tiles UDIM.

A checagem mede anisotropia via a transformação local do triângulo e sobreposição por interseção de triângulos com área positiva. Contato de borda não conta como overlap; uma auditoria explícita pode declarar pares permitidos. A saída UV calculada não aceita pares sobrepostos. A ocupação é área das faces nos tiles carregados, não porcentagem de bounding box. Uma ilha fechada precisa de cortes válidos antes de LSCM.

`python tests/acceptance_creative_uv.py` confere dois canais, UDIM 1001/1002, densidades, distorção e denúncia de dois overlaps indevidos no cenário de controle. A anisotropia 1,0 vale para o fixture de ilhas planas, não para qualquer superfície.
