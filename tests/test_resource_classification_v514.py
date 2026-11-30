"""Inactive is not proof of a safely removable derived index."""
from types import SimpleNamespace
from test_content import client  # Existing isolated database/client harness.
from app.services.resource_usage import reference,usage_summary


def record(deleted=False):
    return SimpleNamespace(id='synthetic-record',title='合成来源',type_id='synthetic-type',deleted_at='synthetic-date' if deleted else None)


def test_inactive_independent_resource_is_protected_not_mislabeled_stale():
    row=reference(record(),'独立行程',active=False)
    assert row['category']=='system' and row['active'] is False
    assert usage_summary([row])['inactive']==0


def test_only_explicitly_proven_stale_derived_edges_are_inactive():
    row=reference(record(),'卡片图片',active=False,stale=True)
    assert row['category']=='inactive' and not row['active']
    assert reference(record(),'正文',active=True,stale=True)['category']=='current'


def test_history_trash_and_missing_sources_never_become_cleanup_candidates():
    assert reference(record(),'历史',history=True,active=False,stale=True)['category']=='history'
    assert reference(record(True),'卡片',active=False,stale=True)['category']=='trash'
    assert reference(None,'来源缺失',active=False,stale=True)['category']=='system'
    assert reference(None,'来源缺失')['category']=='system'


def test_unparseable_current_card_sources_remain_protected(client):
    from test_index_lifecycle import place,upload,card,record as save_card
    from test_api import SessionLocal,csrf
    from app.content_models import ContentRecord
    p=place(client);m=upload(client).json()
    saved=save_card(client,card('f',fields={'place_id':p['id']},media_ids=[m['id']]))
    with SessionLocal() as db:
        db.get(ContentRecord,saved['id']).body=':::lj-entry-v1\n{broken synthetic JSON}\n:::';db.commit()
    try:
        refs=client.get('/api/admin/archive/places/'+p['id']).json()['usages']
        assert [ref['category'] for ref in refs if ref['kind']=='卡片索引']==['system']
        media=client.get('/api/admin/archive/media/'+m['id']).json()['usages']
        assert [ref['category'] for ref in media if ref['kind']=='卡片图片']==['system']
        result=client.request('DELETE','/api/admin/archive/media/'+m['id'],headers=csrf(client),json={'expected_revision':m['revision']})
        assert result.status_code==409
    finally:
        # Corruption is synthetic and scoped to this assertion, never left in
        # the shared regression DB for global audits in later tests.
        with SessionLocal() as db:
            db.get(ContentRecord,saved['id']).body=saved['body'];db.commit()
