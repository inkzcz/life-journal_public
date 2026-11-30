"""Unavailable resources need explicit scoped choices, never snapshot mutation."""
import copy,uuid
from sqlalchemy import select
from test_content import client,write,update_payload
from test_api import SessionLocal,csrf
from test_archive import upload
from test_history_resource_deletion_v514 import source,remove,purge,A
from app.archive_models import Place
from app.content_models import RecordRevision
from app.services.experiences import entries


def deleted_sources(c):
    media,pid,first,current=source(c)
    assert remove(c,'media',media['id'],media['revision'],allow_history=True,cleanup_stale=True).status_code==200
    trash=c.get(A+'/media-trash/'+media['id']).json()
    assert purge(c,trash,str(uuid.uuid4()),allow_history=True,cleanup_stale=True).json()['items'][0]['state']=='completed'
    p=c.get(A+'/places/'+pid).json()
    assert remove(c,'places',pid,p['revision'],allow_history=True,cleanup_stale=True).status_code==200
    return media,pid,first,current


def restore(c,first,current,resources,scope='content'):
    return c.post('/api/admin/recovery/history/'+first['id']+'/1/restore',headers=csrf(c),json={'expected_revision':current['revision'],'scope':scope,'confirmation':True,'resources':resources})


def test_skip_purged_media_and_unlink_deleted_place_keeps_experience_and_draft_save(client):
    media,pid,first,current=deleted_sources(client)
    with SessionLocal() as db:original=copy.deepcopy(db.get(RecordRevision,(first['id'],1)).snapshot)
    preview=client.get('/api/admin/recovery/history/'+first['id']+'/1').json()
    missing=preview['missing_resources']['content'];assert {(r['kind'],r['id']) for r in missing}=={('media',media['id']),('place',pid)}
    assert next(r for r in missing if r['kind']=='media')['reason']=='purged'
    denied=restore(client,first,current,[]);assert denied.status_code==409
    assert denied.json()['detail']['code']=='history-resource-resolution'
    assert client.get('/api/admin/content/records/'+current['id']).json()['revision']==current['revision']
    result=restore(client,first,current,[{'kind':r['kind'],'id':r['id'],'action':'skip'} for r in missing]);assert result.status_code==200,result.text
    restored=result.json();entry=entries(restored['body'])[0];old=entries(first['body'])[0]
    assert entry['id']==old['id'] and entry['name']==old['name'] and entry['media_ids']==[]
    assert entry['fields']['place_unlinked']=='true' and not entry['fields'].get('place_id')
    for key in ('check_in','check_out','city','address'):assert entry['fields'][key]==old['fields'][key]
    assert restored['status']=='draft' and restored['revision']==current['revision']+1
    saved=write(client,'/records/'+restored['id'],update_payload(restored,summary='合成解除后继续保存'),'put')
    assert saved.status_code==200,saved.text
    assert entries(saved.json()['body'])[0]['fields']['place_unlinked']=='true'
    audit=client.get(A+'/places/maintenance/index-preview').json()
    assert not [issue for issue in audit['issues'] if issue['record_id']==restored['id']]
    with SessionLocal() as db:
        assert db.get(RecordRevision,(first['id'],1)).snapshot==original
        assert db.get(Place,pid).deleted_at
        assert db.scalar(select(Place.id).where(Place.name==old['name'],Place.deleted_at.is_(None))) is None


def test_explicit_replacement_uses_new_identity_without_old_dates_scores_or_uuid_changes(client):
    media,pid,first,current=deleted_sources(client);other=upload(client).json()
    target=client.post(A+'/places',headers=csrf(client),json={'name':'合成替换酒店-'+uuid.uuid4().hex[:8],'category':'酒店','city':'合成乙城','address':'乙街2号'}).json()
    choices=[{'kind':'media','id':media['id'],'action':'replace','target_id':other['id']},{'kind':'place','id':pid,'action':'replace','target_id':target['id']}]
    response=restore(client,first,current,choices,'full');assert response.status_code==200,response.text
    restored=response.json();entry=entries(restored['body'])[0];old=entries(first['body'])[0]
    assert entry['id']==old['id'] and entry['media_ids']==[other['id']] and entry['name']==target['name']
    assert entry['fields']['place_id']==target['id'] and entry['fields']['city']==target['city']
    assert entry['fields']['check_in']==old['fields']['check_in'] and entry['fields']['check_out']==old['fields']['check_out']
    assert not entry['fields'].get('place_unlinked')
    assert write(client,'/records/'+restored['id'],update_payload(restored),'put').status_code==200


def test_incomplete_or_unavailable_choice_rolls_back_entire_restore(client):
    media,pid,first,current=deleted_sources(client)
    for choices in ([{'kind':'media','id':media['id'],'action':'skip'}],
                    [{'kind':'media','id':media['id'],'action':'replace','target_id':media['id']},{'kind':'place','id':pid,'action':'skip'}]):
        result=restore(client,first,current,choices);assert result.status_code==409,result.text
        after=client.get('/api/admin/content/records/'+current['id']).json()
        assert after['revision']==current['revision'] and after['body']==current['body']


import pytest
@pytest.mark.parametrize('kind',['h','f'])
def test_legacy_mark_explicit_unlink_preserves_readable_source_without_recreating_place(client,kind):
    from test_content import make_type,record_payload
    name='合成旧标记-'+uuid.uuid4().hex[:8]
    created=write(client,'/records',{**record_payload(make_type(client)),'body_format':1,'marker_version':1,'body':'- @'+kind+' '+name+'\n  合成原体验文字'})
    assert created.status_code==200,created.text
    first=created.json()
    with SessionLocal() as db:
        snapshot=copy.deepcopy(db.get(RecordRevision,(first['id'],1)).snapshot)
        pid=snapshot['marked_places'][0]['place_id']
    changed=write(client,'/records/'+first['id'],update_payload(first,body='合成当前普通正文'),'put');assert changed.status_code==200,changed.text
    current=changed.json();p=client.get(A+'/places/'+pid).json()
    deleted=remove(client,'places',pid,p['revision'],allow_history=True,cleanup_stale=True);assert deleted.status_code==200,deleted.text
    response=restore(client,first,current,[{'kind':'place','id':pid,'action':'skip'}]);assert response.status_code==200,response.text
    restored=response.json();assert name in restored['body'] and '合成原体验文字' in restored['body'] and '{#place:none}' in restored['body']
    saved=write(client,'/records/'+restored['id'],update_payload(restored),'put');assert saved.status_code==200,saved.text
    audit=client.get(A+'/places/maintenance/index-preview').json()
    assert not [issue for issue in audit['issues'] if issue['record_id']==restored['id']]
    with SessionLocal() as db:
        assert db.get(RecordRevision,(first['id'],1)).snapshot==snapshot
        assert db.scalar(select(Place.id).where(Place.name==name,Place.deleted_at.is_(None))) is None
