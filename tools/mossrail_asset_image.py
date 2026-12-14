"""Bounded RGBA derivatives from existing static raster pixels."""
from io import BytesIO
from mossrail_document import Fault

FORMATS={'png':'PNG','jpg':'JPEG','jpeg':'JPEG','webp':'WEBP','bmp':'BMP',
         'tga':'TGA','tiff':'TIFF','tif':'TIFF','dds':'DDS'}

def build(raw,ext,profile):
    fmt=FORMATS.get(ext)
    if fmt is None:
        raise Fault('MR_ASSET_UNSUPPORTED','Unsupported raster format.')
    try:
        from PIL import Image
    except ImportError:
        raise Fault('MR_ASSET_DEPENDENCY','Pillow is needed for raster assets.') from None
    edge,thumb,compression=(profile[k] for k in ('max_image_edge','thumb_edge','compression'))
    try:
        with Image.open(BytesIO(raw),formats=[fmt]) as src:
            w,h=src.size
            if min(w,h)<1 or max(w,h)>edge or w*h>3*1024*1024:
                raise Fault('MR_ASSET_LIMIT','Raster is too large and will not be resampled.')
            if getattr(src,'n_frames',1)!=1 or getattr(src,'is_animated',False):
                raise Fault('MR_ASSET_UNSUPPORTED','Expected static imagery with one page.')
            rgba=src.convert('RGBA')
            rgba.info.clear()
        alpha=rgba.getchannel('A').getextrema()[0]<255
        peak=max(w,h)
        tw,th=(w,h) if peak<=thumb else (max(1,(w*thumb+peak//2)//peak),max(1,(h*thumb+peak//2)//peak))
        preview=rgba if (w,h)==(tw,th) else rgba.resize((tw,th),Image.Resampling.NEAREST)
        def png(image):
            out=BytesIO()
            image.save(out,format='PNG',compress_level=compression)
            return out.getvalue()
        primary=png(rgba)
        return {'png':primary,'thumb.png':primary if preview is rgba else png(preview)},{
          'width':w,'height':h,'mode':'RGBA','rgba_bytes':w*h*4,'has_alpha':alpha,
          'thumb_width':tw,'thumb_height':th,'source_format':fmt}
    except Image.DecompressionBombError:
        raise Fault('MR_ASSET_LIMIT','Raster exceeds decompression caps.') from None
    except (OSError,ValueError,SyntaxError,EOFError,TypeError,OverflowError):
        raise Fault('MR_ASSET_IMAGE','Invalid raster for the declared extension.') from None
