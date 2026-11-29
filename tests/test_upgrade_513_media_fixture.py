"""Execute the actual upgrade media/history fixture against a disposable database.

This verifies fixture API contracts locally; it does not stand in for the real
published-image upgrade, restart, backup and independent restore Docker drill.
"""
import importlib.util
import json
from pathlib import Path
import re
import uuid

from sqlalchemy import text
from test_content import client, make_type, record_payload
from test_api import csrf, SessionLocal, engine

spec=importlib.util.spec_from_file_location('upgrade_513_fixture',Path(__file__).with_name('docker_same_schema_upgrade.py'))
drill=importlib.util.module_from_spec(spec);spec.loader.exec_module(drill)


def test_actual_upgrade_seed_preserves_current_history_trash_and_stale_media_categories(client):
    media=[]
    for number,tint in enumerate(((128,153,136),(88,121,180),(177,130,90))):
        response=client.post('/api/admin/archive/media',headers=csrf(client),files={
            'file':('synthetic-'+str(number)+'.png',drill.synthetic_png(tint),'image/png')})
        assert response.status_code==200,response.text
        media.append(response.json())
    assert len({m['id'] for m in media})==3
    type_=make_type(client)
    payload={**record_payload(type_),'body_format':2,'marker_version':2,'status':'draft'}
    def request(path,data=None,method=None):
        response=client.request(method or ('POST' if data is not None else 'GET'),path,
            headers=csrf(client) if data is not None else {},json=data)
        assert response.status_code==200,response.text
        return response.json()
    def execute_sql(query):
        if engine.dialect.name=='sqlite':
            query=re.sub(r"'([0-9a-f-]{36})'",lambda m:"'"+uuid.UUID(m[1]).hex+"'",query)
        with SessionLocal() as db:db.execute(text(query));db.commit()
    (shared,historical,current,history,trashed_record,trash,appearance,typography,stale_record,stale_media)=drill.seed_protected_media_fixture(request,execute_sql,payload,media)
    assert media[0]['id'] in shared['body']
    assert stale_media in shared['body_media_ids'] and stale_media not in shared['body']
    assert request('/api/admin/content/records/'+shared['id'])==shared
    assert media[1]['id'] in historical['body'] and media[1]['id'] not in current['body']
    assert history['snapshot']['body']==historical['body']
    assert trash['id']==trashed_record['id'] and trash['body']==shared['body']
    assert appearance['theme']=='soft' and appearance['colors']['soft']['dark']['accent']=='#508677'
    with SessionLocal() as db:
        query='SELECT count(*) FROM record_body_media WHERE record_id=:record AND media_id=:media'
        key=lambda value:uuid.UUID(value).hex if engine.dialect.name=='sqlite' else value
        assert db.scalar(text(query),{'record':key(stale_record),'media':key(stale_media)})==1
    restored=request('/api/admin/recovery/history/'+historical['id']+'/'+str(historical['revision'])+'/restore',
        {'expected_revision':current['revision'],'confirmation':'恢复为新草稿','scope':'content'})
    assert restored['body']==historical['body'] and restored['status']=='draft'
    assert request('/api/admin/blog/appearance')==appearance
    assert request('/api/blog/typography')==typography


def test_upgrade_binding_comparison_preserves_all_content_and_every_other_field():
    value={'id':str(uuid.uuid4()),'kind':'h','name':'合成住宿','fields':{'review':'原体验'},'media_ids':[str(uuid.uuid4())]}
    before='原正文\n\n:::lj-entry-v1\n'+json.dumps(value,ensure_ascii=False)+'\n:::\n尾正文'
    bound={**value,'fields':{**value['fields'],'place_id':str(uuid.uuid4())}}
    after='原正文\n\n:::lj-entry-v1\n'+json.dumps(bound,ensure_ascii=False)+'\n:::\n尾正文'
    drill.assert_only_place_bindings_added(before,after)
    import pytest
    for changed in (after.replace('尾正文','丢失正文'),after.replace('原体验','覆盖体验'),after.replace(value['media_ids'][0],str(uuid.uuid4()))):
        with pytest.raises(AssertionError):drill.assert_only_place_bindings_added(before,changed)
