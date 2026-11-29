"""Original synthetic pixels encoded into real HEVC/HEIF; no downloaded photos."""
import io
from PIL import Image,ImageDraw
import pillow_heif


def heif_sample(size=(64,48),orientation=1,icc=None,nclx=None,multiple=False):
    image=Image.new('RGB',size,(70,150,190))
    draw=ImageDraw.Draw(image);draw.rectangle((0,0,size[0]//2,size[1]//2),fill=(200,60,40))
    exif=Image.Exif();exif[274]=orientation;exif[36867]='2026:11:29 12:34:56'
    if icc:image.info['icc_profile']=icc
    value=pillow_heif.from_pillow(image)
    if multiple:value.add_from_pillow(Image.new('RGB',size,(40,180,70)))
    output=io.BytesIO();kwargs={'quality':90,'enc_params':{'preset':'ultrafast'},'exif':exif.tobytes()}
    if nclx:kwargs.update(nclx)
    value.save(output,**kwargs);image.close()
    return output.getvalue()
