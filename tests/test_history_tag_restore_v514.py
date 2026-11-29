"""Deleted tags need explicit recovery choices; old snapshots stay unchanged."""
import copy,uuid
import pytest
from test_content import client,make_type,record_payload,update_payload,write
from test_api import csrf,SessionLocal
from app.content_models import RecordRevision
from app.tag_models import Tag

@pytest.mark.parametrize('action',['skip','replace'])
def test_history_tag_choice_preserves_deleted_identity_and_original_snapshot(client,action):
    def tag(name):
        response=client.post('/api/admin/tags',headers=csrf(client),json={'name':name});assert response.status_code==200,response.text;return response.json()
    old=tag('合成已删除-'+uuid.uuid4().hex[:6]);target=tag('合成替换-'+uuid.uuid4().hex[:6])
    created=write(client,'/records',record_payload(make_type(client),tag_ids=[old['id']])).json()
    current=write(client,'/records/'+created['id'],update_payload(created,tag_ids=[]),'put').json()
    assert client.delete('/api/admin/tags/'+old['id'],headers=csrf(client)).status_code==409
    state=client.get('/api/admin/resources/tag/'+old['id']).json();assert state['usage_counts']['history']==1
    endpoint='/api/admin/resources/tag/'+old['id']+'/delete'
    assert client.post(endpoint,headers=csrf(client),json={'expected_digest':state['digest'],'confirmation':True}).status_code==409
    deleted=client.post(endpoint,headers=csrf(client),json={'expected_digest':state['digest'],'confirmation':True,'allow_history':True});assert deleted.status_code==200,deleted.text
    with SessionLocal() as db:snapshot=copy.deepcopy(db.get(RecordRevision,(created['id'],1)).snapshot)
    endpoint='/api/admin/recovery/history/'+created['id']+'/1'
    preview=client.get(endpoint).json();assert preview['missing_resources']['content'][0]['kind']=='tag'
    payload={'expected_revision':current['revision'],'scope':'content','confirmation':True}
    assert client.post(endpoint+'/restore',headers=csrf(client),json=payload).status_code==409
    choice={'kind':'tag','id':old['id'],'action':action,**({'target_id':target['id']} if action=='replace' else {})}
    response=client.post(endpoint+'/restore',headers=csrf(client),json={**payload,'resources':[choice]});assert response.status_code==200,response.text
    restored=response.json();assert restored['tag_ids']==([target['id']] if action=='replace' else [])
    assert restored['body']==created['body'] and restored['status']=='draft'
    with SessionLocal() as db:
        assert db.get(Tag,old['id']).deleted_at
        assert db.get(RecordRevision,(created['id'],1)).snapshot==snapshot
