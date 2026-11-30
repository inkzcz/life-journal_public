"""Full-dataset grouping is presentation only and keeps each source experience."""
import copy,uuid
from test_content import client
from test_lodging_places import card,create
from test_api import SessionLocal
from app.content_models import ContentRecord
from app.services.place_aggregation import summarize,group_key


def test_grouping_scales_and_unknown_identity_are_never_guessed():
    place={'id':str(uuid.uuid4()),'name':'  Ａ品牌  ','branch_name':'合成店','city':'合成城','category':'酒店'}
    base={'id':'experience','record_id':'record','kind':'h','name':'A品牌','place':place,'day':'2026-12-30','fields':{'check_in':'2026-12-30','check_out':'2027-01-02','rating':'4','rating_scale':'5'}}
    facts=[{**base,'id':str(i)} for i in range(30)]
    facts.append({**base,'id':'scale10','fields':{'rating':'8','rating_scale':'10'}})
    facts.append({**base,'id':'invalid','fields':{'rating':'NaN','rating_scale':'5'}})
    groups=summarize(facts,'names');assert len(groups)==1
    group=groups[0];assert (group['count'],group['place_count'],group['total_nights'],group['known_night_count'])==(32,1,90,30)
    assert group['rating_groups']==[{'scale':'5','count':30,'average':'4.00'},{'scale':'10','count':1,'average':'8.00'}]
    other={**base,'id':'other','place':{**place,'id':str(uuid.uuid4()),'category':'餐厅'}}
    assert group_key(other,'names')!=group_key(base,'names')
    unknown={**base,'place':{**place,'category':''}};second={**unknown,'place':{**unknown['place'],'id':str(uuid.uuid4())}}
    assert group_key(unknown,'names')!=group_key(second,'names')
    unbound={**base,'place':None};other_unbound={**unbound,'id':'other'}
    assert group_key(unbound,'branches')!=group_key(other_unbound,'branches')
    assert summarize([unbound],'names')[0]['place_count']==0


def test_lodging_all_matches_before_group_pagination_and_detail_keeps_all_visits(client):
    name='合成聚合住宿-'+uuid.uuid4().hex[:8];values=[]
    for i in range(29):
        value=card(branch_name='合成分店'+str(i%3),city='合成城市',address='合成街'+str(i%3),check_in='2026-12-30',check_out='2027-01-02')
        value['name']=name;values.append(value)
    response=create(client,values);assert response.status_code==200,response.text
    before=response.json()['body']
    data=client.get('/api/experiences',params={'kind':'h','view':'names','search':name}).json()
    assert data['total']==1 and data['summary']=={'experience_count':29,'place_count':3}
    group=data['groups'][0];assert (group['count'],group['place_count'],group['total_nights'])==(29,3,87)
    assert group['latest_date']=='2026-12-30'
    branches=client.get('/api/experiences',params={'kind':'h','view':'branches','search':name}).json()
    assert branches['total']==3 and sorted(g['count'] for g in branches['groups'])==[9,10,10]
    ids=[]
    for page in (1,2):
        entries=client.get('/api/experiences',params={'kind':'h','search':name,'view':'experiences','group_key':group['key'],'group_by':'names','page':page}).json()
        assert entries['total']==29
        ids.extend(item['id'] for item in entries['items'])
    assert len(ids)==len(set(ids))==29
    with SessionLocal() as db:assert db.get(ContentRecord,response.json()['id']).body==before


def test_food_full_filtered_groups_and_stale_derived_cards_excluded(client):
    name='合成聚合餐厅-'+uuid.uuid4().hex[:8];values=[]
    for i in range(27):
        value=card('f',branch_name='合成分店'+str(i%2),city='合成城',address='合成地址'+str(i%2),date='2026-11-29');value['name']=name;values.append(value)
    response=create(client,values);assert response.status_code==200,response.text
    data=client.get('/api/food',params={'q':name,'view':'names','page_size':1}).json()
    assert data['total']==1 and data['groups'][0]['count']==27 and data['groups'][0]['place_count']==2
    group=data['groups'][0];assert group['latest_date']=='2026-11-29'
    branch=client.get('/api/food',params={'q':name,'view':'branches','page_size':1,'page':2}).json()
    assert branch['total']==2 and branch['summary']['experience_count']==27
    detail=client.get('/api/food',params={'q':name,'group_key':group['key'],'group_by':'names','page_size':50}).json()
    assert detail['total']==27 and len(detail['items'])==27
    pages=[client.get('/api/food',params={'q':name,'page':page}).json() for page in (1,2)]
    identifiers=[item['id'] for page in pages for item in page['items']]
    assert all(page['total']==27 and page['summary']['experience_count']==27 for page in pages)
    assert len(identifiers)==len(set(identifiers))==27 and identifiers==sorted(identifiers)
    assert set(identifiers)=={item['id'] for item in detail['items']}
    with SessionLocal() as db:
        record=db.get(ContentRecord,response.json()['id']);before=record.body;record.body='合成索引失效边界';db.commit()
    try:
        stale=client.get('/api/food',params={'q':name,'view':'names'}).json()
        assert stale['total']==0 and stale['summary']['experience_count']==0
        listed=client.get('/api/food',params={'q':name}).json()
        assert listed['total']==0 and listed['items']==[], 'Default experience view must also reject stale source indexes'
        from sqlalchemy import select,func
        from app.v5_models import FoodOccurrence
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(FoodOccurrence).where(FoodOccurrence.record_id==response.json()['id'],FoodOccurrence.active.is_(True)))==27  # GET never rewrites source or indexes
    finally:
        with SessionLocal() as db:db.get(ContentRecord,response.json()['id']).body=before;db.commit()


def test_lodging_navigation_is_a_valid_local_target_without_opening_external_pages(client):
    from app.blog_schemas import NavItem
    from pydantic import ValidationError
    nav=NavItem(id=uuid.uuid4(),name='住宿记录',kind='page',page='lodging')
    assert nav.page=='lodging'
    for wrong in ('https://example.invalid','javascript:alert(1)','lodging/../../admin'):
        try:NavItem(id=uuid.uuid4(),name='无效页面',kind='page',page=wrong)
        except ValidationError:pass
        else:raise AssertionError('Arbitrary page target was accepted')
