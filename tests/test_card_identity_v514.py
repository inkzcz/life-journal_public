"""Only synthetic cards; identity protection is not relaxed for true changes."""
import copy
import pytest
from test_lodging_places import client,card,create,details
from test_content import write,update_payload
from app.services.experiences import entries,serialize


@pytest.mark.parametrize('kind',['l','f','h'])
@pytest.mark.parametrize('unbound_retry',[False,True])
def test_nonidentity_edits_reuse_the_same_place_and_preserve_each_card(client,kind,unbound_retry):
    source=card(kind,city='合成城市',address='合成街1号')
    response=create(client,[source]);assert response.status_code==200,response.text
    current=response.json();pid=entries(current['body'])[0]['fields']['place_id'];place_before=details(client,pid)
    for mode in ['thumbnail','hidden','full','hidden','thumbnail','full']:
        value=copy.deepcopy(source if unbound_retry else entries(current['body'])[0])
        value['fields'].update(image_display=mode,rating='4.5',rating_scale='5',review='合成新体验 '+mode,date='2026-12-01')
        if kind=='h':value['fields'].update(check_in='2026-12-30',check_out='2027-01-02',room_type='合成新房型')
        result=write(client,'/records/'+current['id'],update_payload(current,body=serialize(value)),'put')
        assert result.status_code==200,result.text
        current=result.json();saved=entries(current['body'])[0]
        assert saved['id']==source['id'] and saved['fields']['place_id']==pid and saved['fields']['image_display']==mode
    after=details(client,pid)
    for key in ('id','name','city','address','revision'):assert after[key]==place_before[key]


@pytest.mark.parametrize('kind',['l','f','h'])
def test_proven_unbound_retry_uses_the_same_identity_normalization_as_matching(client,kind):
    value=card(kind,city='Synthetic City',address='合成Ａ号')
    response=create(client,[value]);assert response.status_code==200,response.text
    current=response.json();pid=entries(current['body'])[0]['fields']['place_id']
    # A response may have advanced the revision while a newer local source still
    # lacks its inserted place_id. Normalization is not a different city/store.
    value['fields'].update(city='SYNTHETIC CITY',address='合成A号',image_display='hidden',review='新的非身份体验')
    result=write(client,'/records/'+current['id'],update_payload(current,body=serialize(value)),'put')
    assert result.status_code==200,result.text
    assert entries(result.json()['body'])[0]['fields']['place_id']==pid


def test_true_identity_conflict_has_actionable_card_and_place_details_and_rolls_back(client):
    response=create(client,[card(city='合成旧城',address='旧街1号')]);assert response.status_code==200,response.text
    current=response.json();entry=entries(current['body'])[0];pid=entry['fields']['place_id']
    entry['fields']['city']='合成新城'
    failed=write(client,'/records/'+current['id'],update_payload(current,body=serialize(entry)),'put')
    assert failed.status_code==422
    detail=failed.json()['detail'];assert detail['code']=='card-place-identity'
    assert detail['entry_id']==entry['id'] and detail['entry_name']==entry['name'] and detail['entry_kind']=='h'
    assert detail['original_place']['id']==pid
    assert any(c['field']=='city' and c['before']=='合成旧城' and c['after']=='合成新城' for c in detail['changed_fields'])
    assert {'locate','select_existing','create_new'}<=set(detail['actions'])
    unchanged=client.get('/api/admin/content/records/'+current['id']).json()
    assert (unchanged['body'],unchanged['revision'])==(current['body'],current['revision'])
