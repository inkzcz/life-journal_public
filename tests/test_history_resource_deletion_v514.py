"""Only synthetic history; explicit consent never bypasses live/FK/file guards."""
import copy,uuid
from sqlalchemy import select,text
from test_content import client,make_type,record_payload,write,update_payload
from test_archive import upload
from test_api import SessionLocal,csrf,engine
from app.archive_models import MediaAsset,MediaPurgeOperation,Place
from app.content_models import RecordRevision
from app.services.experiences import serialize,entries
from app.services.media_recovery import validate_backup_media
A='/api/admin/archive'


def source(c):
    media=upload(c).json();entry={'id':str(uuid.uuid4()),'kind':'h','name':'合成历史住宿-'+uuid.uuid4().hex[:8],'fields':{'city':'合成城市','address':'合成街1号','check_in':'2026-12-30','check_out':'2027-01-02'},'media_ids':[media['id']]}
    result=write(c,'/records',{**record_payload(make_type(c)),'body_format':2,'marker_version':2,'body':serialize(entry)})
    assert result.status_code==200,result.text
    first=result.json();pid=entries(first['body'])[0]['fields']['place_id']
    updated=write(c,'/records/'+first['id'],update_payload(first,body='合成当前正文，历史仍保留'),'put')
    assert updated.status_code==200,updated.text
    return media,pid,first,updated.json()


def remove(c,kind,identity,revision,**flags):
    return c.request('DELETE',A+'/'+kind+'/'+identity,headers=csrf(c),json={'expected_revision':revision,**flags})


def purge(c,media,key,**flags):
    return c.post(A+'/media-trash/actions',headers=csrf(c),json={'action':'purge','request_key':key,'confirmation':True,'confirm_count':1,'items':[{'id':media['id'],'expected_revision':media['revision']}],**flags})


def test_explicit_history_media_purge_retains_only_identity_and_preserves_snapshots(client):
    media,pid,first,current=source(client)
    with SessionLocal() as db:before=copy.deepcopy(db.get(RecordRevision,(first['id'],1)).snapshot)
    assert remove(client,'media',media['id'],media['revision']).status_code==409
    approved=remove(client,'media',media['id'],media['revision'],allow_history=True,cleanup_stale=True);assert approved.status_code==200,approved.text
    trashed=client.get(A+'/media-trash/'+media['id']).json()
    denied=purge(client,trashed,str(uuid.uuid4())).json()['items'][0];assert denied['state']=='blocked'
    key=str(uuid.uuid4());result=purge(client,trashed,key,allow_history=True,cleanup_stale=True).json()['items'][0]
    assert result['state']=='completed',result
    assert purge(client,trashed,key,allow_history=True,cleanup_stale=True).json()['items'][0]['state']=='completed'
    root=client.app.state.settings.media_dir
    assert not (root/'library-v1'/media['id']).exists()
    assert client.get('/api/library-media/'+media['id']+'/original').status_code==404
    with SessionLocal() as db:
        retained=db.get(MediaAsset,media['id']);assert retained and retained.purged_at and retained.deleted_at
        assert db.get(RecordRevision,(first['id'],1)).snapshot==before
        operations=list(db.scalars(select(MediaPurgeOperation).where(MediaPurgeOperation.media_id==media['id'])))
        assert len(operations)==1 and operations[0].allow_history and operations[0].state=='completed'
        validate_backup_media(db,root)
        if engine.dialect.name=='sqlite':assert db.scalar(text('PRAGMA foreign_keys'))==1
    assert client.get('/api/admin/content/records/'+first['id']).json()['body']==current['body']
    restore=client.post(A+'/media-trash/actions',headers=csrf(client),json={'action':'restore','request_key':str(uuid.uuid4()),'confirmation':True,'confirm_count':1,'items':[{'id':media['id'],'expected_revision':retained.revision}]})
    item=restore.json()['items'][0];assert item['state']=='blocked' and '永久删除' in item['reason']


def test_history_place_deletion_keeps_uuid_without_reviving_or_modifying_history(client):
    media,pid,first,current=source(client);place=client.get(A+'/places/'+pid).json()
    with SessionLocal() as db:before=copy.deepcopy(db.get(RecordRevision,(first['id'],1)).snapshot)
    assert remove(client,'places',pid,place['revision']).status_code==409
    result=remove(client,'places',pid,place['revision'],allow_history=True,cleanup_stale=True)
    assert result.status_code==200,result.text
    assert result.json()['historical_identity_retained'] is True
    assert remove(client,'places',pid,place['revision'],allow_history=True).json()['state']=='already_deleted'
    assert client.get(A+'/places/'+pid).status_code==404
    assert all(p['id']!=pid for p in client.get(A+'/places?q='+place['name']).json()['items'])
    with SessionLocal() as db:
        row=db.get(Place,pid);assert row and row.deleted_at and not row.active
        assert db.get(RecordRevision,(first['id'],1)).snapshot==before
    value=entries(first['body'])[0]
    denied=write(client,'/records/'+current['id'],update_payload(current,body=serialize(value)),'put')
    assert denied.status_code==422 and '复活' in denied.text
    assert client.get('/api/admin/content/records/'+current['id']).json()['body']==current['body']


