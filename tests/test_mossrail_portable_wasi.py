"""The offline exporter rejects unsupported WASI capabilities before packaging."""
import base64
import os
from pathlib import Path
import re
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_document import Fault
from mossrail_portable_wasi import verify
SOURCE=(ROOT/'tools/portable_runtime/player.js').read_text()
FMT=b'\x00asm\x01\x00\x00\x00'

def entry(name,module=b'wasi_snapshot_preview1',kind=b'\0'):
    value=bytes((1,len(module)))+module+bytes((len(name),))+name+kind+b'\0'
    return FMT+bytes((2,len(value)))+value

class Wasi(unittest.TestCase):
    def test_player_supported_wasi_call(self):
        self.assertEqual(verify(entry(b'fd_close'),SOURCE)[0]['name'],'fd_close')
        self.assertEqual(verify(FMT,SOURCE),[])
    def test_report_fixed_dependency_before_offline_packaging(self):
        for name,module in [(b'clock_time_get',b'wasi_snapshot_preview1'),(b'fd_close',b'env')]:
            with self.assertRaises(Fault) as exc:
                verify(entry(name,module),SOURCE)
            self.assertEqual(exc.exception.data['code'],'MR_PORTABLE_UNSUPPORTED_IMPORT')
    def test_existing_real_wasm_if_supplied(self):
        sample=os.environ.get('MOSSRAIL_REJECTED_PORTABLE')
        if not sample:self.skipTest('provide an explicitly analyzed build to run this real mismatch regression')
        m=re.search(rb'<script id="oficina-wasm" type="application/octet-stream">([^<]+)</script>',Path(sample).read_bytes())
        self.assertIsNotNone(m)
        with self.assertRaises(Fault) as exc:
            verify(base64.b64decode(m[1]),SOURCE)
        self.assertEqual(exc.exception.data.get('import_name'),'clock_time_get')
if __name__=='__main__':unittest.main(verbosity=2)
