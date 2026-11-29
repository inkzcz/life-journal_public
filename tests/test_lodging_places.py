"""Seventh source card and transactional shared identities, synthetic data only."""
import copy
import uuid
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select,func
from test_content import client,make_type,record_payload,update_payload,write
from test_api import SessionLocal,csrf,engine,login,reset_limiter
from app.services.experiences import entries,serialize
from app.archive_models import Place
from app.content_models import ContentRecord
A='/api/admin/archive'


def card(kind='h',**fields):
    return {'id':str(uuid.uuid4()),'kind':kind,'name':'合成住宿-'+uuid.uuid4().hex[:10],'fields':fields,'media_ids':[]}


def create(client,values,type_=None,**extra):
    return write(client,'/records',{**record_payload(type_ or make_type(client)),'body_format':2,'marker_version':2,'body':'\n\n'.join(serialize(v) for v in values),**extra})


def details(client,pid):return client.get(A+'/places/'+pid).json()


@pytest.mark.parametrize('kind',['l','f','h'])
def test_three_kinds_create_identity_only_when_article_commits_and_repeat_reuses_it(client,kind):
    value=card(kind,city='合成城市',address='合成街1号')
    response=create(client,[value]);assert response.status_code==200,response.text
    record=response.json();bound=entries(record['body'])[0];pid=bound['fields']['place_id']
    assert details(client,pid)['name']==value['name']
    # Old clients may resend their original source without the new binding. UUID
    # plus unchanged identity facts still proves the prior explicit card identity.
    second=write(client,'/records/'+record['id'],update_payload(record,body=serialize(value)),'put')
    assert second.status_code==200,second.text
    assert entries(second.json()['body'])[0]['fields']['place_id']==pid
    with SessionLocal() as db:assert db.scalar(select(func.count()).select_from(Place).where(Place.name==value['name']))==1
    if kind=='f':
        items=client.get('/api/food',params={'q':value['name']}).json()['items']
        assert len(items)==1 and items[0]['place']['id']==pid


@pytest.mark.parametrize('start,end,expected',[('2026-12-30','2027-01-02',3),('2026-03-07','2026-03-10',3),('2028-02-28','2028-03-01',2),('2026-01-01','2026-01-01',0),('2026-01-01','',None)])
def test_stay_nights_are_natural_dates_and_missing_dates_optional(client,start,end,expected):
    value=card(check_in=start,check_out=end,room_type='合成双床房',rating='4',rating_scale='5',review='合成多行体验\n第二行')
    response=create(client,[value]);assert response.status_code==200,response.text
    bound=entries(response.json()['body'])[0];history=details(client,bound['fields']['place_id'])['experience_history']
    assert history['stay_count']==1 and history['stays'][0]['nights']==expected
    assert history['total_nights']==(expected or 0)
    assert history['rating_groups']==[{'scale':'5','count':1,'average':'4.00'}]


def test_invalid_dates_roll_back_places_and_article_as_one_transaction(client):
    first=card(city='合成城市');bad=card(check_in='2026-01-02',check_out='2026-01-01')
    with SessionLocal() as db:before=(db.scalar(select(func.count()).select_from(Place)),db.scalar(select(func.count()).select_from(ContentRecord)))
    response=create(client,[first,bad]);assert response.status_code==422
    with SessionLocal() as db:assert (db.scalar(select(func.count()).select_from(Place)),db.scalar(select(func.count()).select_from(ContentRecord)))==before


def test_city_address_conflicts_and_name_only_never_silently_merge(client):
    one=card(city='甲城',address='甲街1号');first=create(client,[one]).json();pid=entries(first['body'])[0]['fields']['place_id']
    same=copy.deepcopy(one);same['id']=str(uuid.uuid4())
    assert entries(create(client,[same]).json()['body'])[0]['fields']['place_id']==pid
    other=copy.deepcopy(same);other['id']=str(uuid.uuid4());other['fields']={'city':'乙城','address':'乙街2号'}
    assert entries(create(client,[other]).json()['body'])[0]['fields']['place_id']!=pid
    for fields in ({},{'city':'甲城','address':'甲街9号'}):
        ambiguous=copy.deepcopy(one);ambiguous.update(id=str(uuid.uuid4()),fields=fields)
        response=create(client,[ambiguous]);assert response.status_code==422
        assert response.json()['detail']['code']=='card-place-identity'
    explicit=copy.deepcopy(one);explicit.update(id=str(uuid.uuid4()),fields={'city':'甲城','address':'甲街9号','place_resolution':'new'})
    assert entries(create(client,[explicit]).json()['body'])[0]['fields']['place_id']!=pid