def test_explicit_history_flags_never_override_live_references_or_revision(client):
    media=upload(client).json();body=':::lj-media-v1\n'+__import__('json').dumps({'id':media['id']})+'\n:::'
    result=write(client,'/records',{**record_payload(make_type(client)),'body_format':2,'body':body});assert result.status_code==200,result.text
    root=client.app.state.settings.media_dir/'library-v1'/media['id'];before={p.name:p.read_bytes() for p in root.iterdir()}
    assert remove(client,'media',media['id'],media['revision'],allow_history=True,cleanup_stale=True).status_code==409
    assert remove(client,'media',media['id'],media['revision']+1,allow_history=True,cleanup_stale=True).status_code==409
    assert remove(client,'media',media['id'],media['revision'],allow_history='true').status_code==422
    assert client.post(A+'/media-trash/actions',headers=csrf(client),json={'action':'restore','request_key':str(uuid.uuid4()),'confirmation':True,'confirm_count':1,'allow_history':True,'items':[{'id':media['id'],'expected_revision':media['revision']}]}).status_code==422
    assert {p.name:p.read_bytes() for p in root.iterdir()}==before
    with SessionLocal() as db:assert db.get(MediaAsset,media['id']).deleted_at is None


import pytest
@pytest.mark.parametrize('stage',['after_rename','after_unlink'])
def test_history_purge_failure_is_durable_and_resumable_without_erasing_revisions(client,monkeypatch,stage):
    from app.services import media_recovery
    media,pid,first,current=source(client)
    with SessionLocal() as db:snapshot=copy.deepcopy(db.get(RecordRevision,(first['id'],1)).snapshot)
    assert remove(client,'media',media['id'],media['revision'],allow_history=True,cleanup_stale=True).status_code==200
    trash=client.get(A+'/media-trash/'+media['id']).json();key=str(uuid.uuid4())
    def fail(at):
        if at==stage:raise OSError('synthetic scoped filesystem interruption')
    with monkeypatch.context() as patch:
        patch.setattr(media_recovery,'checkpoint',fail)
        item=purge(client,trash,key,allow_history=True,cleanup_stale=True).json()['items'][0]
        assert item['state'] in ('prepared','db_committed') and item['state']!='completed'
    with SessionLocal() as db:
        validate_backup_media(db,client.app.state.settings.media_dir)
        op=db.get(MediaPurgeOperation,item['operation_id']);assert op.allow_history
        assert db.get(RecordRevision,(first['id'],1)).snapshot==snapshot
    resumed=client.post(A+'/media-purge-operations/'+item['operation_id'],headers=csrf(client),json={'action':'retry','confirmation':True})
    assert resumed.status_code==200 and resumed.json()['state']=='completed',resumed.text
    assert not (client.app.state.settings.media_dir/'library-v1'/media['id']).exists()
    mismatched=purge(client,trash,key,allow_history=False).json()['items'][0]
    assert mismatched['state']=='blocked',mismatched
    with SessionLocal() as db:
        assert db.get(RecordRevision,(first['id'],1)).snapshot==snapshot
        validate_backup_media(db,client.app.state.settings.media_dir)


def test_new_live_reference_between_purge_commits_blocks_even_with_history_consent(client,monkeypatch):
    from app.services import media_recovery
    from app.archive_models import RecordMedia
    media,pid,first,current=source(client)
    assert remove(client,'media',media['id'],media['revision'],allow_history=True,cleanup_stale=True).status_code==200
    trash=client.get(A+'/media-trash/'+media['id']).json()
    def inject(stage):
        if stage=='isolated':
            # Simulate an independent legacy writer; normal APIs already reject
            # attaching trashed media. The final transaction must still recheck.
            with SessionLocal() as db:
                db.add(RecordMedia(record_id=current['id'],media_id=media['id'],cover=False,caption='',position=0));db.commit()
    try:
        with monkeypatch.context() as patch:
            patch.setattr(media_recovery,'checkpoint',inject)
            result=purge(client,trash,str(uuid.uuid4()),allow_history=True,cleanup_stale=True).json()['items'][0]
        assert result['state']=='isolated',result
        assert any(r['category']=='current' for r in result['reason']['references'])
    finally:
        with SessionLocal() as db:
            row=db.get(RecordMedia,(current['id'],media['id']))
            if row:db.delete(row);db.commit()
    resumed=client.post(A+'/media-purge-operations/'+result['operation_id'],headers=csrf(client),json={'action':'retry','confirmation':True})
    assert resumed.status_code==200 and resumed.json()['state']=='completed'


def test_purged_history_identity_does_not_keep_unnecessary_folder_or_private_metadata(client):
    from app.archive_models import MediaFolder
    media,pid,first,current=source(client);folder_id=str(uuid.uuid4())
    with SessionLocal() as db:
        db.add(MediaFolder(id=folder_id,name='合成可回收空目录',normalized_name='合成可回收空目录'));db.flush()
        row=db.get(MediaAsset,media['id']);row.folder_id=folder_id;row.category='合成类别';row.title='合成标题';row.description='合成说明';row.alt='合成替代文本';db.commit()
        before=copy.deepcopy(db.get(RecordRevision,(first['id'],1)).snapshot)
    assert remove(client,'media',media['id'],media['revision'],allow_history=True,cleanup_stale=True).status_code==200
    trashed=client.get(A+'/media-trash/'+media['id']).json();result=purge(client,trashed,str(uuid.uuid4()),allow_history=True,cleanup_stale=True).json()['items'][0]
    assert result['state']=='completed'
    with SessionLocal() as db:
        row=db.get(MediaAsset,media['id']);assert row and row.folder_id is None
        assert row.category==row.title==row.description==row.alt=='' and row.captured_on is None
        assert row.filename=='已永久删除的历史图片'
        assert db.get(RecordRevision,(first['id'],1)).snapshot==before
    info=client.get('/api/admin/resources/folder/'+folder_id).json();assert info['actions']['delete'] and not info['references']
