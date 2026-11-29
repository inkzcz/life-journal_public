"""Separate branch identity; no brand table, old-name parsing or shared edits."""
import copy,uuid
import pytest
from test_content import client,update_payload,write
from test_lodging_places import card,create,details
from test_api import csrf,SessionLocal
from app.services.experiences import entries,serialize
from app.archive_models import Place
A='/api/admin/archive/places'


def test_place_branch_is_nullable_searchable_and_old_clients_cannot_erase_it(client):
    name='合成品牌（旧名称保留）-'+uuid.uuid4().hex[:8]
    response=client.post(A,headers=csrf(client),json={'name':name,'branch_name':'  合成东门店  '});assert response.status_code==200,response.text
    place=response.json();assert place['name']==name and place['branch_name']=='合成东门店'
    assert place['id'] in [p['id'] for p in client.get(A,params={'q':'合成东门店'}).json()['items']]
    payload={'name':name,'expected_revision':place['revision']}
    edited=client.put(A+'/'+place['id'],headers=csrf(client),json=payload);assert edited.status_code==200,edited.text
    assert edited.json()['branch_name']=='合成东门店'
    cleared=client.put(A+'/'+place['id'],headers=csrf(client),json={**payload,'expected_revision':edited.json()['revision'],'branch_name':'   '});assert cleared.status_code==200 and cleared.json()['branch_name'] is None
    assert client.post(A,headers=csrf(client),json={'name':'合成过长分店','branch_name':'长'*201}).status_code==422


@pytest.mark.parametrize('kind',['l','f','h'])
def test_branch_cards_reuse_exact_branch_and_never_merge_other_branches(client,kind):
    value=card(kind,branch_name='东门店',city='合成城',address='合成东街1号')
    first=create(client,[value]);assert first.status_code==200,first.text
    record=first.json();pid=entries(record['body'])[0]['fields']['place_id']
    assert details(client,pid)['branch_name']=='东门店'
    same=copy.deepcopy(value);same['id']=str(uuid.uuid4())
    assert entries(create(client,[same]).json()['body'])[0]['fields']['place_id']==pid
    other=copy.deepcopy(same);other['id']=str(uuid.uuid4());other['fields'].update(branch_name='西门店',address='合成西街2号')
    second=create(client,[other]);assert second.status_code==200,second.text
    assert entries(second.json()['body'])[0]['fields']['place_id']!=pid
    before=details(client,pid)
    bound=entries(record['body'])[0];bound['fields']['branch_name']='未经确认的新分店'
    rejected=write(client,'/records/'+record['id'],update_payload(record,body=serialize(bound)),'put');assert rejected.status_code==422
    assert rejected.json()['detail']['changed_fields'][0]['field']=='branch_name'
    assert details(client,pid)==before


def test_old_bound_card_does_not_gain_or_lose_branch_when_shared_metadata_changes(client):
    value=card(city='合成城',address='合成街1号');record=create(client,[value]).json();bound=entries(record['body'])[0];pid=bound['fields']['place_id']
    with SessionLocal() as db:db.get(Place,pid).branch_name='管理员明确补充分店';db.commit()
    bound['fields']['review']='只更新本次体验'
    changed=write(client,'/records/'+record['id'],update_payload(record,body=serialize(bound)),'put');assert changed.status_code==200,changed.text
    assert 'branch_name' not in entries(changed.json()['body'])[0]['fields']
    assert details(client,pid)['branch_name']=='管理员明确补充分店'
    listing=client.get('/api/experiences',params={'kind':'h','search':value['name']}).json()
    shown=next(item for item in listing['items'] if item['record_id']==record['id'])
    assert shown['place']['branch_name']=='管理员明确补充分店'
    assert 'branch_name' not in shown['fields']


def test_removing_explicit_branch_requires_reselection_and_preserves_draft(client):
    value=card(branch_name='明确分店',city='合成城');record=create(client,[value]).json();bound=entries(record['body'])[0]
    bound['fields'].pop('branch_name')
    response=write(client,'/records/'+record['id'],update_payload(record,body=serialize(bound)),'put');assert response.status_code==422
    assert client.get('/api/admin/content/records/'+record['id']).json()['body']==record['body']
