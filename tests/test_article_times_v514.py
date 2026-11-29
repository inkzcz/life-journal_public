"""Synthetic immutable timestamps; reader DTO exposes no notification credentials."""
from datetime import datetime,timezone
import uuid
from copy import deepcopy
from sqlalchemy import select
from test_blog import client
from test_archive import create_record
from test_content import make_type,write,update_payload
from test_api import SessionLocal
from app.content_models import ContentRecord
from app.blog_models import SiteConfig
from app.calendar.service import KEY


def test_display_date_edit_never_overwrites_created_instant_and_normal_save_updates_modified(client):
    record=create_record(client,make_type(client))
    original=datetime(2026,3,8,6,30,tzinfo=timezone.utc)
    with SessionLocal() as db:
        row=db.get(ContentRecord,record['id']);row.created_at=original;row.updated_at=original;db.commit()
    before=client.get('/api/admin/content/records/'+record['id']).json()
    updated=write(client,'/records/'+record['id'],update_payload(before,display_date='2020-01-02',body='合成时间字段独立性'),'put')
    assert updated.status_code==200,updated.text
    after=updated.json()
    assert after['created_at']==before['created_at'] and after['updated_at']!=before['updated_at']
    assert after['display_date']=='2020-01-02'
    reader=client.get('/api/blog/records/'+record['id']);assert reader.status_code==200
    detail=reader.json()
    assert (detail['created_at'],detail['updated_at'],detail['display_date'])==(after['created_at'],after['updated_at'],'2020-01-02')
    # These are server-controlled instants, not new writable article fields.
    forged=write(client,'/records/'+record['id'],{**update_payload(after),'created_at':'2000-01-01T00:00:00Z'},'put')
    assert forged.status_code==422
    assert client.get('/api/admin/content/records/'+record['id']).json()['revision']==after['revision']


def test_reader_site_timezone_does_not_expose_calendar_request_configuration(client):
    # The full shared regression may already have a calendar config. Preserve its
    # identity and content instead of inserting a second unique key or leaking
    # this test's synthetic request configuration into subsequent tests.
    with SessionLocal() as db:
        row=db.scalar(select(SiteConfig).where(SiteConfig.key==KEY))
        previous=(row.id,deepcopy(row.value),row.revision) if row else None
        if row is None:
            row=SiteConfig(id=str(uuid.uuid4()),key=KEY,value={},revision=1);db.add(row)
        fixture_id=row.id
        row.value={'enabled':False,'url_template':'https://example.invalid/synthetic-private-notification','timezone':'America/New_York','time':'09:00','headers':[{'name':'X-Synthetic','value':'public-fixture-only'}]}
        db.commit()
    try:
        response=client.get('/api/blog/site');assert response.status_code==200,response.text
        data=response.json();assert data['timezone']=='America/New_York'
        assert 'url_template' not in data and 'headers' not in data
        assert 'synthetic-private-notification' not in response.text and 'X-Synthetic' not in response.text
    finally:
        with SessionLocal() as db:
            row=db.get(SiteConfig,fixture_id)
            if previous:row.value=previous[1];row.revision=previous[2]
            else:db.delete(row)
            db.commit()
    with SessionLocal() as db:
        restored=db.scalar(select(SiteConfig).where(SiteConfig.key==KEY))
        assert (restored.id,restored.value,restored.revision) == previous if previous else restored is None
