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


def test_real_heif_is_shared_by_body_and_all_seven_card_kinds_without_duplicate_storage(client):
    import uuid
    from app.services.experiences import serialize,entries
    from test_content import write,update_payload
    media=upload(client,heif_sample(orientation=6),'synthetic-seven.HEIC').json()
    cards=[{'id':str(uuid.uuid4()),'kind':kind,'name':'合成HEIF-'+kind+'-'+uuid.uuid4().hex[:8],'fields':{'image_display':'hidden','city':'合成城市','address':'合成街1号'},'media_ids':[media['id']]} for kind in ['l','f','m','s','g','t','h']]
    cards[5]['fields'].update(transport_type='高铁／动车',departure='合成甲城',destination='合成乙城',departure_at='2026-11-29T10:00:00+08:00',arrival_at='2026-11-29T12:00:00+08:00',departure_zone='Asia/Shanghai',arrival_zone='Asia/Shanghai')
    body=':::lj-media-v1\n'+__import__('json').dumps({'id':media['id'],'alt':'合成正文HEIF'})+'\n:::\n\n'+'\n\n'.join(serialize(c) for c in cards)
    record=create_record(client,make_type(client),body_format=2,marker_version=2,body=body)
    current=entries(record['body']);assert len(current)==7
    assert [c['id'] for c in current]==[c['id'] for c in cards]
    assert all(c['media_ids']==[media['id']] and c['fields']['image_display']=='hidden' for c in current)
    assert media['mime_type']=='image/jpeg'
    files=list((client.app.state.settings.media_dir/'library-v1'/media['id']).iterdir())
    assert sorted(p.name for p in files)==['original','preview.webp','thumbnail.webp']
    assert client.request('DELETE',A+'/media/'+media['id'],headers=csrf(client),json={'expected_revision':media['revision']}).status_code==409
    result=write(client,'/records/'+record['id'],update_payload(record,body='当前正文已经移除所有图片及卡片'),'put');assert result.status_code==200,result.text
    # Historical references remain real protection unless the new lifecycle's
    # explicit history-only consent and recovery handling are invoked.
    assert client.request('DELETE',A+'/media/'+media['id'],headers=csrf(client),json={'expected_revision':media['revision']}).status_code==409
