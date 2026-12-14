import argparse,io,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
from PIL import Image,ImageCms
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tools'))
from mossrail_art_colorimetry import *
p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path,required=True);a=p.parse_args()
assert abs(decode([.04045,0,0])[0]-.00313080495)<1e-9
assert np.allclose(oklab([1,0,0]),[.62795536,.22486306,.12584630],atol=2e-8)
vals=np.random.default_rng(19).random((41,3));error=max(np.max(np.abs(encode(from_lab(oklab(decode(v))))-v)) for v in vals)
assert error<1e-12
assert contrast([1,1,1,1],[0,0,0,1])==21 and contrast([1,1,1,.5],[0,0,0,1])==11
assert abs(relative([1,0,0])-.2126)<1e-12
assert not measure({'space':'display-p3','color':[0,1,0]})['srgb_in_gamut'] and measure({'space':'display-p3','color':[0,1,0]})['display_p3_in_gamut']
with tempfile.TemporaryDirectory() as t:
    d=Path(t);s=d/'color.png';pic=Image.new('RGBA',(4,4),(93,47,121,169))
    icc=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes();pic.save(s,icc_profile=icc);raw=s.read_bytes()
    j=d/'profile.json';j.write_text(json.dumps({'asset':'palette','image':{'path':s.name,'sha256':sha(raw)},
      'samples':[{'color':[1,0,0],'against':[0,0,0]},{'color':[0,1,0],'space':'display-p3'}]}))
    out=d/'result.zip';subprocess.run([sys.executable,str(ROOT/'tools/mossrail_art_colorimetry.py'),str(j),str(out)],check=True,capture_output=True)
    with zipfile.ZipFile(out) as z:
        assert z.read('original')==raw and Image.open(io.BytesIO(z.read('working-srgb.png'))).tobytes()==pic.tobytes()
        assert json.loads(z.read('report.json'))['color_management']['embedded_icc_source_sha256']==sha(icc)
r={'section':161,'roundtrip_samples':41,'max_srgb_roundtrip_float_error':float(error),'relative_luminance_red':.2126,
  'contrast_black_white':21,'half_alpha_over_black_contrast':11,'p3_green_outside_srgb':True,'icc_and_alpha_preserved':True}
a.evidence.write_text(json.dumps(r,indent=2)+'\n');print(r)