def test_editing_one_stay_does_not_rename_shared_place_or_other_experience(client):
    value=card(city='甲城',address='甲街1号',check_in='2026-01-01',check_out='2026-01-03')
    one=create(client,[value]).json();bound=entries(one['body'])[0];pid=bound['fields']['place_id'];original_place=details(client,pid)
    duplicate=copy.deepcopy(bound);duplicate['id']=str(uuid.uuid4());duplicate['fields'].update(check_in='2026-02-01',check_out='2026-02-05',rating='8',rating_scale='10')
    two=create(client,[duplicate]).json()
    edited=copy.deepcopy(bound);edited['name']='改名但未确认'
    response=write(client,'/records/'+one['id'],update_payload(one,body=serialize(edited)),'put');assert response.status_code==422
    assert details(client,pid)['name']==original_place['name']
    assert client.get('/api/admin/content/records/'+two['id']).json()['body']==two['body']
    history=details(client,pid)['experience_history'];assert history['stay_count']==2 and history['total_nights']==6
    removed=write(client,'/records/'+one['id'],update_payload(one,body='保留普通正文'),'put');assert removed.status_code==200
    history=details(client,pid)['experience_history'];assert history['stay_count']==1 and history['total_nights']==4
    assert client.request('DELETE',A+'/places/'+pid,headers=csrf(client),json={'expected_revision':1}).status_code==409


def test_legacy_markdown_lodging_marker_is_not_replaced_by_structured_card(client):
    source='## 合成旧旅行\n\n@h 历史住宿-'+uuid.uuid4().hex[:10]
    response=write(client,'/records',{**record_payload(make_type(client)),'body_format':2,'marker_version':1,'body':source})
    assert response.status_code==200,response.text
    record=response.json();assert record['body']==source and entries(record['body'])==[]
    assert len(record['marked_places'])==1


def test_failed_save_after_an_earlier_resolved_card_does_not_leave_orphan_place(client):
    known=card(city='甲城',address='甲街1号');create(client,[known])
    new=card(city='乙城');ambiguous=copy.deepcopy(known);ambiguous['id']=str(uuid.uuid4());ambiguous['fields']={}
    response=create(client,[new,ambiguous]);assert response.status_code==422
    with SessionLocal() as db:assert db.scalar(select(func.count()).select_from(Place).where(Place.name==new['name']))==0


def test_concurrent_article_saves_reuse_one_fully_identified_place(client):
    if engine.dialect.name!='postgresql':pytest.skip('PostgreSQL advisory-lock concurrency requires disposable PG17')
    value=card(city='并发合成城市',address='合成门店1号');type_=make_type(client)
    def action(number):
        with TestClient(client.app,base_url='https://testserver') as c:
            login(c);copy_=copy.deepcopy(value);copy_['id']=str(uuid.uuid4())
            result=create(c,[copy_],type_);assert result.status_code==200,result.text
            return entries(result.json()['body'])[0]['fields']['place_id']
    with ThreadPoolExecutor(max_workers=2) as pool:ids=list(pool.map(action,range(2)))
    assert ids[0]==ids[1]
    with SessionLocal() as db:assert db.scalar(select(func.count()).select_from(Place).where(Place.name==value['name']))==1


def test_generic_place_and_meal_share_the_same_strong_identity_without_duplicating_entity(client):
    location=card('l',city='甲城',address='合成街2号');record=create(client,[location]).json()
    pid=entries(record['body'])[0]['fields']['place_id']
    meal=copy.deepcopy(location);meal.update(id=str(uuid.uuid4()),kind='f')
    saved=create(client,[meal]);assert saved.status_code==200,saved.text
    assert entries(saved.json()['body'])[0]['fields']['place_id']==pid
    history=details(client,pid)['experience_history']
    assert len(history['visits'])==len(history['meals'])==1


def test_derived_index_rebuild_does_not_bind_or_rewrite_old_unbound_card_source(client):
    from app.services import marked_places
    value=card('h',city='合成城市');type_=make_type(client)
    # Simulate only the historical source state, not a production DB mutation.
    record=write(client,'/records',{**record_payload(type_),'body_format':2,'body':'旧正文'}).json()
    source=serialize(value)
    with SessionLocal() as db:
        current=db.get(ContentRecord,record['id']);current.body=source;db.commit()
    with SessionLocal() as db:
        current=db.get(ContentRecord,record['id']);marked_places.sync(db,current,resolve_cards=False);db.commit()
        assert current.body==source
        assert db.scalar(select(func.count()).select_from(Place).where(Place.name==value['name']))==0
