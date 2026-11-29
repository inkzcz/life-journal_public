"""Actual image bytes and bounded native decoder tests; also runs on native Windows."""
import io
from pathlib import Path
import sys
import time

import pytest
from fastapi import HTTPException
from PIL import Image,ImageCms
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
from app.services.image_upload import prepare_image
from app.services.image_conversion import heif_content,MAX_INPUT
from app.services.image_colour import nclx_icc
from heif_samples import heif_sample


@pytest.fixture(scope='module')
def sample():return heif_sample()


@pytest.mark.parametrize('name',['IMG_2147.HEIC','IMG_2147.heif','other.dat'])
def test_real_heif_is_content_identified_and_only_jpeg_is_kept(sample,name):
    assert heif_content(sample)
    files,metadata=prepare_image(sample,name)
    assert metadata['mime_type']=='image/jpeg' and metadata['filename'].endswith('.jpg')
    assert set(files)=={'original','preview.webp','thumbnail.webp'}
    assert files['original']!=sample and files['original'].startswith(b'\xff\xd8')
    with Image.open(io.BytesIO(files['original'])) as image:
        assert image.format=='JPEG' and image.size==(64,48)
        assert image.getexif().get(274) is None
        assert ImageCms.ImageCmsProfile(io.BytesIO(image.info['icc_profile'])).profile.xcolor_space.strip()=='RGB'
    assert metadata['captured_on'].isoformat()=='2026-11-29'


@pytest.mark.parametrize('orientation,size',[(1,(64,48)),(3,(64,48)),(6,(48,64)),(8,(48,64))])
def test_container_and_exif_orientation_is_applied_once(orientation,size):
    files,metadata=prepare_image(heif_sample(orientation=orientation),'orientation.heic')
    assert (metadata['width'],metadata['height'])==size
    with Image.open(io.BytesIO(files['original'])) as image:assert image.size==size


def test_conversion_is_stable_across_clock_ticks_for_retry_idempotence(sample):
    first,one=prepare_image(sample,'repeat.heic');time.sleep(1.05)
    second,two=prepare_image(sample,'repeat.heic')
    assert first==second and one==two


def test_display_p3_nclx_and_icc_are_normalized_to_srgb():
    profile=nclx_icc({'color_primaries':12,'transfer_characteristics':13})
    for source in [heif_sample(nclx={'color_primaries':12,'transfer_characteristics':13}),heif_sample(icc=profile)]:
        files,metadata=prepare_image(source,'p3.heic')
        with Image.open(io.BytesIO(files['original'])) as image:
            assert 'sRGB' in ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(image.info['icc_profile'])))
            assert image.mode=='RGB' and metadata['mime_type']=='image/jpeg'
            # Public color facts, independent native CMS oracle, away from JPEG edges.
            original=Image.new('RGB',(1,1),(70,150,190));expected=ImageCms.profileToProfile(original,ImageCms.ImageCmsProfile(io.BytesIO(profile)),ImageCms.createProfile('sRGB'),outputMode='RGB').getpixel((0,0))
            actual=image.getpixel((55,40));assert max(abs(a-b) for a,b in zip(actual,expected))<12


@pytest.mark.parametrize('raw',[b'not a photo',b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic',b'\x89PNG\r\n\x1a\ninvalid'])
def test_corrupt_or_forged_containers_fail_without_files(raw):
    with pytest.raises(HTTPException) as error:prepare_image(raw,'fake.heic')
    assert error.value.status_code==415


def test_valid_raster_with_false_heic_extension_uses_actual_content():
    stream=io.BytesIO();Image.new('RGB',(8,6),'blue').save(stream,format='PNG');data=stream.getvalue()
    files,metadata=prepare_image(data,'fake.heic')
    assert metadata['mime_type']=='image/png' and files['original']==data


def test_multiple_images_and_oversized_input_remain_rejected():
    with pytest.raises(HTTPException) as error:prepare_image(heif_sample(multiple=True),'multi.heif')
    assert error.value.status_code==415
    with pytest.raises(HTTPException) as error:prepare_image(b'x'*(MAX_INPUT+1),'too-large.heic')
    assert error.value.status_code==413


def test_real_iphone_48mp_dimensions_are_downscaled_within_storage_limit():
    raw=heif_sample(size=(7992,6000))
    assert len(raw)<=MAX_INPUT
    files,metadata=prepare_image(raw,'iphone-48mp.heic')
    width,height=metadata['width'],metadata['height']
    assert 19_000_000<width*height<=20_000_000
    assert abs(width/height-7992/6000)<.001
    assert metadata['mime_type']=='image/jpeg' and metadata['preview_width']<=1600 and metadata['preview_height']<=1600
    with Image.open(io.BytesIO(files['original'])) as image:assert image.size==(width,height)


@pytest.mark.parametrize('fmt',['JPEG','PNG','WEBP'])
def test_existing_small_rasters_keep_original_bytes_and_thumbnail_pipeline(fmt):
    out=io.BytesIO();Image.new('RGB',(100,80),(40,90,150)).save(out,format=fmt);raw=out.getvalue()
    files,metadata=prepare_image(raw,'old.'+fmt.lower())
    assert files['original']==raw and (metadata['width'],metadata['height'])==(100,80)
    with Image.open(io.BytesIO(files['thumbnail.webp'])) as thumb:assert thumb.format=='WEBP'


def test_header_over_decode_pixel_cap_is_refused_before_pixel_allocation():
    import struct,zlib
    def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    header=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',9000,9000,8,2,0,0,0))+chunk(b'IDAT',b'bad')+chunk(b'IEND',b'')
    with pytest.raises(HTTPException) as error:prepare_image(header,'huge.png')
    assert error.value.status_code==415


def test_large_existing_jpeg_uses_same_safe_downscale_path():
    stream=io.BytesIO();image=Image.new('RGB',(6000,4000),(30,80,150));image.save(stream,format='JPEG');image.close()
    files,meta=prepare_image(stream.getvalue(),'large.jpg')
    assert 19_000_000<meta['width']*meta['height']<=20_000_000
    assert files['original']!=stream.getvalue()


def test_decoder_timeout_kills_process_and_releases_capacity(monkeypatch,sample):
    import os,subprocess
    from app.services import image_conversion as module
    real_popen=subprocess.Popen;children=[]
    def slow_process(command,**kwargs):
        child=real_popen([sys.executable,'-I','-c','import time; time.sleep(60)'],**kwargs)
        communicate=child.communicate
        child.communicate=lambda *a,**kw:communicate(*a,**{**kw,'timeout':.1})
        children.append(child);return child
    monkeypatch.setattr(module.subprocess,'Popen',slow_process)
    with pytest.raises(ValueError,match='decoder time limit'):module.convert_local(sample)
    assert children[0].poll() is not None
    assert module._lock.acquire(blocking=False)
    module._lock.release()
    if os.name=='posix':
        with pytest.raises(ProcessLookupError):os.kill(children[0].pid,0)


def test_native_decoder_diagnostics_never_reach_http_error(monkeypatch,sample):
    from app.services import image_upload
    def fail(data):raise ValueError('synthetic-private-value-from-decoder')
    monkeypatch.setattr(image_upload,'convert_local',fail)
    with pytest.raises(HTTPException) as error:prepare_image(sample,'synthetic-private-filename.heic')
    assert error.value.status_code==415
    assert 'synthetic-private' not in str(error.value.detail)
