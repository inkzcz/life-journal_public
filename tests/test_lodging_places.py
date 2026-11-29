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


def test_stay_trash_history_restore_and_rating_scales_preserve_current_statistics(client):
    value=card(city='甲城',address='合成街8号',check_in='2026-01-01',check_out='2026-01-03',rating='4',rating_scale='5')
    record=create(client,[value]).json();first=entries(record['body'])[0];pid=first['fields']['place_id']
    later=copy.deepcopy(first);later['fields'].update(check_in='2026-02-01',check_out='2026-02-05',rating='8',rating_scale='10')
    updated=write(client,'/records/'+record['id'],update_payload(record,body=serialize(later)),'put').json()
    history=details(client,pid)['experience_history'];assert history['stay_count']==1 and history['total_nights']==4 and history['rating_groups']==[{'scale':'10','count':1,'average':'8.00'}]
    restored=client.post('/api/admin/recovery/history/'+record['id']+'/1/restore',headers=csrf(client),json={'expected_revision':updated['revision'],'scope':'content','confirmation':'恢复为新草稿'})
    assert restored.status_code==200,restored.text
    assert entries(restored.json()['body'])[0]['id']==first['id']
    history=details(client,pid)['experience_history'];assert history['stay_count']==1 and history['total_nights']==2 and history['rating_groups']==[{'scale':'5','count':1,'average':'4.00'}]
    current=restored.json();assert write(client,'/records/'+current['id'],{'expected_revision':current['revision']},'delete').status_code==200
    assert details(client,pid)['experience_history']['stay_count']==0
    trash=client.get('/api/admin/recovery/trash/'+current['id']).json()
    response=client.post('/api/admin/recovery/trash/restore',headers=csrf(client),json={'items':[{'id':current['id'],'expected_revision':trash['revision']}],'confirmation':'恢复'})
    assert response.status_code==200 and response.json()['items'][0]['state']=='restored'
    assert details(client,pid)['experience_history']['stay_count']==1
    another=copy.deepcopy(first);another['id']=str(uuid.uuid4());another['fields'].update(rating='8',rating_scale='10')
    assert create(client,[another]).status_code==200
    groups=details(client,pid)['experience_history']['rating_groups']
    assert len(groups)==2 and {x['scale']:x['count'] for x in groups}=={'5':1,'10':1}


def test_heif_upload_is_shared_by_lodging_hidden_images_and_retains_history_protection(client):
    from heif_samples import heif_sample
    response=client.post(A+'/media',headers=csrf(client),files={'file':('IMG_2147.HEIC',heif_sample(),'image/heic')})
    assert response.status_code==200,response.text
    photo=response.json();assert photo['mime_type']=='image/jpeg'
    value=card(image_display='hidden');value['media_ids']=[photo['id']]
    saved=create(client,[value]);assert saved.status_code==200,saved.text
    record=saved.json();assert entries(record['body'])[0]['media_ids']==[photo['id']]
    assert client.request('DELETE',A+'/media/'+photo['id'],headers=csrf(client),json={'expected_revision':1}).status_code==409
    assert client.get('/api/library-media/'+photo['id']+'/original').content.startswith(b'\xff\xd8')
    removed=write(client,'/records/'+record['id'],update_payload(record,body='保留旧媒体历史'),'put');assert removed.status_code==200
    assert client.request('DELETE',A+'/media/'+photo['id'],headers=csrf(client),json={'expected_revision':1}).status_code==409


def test_inactive_and_deleted_place_identities_are_never_automatically_revived(client):
    value=card(city='甲城',address='合成街9号')
    place=client.post(A+'/places',headers=csrf(client),json={'name':value['name'],'city':'甲城','address':'合成街9号','category':'酒店','active':False}).json()
    assert create(client,[value]).status_code==422
    explicit=copy.deepcopy(value);explicit['fields']['place_id']=place['id']
    assert create(client,[explicit]).status_code==422
    name='已删除合成酒店-'+uuid.uuid4().hex[:10]
    fresh=client.post(A+'/places',headers=csrf(client),json={'name':name,'city':'乙城','category':'酒店'}).json()
    from app.services.places import audit
    with SessionLocal() as db:audit(db);db.commit()
    removed=client.request('DELETE',A+'/places/'+fresh['id'],headers=csrf(client),json={'expected_revision':fresh['revision']});assert removed.status_code==200,removed.text
    deleted=card(city='乙城');deleted['name']=name
    assert create(client,[deleted]).status_code==422
    with SessionLocal() as db:assert db.get(Place,fresh['id']) is None and db.scalar(select(func.count()).select_from(Place).where(Place.name==name))==0


def test_pending_explicit_new_choice_is_idempotent_when_autosave_keeps_newer_local_body(client):
    value=card(city='甲城',address='合成街10号',place_resolution='new',place_request_id=str(uuid.uuid4()))
    created=create(client,[value]);assert created.status_code==200,created.text
    record=created.json();pid=entries(record['body'])[0]['fields']['place_id']
    # The user typed while a save was in flight: keep local content and update
    # only server revision, then send the still-pending original choice again.
    value['fields']['review']='保留请求期间的新输入'
    repeated=write(client,'/records/'+record['id'],update_payload(record,body=serialize(value)),'put')
    assert repeated.status_code==200,repeated.text
    assert entries(repeated.json()['body'])[0]['fields']['place_id']==pid
    with SessionLocal() as db:assert db.scalar(select(func.count()).select_from(Place).where(Place.name==value['name']))==1
    value['fields']['place_request_id']=str(uuid.uuid4())
    intentional=write(client,'/records/'+record['id'],update_payload(repeated.json(),body=serialize(value)),'put')
    assert intentional.status_code==200,intentional.text
    assert entries(intentional.json()['body'])[0]['fields']['place_id']!=pid


def test_copying_two_unsaved_cards_with_one_explicit_choice_reuses_place_but_not_card_identity(client):
    value=card(city='甲城',address='合成街11号',place_resolution='new',place_request_id=str(uuid.uuid4()))
    other=copy.deepcopy(value);other['id']=str(uuid.uuid4())
    response=create(client,[value,other]);assert response.status_code==200,response.text
    first,second=entries(response.json()['body'])
    assert first['id']!=second['id'] and first['fields']['place_id']==second['fields']['place_id']
