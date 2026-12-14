"""Use actual local decoders and check copied pixels or decoded samples."""
import io
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from mossrail_asset_image import build as image
from mossrail_asset_media import build as media
from mossrail_document import Fault

PROFILE={'max_image_edge':512,'thumb_edge':16,'compression':6,'audio_rate':24000}

class RasterMedia(unittest.TestCase):
    def test_raster_png_jpeg_webp_and_bound(self):
        from PIL import Image
        rgba=Image.new('RGBA',(32,24),(20,60,80,155))
        rgba.putpixel((4,7),(70,80,12,255))
        for ext,fmt,src in [('png','PNG',rgba),('jpg','JPEG',rgba.convert('RGB')),
                            ('webp','WEBP',rgba),('tiff','TIFF',rgba)]:
            out=io.BytesIO();src.save(out,format=fmt,**({'lossless':True} if ext=='webp' else {}))
            raw=out.getvalue()
            assets,meta=image(raw,ext,PROFILE)
            self.assertEqual((meta['width'],meta['height'],meta['rgba_bytes']),(32,24,3072))
            with Image.open(io.BytesIO(raw)) as decoded, Image.open(io.BytesIO(assets['png'])) as built:
                self.assertEqual(decoded.convert('RGBA').tobytes(),built.tobytes())
            with Image.open(io.BytesIO(assets['thumb.png'])) as thumb:
                self.assertEqual(thumb.size,(16,12))
            with self.assertRaises(Fault):
                image(raw,ext,{**PROFILE,'max_image_edge':16})

    def test_real_local_compressed_audio_and_media_reject(self):
        with tempfile.TemporaryDirectory(prefix='mossrail-test-media-') as folder:
            tmp=Path(folder)
            wav=tmp/'sine.wav'
            with wave.open(str(wav),'wb') as w:
                w.setparams((1,2,16000,3200,'NONE','not compressed'))
                w.writeframes(b''.join(struct.pack('<h',round(5000*math.sin(i*math.tau*440/16000))) for i in range(3200)))
            for ext,enc in [('wav',None),('flac','flac'),('ogg','libvorbis'),
                            ('opus','libopus'),('mp3','libmp3lame')]:
                compressed=tmp/f'sine.{ext}'
                if enc:
                    subprocess.run(['/usr/bin/ffmpeg','-nostdin','-v','error','-i',str(wav),
                                    '-c:a',enc,'-y',str(compressed)],check=True,timeout=10)
                result,m=media(compressed.read_bytes(),ext,PROFILE)
                self.assertEqual(m['rate'],24000)
                with wave.open(io.BytesIO(result['wav'])) as w:
                    self.assertEqual((w.getframerate(),w.getsampwidth(),w.getnchannels()),(24000,2,1))
                    self.assertTrue(any(w.readframes(w.getnframes())))
            with self.assertRaises(Fault):
                media(b'not video','mp4',PROFILE)

if __name__=='__main__':
    unittest.main()
