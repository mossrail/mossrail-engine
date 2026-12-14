"""Actual creative slice and deliberate requirement mismatch."""
import copy,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R/'tools'))
from mossrail_document import Workspace
from mossrail_studio_vision import validate
def run():
    doc=json.loads((R/'fixtures/studio-grade/vision-ronda-neon.json').read_text())
    with Workspace(R,R/'build/engine',read_only=True) as w:
        a=validate(w,doc)
        assert a['passed'] and a['goal_frame']==178 and a['events']['interact']==19 and a['events']['goal']==178,a
        discrepant=copy.deepcopy(doc);discrepant['success']['goal_by_frame']=120
        discrepant['scope']['allowed_mechanics'].append('multiplayer')
        b=validate(w,discrepant)
        assert not b['passed'] and {d['kind'] for d in b['findings']}=={'mechanic-missing','success-criteria-fail'},b
    return {'section':76,'recovered':True,**a,'rejected_alternative_findings':b['findings']}
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
