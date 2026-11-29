"""Private, resource-bounded image normalizer. Bytes on stdin; no user paths or network.

Invoked with isolated Python by image_conversion. A nonzero exit is deliberately
opaque to the caller: native decoder errors must not become API diagnostics.
"""
import io
import json
import math
import os
import sys
import warnings

MAX_INPUT=10*1024*1024
MAX_OUTPUT=32*1024*1024
MAX_PIXELS=64_000_000
TARGET_PIXELS=20_000_000
MEMORY_BYTES=768*1024*1024


def limits():
    if os.name=='posix':
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES))
        resource.setrlimit(resource.RLIMIT_CPU,(25,25))
        resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_OUTPUT,MAX_OUTPUT))
        resource.setrlimit(resource.RLIMIT_CORE,(0,0))


def main():
    limits()
    from PIL import Image,ImageOps,ImageCms
    raw=sys.stdin.buffer.read(MAX_INPUT+1)
    if not raw or len(raw)>MAX_INPUT:return 3
    heif=len(raw)>=16 and raw[4:8]==b'ftyp'
    if heif:
        import pillow_heif
        info=pillow_heif.libheif_info()
        import re
        match=re.match(r'^(\d+)\.(\d+)\.(\d+)',info['libheif'])
        if not match:return 4
        version=tuple(map(int,match.groups()))
        if version<(1,23,7) or 'libde265' not in info.get('decoders',{}):return 4
        pillow_heif.register_heif_opener(thumbnails=False,aux_images=False,depth_images=False,decode_threads=2)
        if pillow_heif.options.DISABLE_SECURITY_LIMITS:return 4
    Image.MAX_IMAGE_PIXELS=MAX_PIXELS
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw)) as image:
            fmt=image.format
            if fmt not in {'JPEG','PNG','WEBP','HEIF'} or getattr(image,'n_frames',1)!=1:return 2
            if image.width<1 or image.height<1 or image.width*image.height>MAX_PIXELS:return 3
            captured=None
            try:
                from datetime import datetime
                exif=image.getexif();value=exif.get_ifd(34665).get(36867) or exif.get(36867)
                if value:captured=datetime.strptime(str(value),'%Y:%m:%d %H:%M:%S').date().isoformat()
            except (ValueError,TypeError,KeyError,AttributeError):pass
            profile=image.info.get('icc_profile')
            if not profile and fmt=='HEIF':
                # Load only the adjacent, shipped implementation, not cwd/PYTHONPATH.
                import importlib.util
                from pathlib import Path
                spec=importlib.util.spec_from_file_location('lj_image_colour',Path(__file__).with_name('image_colour.py'))
                colour=importlib.util.module_from_spec(spec);spec.loader.exec_module(colour)
                profile=colour.nclx_icc(image.info.get('nclx_profile'))
            if profile is not None and (not isinstance(profile,bytes) or len(profile)>1024*1024):return 2
            orientation=image.info.get('original_orientation',1)
            extra_orientation=False
            if fmt=='HEIF' and orientation in range(2,9):
                import importlib.util
                from pathlib import Path
                spec=importlib.util.spec_from_file_location('lj_heif_orientation',Path(__file__).with_name('image_heif_orientation.py'))
                helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
                extra_orientation=not helper.has_container_orientation(raw)
            image.load()
            if image.width*image.height>MAX_PIXELS:return 3
            # Reduce before color/clean-pixel copies: a 48MP HEIC must fit the
            # independent memory ceiling, not require several full-size buffers.
            if image.width*image.height>TARGET_PIXELS:
                ratio=math.sqrt(TARGET_PIXELS/(image.width*image.height))
                image.thumbnail((max(1,math.floor(image.width*ratio)),max(1,math.floor(image.height*ratio))),Image.Resampling.LANCZOS,reducing_gap=2.0)
            ImageOps.exif_transpose(image,in_place=True)
            oriented=image
            if extra_orientation:
                transforms={2:Image.Transpose.FLIP_LEFT_RIGHT,3:Image.Transpose.ROTATE_180,4:Image.Transpose.FLIP_TOP_BOTTOM,5:Image.Transpose.TRANSPOSE,6:Image.Transpose.ROTATE_270,7:Image.Transpose.TRANSVERSE,8:Image.Transpose.ROTATE_90}
                oriented=oriented.transpose(transforms[orientation])
            import struct
            srgb_bytes=bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes())
            srgb_bytes[24:36]=struct.pack('>6H',2000,1,1,0,0,0);srgb_bytes[84:100]=bytes(16)
            srgb_data=bytes(srgb_bytes);srgb=ImageCms.ImageCmsProfile(io.BytesIO(srgb_data))
            alpha=oriented.getchannel('A') if 'A' in oriented.getbands() else None
            if profile:
                source=ImageCms.ImageCmsProfile(io.BytesIO(profile))
                oriented=ImageCms.profileToProfile(oriented,source,srgb,outputMode='RGB')
            else:
                oriented=oriented.convert('RGB')
            if alpha is not None:
                clean=Image.new('RGB',oriented.size,'white');clean.paste(oriented,mask=alpha)
            else:
                clean=Image.new('RGB',oriented.size);clean.paste(oriented)
            if clean.width*clean.height>TARGET_PIXELS:
                ratio=math.sqrt(TARGET_PIXELS/(clean.width*clean.height))
                clean=clean.resize((max(1,math.floor(clean.width*ratio)),max(1,math.floor(clean.height*ratio))),Image.Resampling.LANCZOS)
            output=io.BytesIO()
            clean.save(output,format='JPEG',quality=95,subsampling=0,icc_profile=srgb_data)
            data=output.getvalue()
            header=json.dumps({'captured_on':captured,'input_format':fmt,'width':clean.width,'height':clean.height},separators=(',',':')).encode()+b'\n'
            if len(header)+len(data)>MAX_OUTPUT:return 3
            sys.stdout.buffer.write(header);sys.stdout.buffer.write(data)
    return 0


if __name__=='__main__':
    try:sys.exit(main())
    except (Exception,MemoryError):sys.exit(2)
