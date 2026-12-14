"""Validate the actual engine localization entry points and diagnostic format."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

engine=Path(sys.argv[1] if len(sys.argv)>1 else 'build/engine').resolve()
with tempfile.TemporaryDirectory() as tmp:
    w=Path(tmp); cat=w/'lang.json'; args=w/'args.json'
    cat.write_text(json.dumps({'version':1,'fallback':'pt-BR','locales':{
        'pt-BR':{'exit':'Saída','hello':'Oi, {name}!'},'ar':{'hello':'مرحبا، {name}!'},
        'zh-Hans':{'exit':'简体'},'zh-Hant':{'exit':'繁體'},
    },'assets':{'pt-BR':{'intro':'audio/intro.ogg'}}},ensure_ascii=False))
    args.write_text('{"name":"碧"}')
    def run(*a, error=False):
        result=subprocess.run([str(engine),'localization',a[0],str(cat),*map(str,a[1:])],
                              capture_output=True,timeout=10)
        if error:
            assert result.returncode==2 and not result.stdout
            assert json.loads(result.stderr)['diagnostics'][0]['code']=='MR_LOCALIZATION_INPUT'
            return None
        assert result.returncode==0,result.stderr
        return json.loads(result.stdout)
    assert run('validate')['valid']
    assert run('asset','ar','intro')['path']=='audio/intro.ogg'
    assert run('asset','ar','missing')['path'] is None
    ar=run('resolve','ar','hello',args)
    assert ar['text']=='مرحبا، 碧!' and ar['locale']=='ar' and ar['direction']=='rtl'
    assert run('resolve','zh-TW','exit')['text']=='繁體'
    assert run('resolve','en','hello')['missing_arguments']==['name']
    assert run('resolve','en','missing')['locale'] is None
    assert run('audit','ar')['missing']==['exit']
    args.write_text('{"name":{"script":"ignored"}}')
    run('resolve','ar','hello',args,error=True)
print('Native localization entry points: validated catalog, plural-ready resolution, RTL, fallback, audit and bounded diagnostics')
