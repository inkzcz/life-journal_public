"""Synthetic real HEIF bytes through the authenticated, existing media API."""
import io
from PIL import Image
from test_archive import client,upload,make_type,create_record,connect,A
from test_api import csrf
from heif_samples import heif_sample


def test_heif_batch_uses_existing_ids_storage_references_and_recovery(client):
    ids=[]
    for name,mime,orientation in [('IMG_2147.HEIC','image/heic',1),('other.heif','image/heif',6),('wrong.dat','application/octet-stream',3)]:
        raw=heif_sample(orientation=orientation)
        response=client.post(A+'/media',headers=csrf(client),files={'file':(name,raw,mime)})
        assert response.status_code==200,response.text
        media=response.json();ids.append(media['id'])
        assert media['mime_type']=='image/jpeg' and media['filename'].endswith('.jpg')
        folder=client.app.state.settings.media_dir/'library-v1'/media['id']
        assert {p.name for p in folder.iterdir()}=={'original','preview.webp','thumbnail.webp'}
        for variant in ('original','preview','thumbnail'):
            result=client.get('/api/library-media/'+media['id']+'/'+variant)
            assert result.status_code==200
            with Image.open(io.BytesIO(result.content)) as image:
                assert image.format==('JPEG' if variant=='original' else 'WEBP')
        assert not any(p.suffix.lower() in {'.heic','.heif'} for p in folder.iterdir())
    record=create_record(client,make_type(client))
    record=connect(client,record,[{'id':ids[0]}]).json()
    refused=client.request('DELETE',A+'/media/'+ids[0],headers=csrf(client),json={'expected_revision':1})
    assert refused.status_code==409
    # Removing a current reference does not bypass retained history protection.
    assert connect(client,record).status_code==200
    assert client.request('DELETE',A+'/media/'+ids[0],headers=csrf(client),json={'expected_revision':1}).status_code==409
    unused=ids[1]
    assert client.request('DELETE',A+'/media/'+unused,headers=csrf(client),json={'expected_revision':1}).status_code==200
    assert (client.app.state.settings.media_dir/'library-v1'/unused/'original').is_file()


def test_api_does_not_trust_filename_mime_or_accept_malformed_heif(client):
    for raw in (b'not a real image',b'\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic'):
        result=client.post(A+'/media',headers=csrf(client),files={'file':('safe.heic',raw,'image/heic')})
        assert result.status_code==415
        assert 'Traceback' not in result.text and '/tmp/' not in result.text
    assert upload(client,heif_sample(),'photo.jpg').status_code==200
