"""Synthetic card image defaults; only SiteConfig changes, never body or revisions."""
from test_content import client
from test_api import csrf,SessionLocal
from sqlalchemy import select
from app.blog_models import SiteConfig

DEFAULTS={'l':'full','f':'full','m':'full','s':'full','g':'full','t':'hidden','h':'full'}

def test_card_defaults_are_per_kind_and_versioned_without_touching_typography(client):
    before=client.get('/api/blog/card-image-defaults')
    assert before.status_code==200,before.text
    current=before.json()
    assert current['values']==DEFAULTS
    typography=client.get('/api/blog/typography').json()
    data={'values':{**DEFAULTS,'t':'thumbnail','l':'hidden'},'expected_revision':current['revision']}
    saved=client.put('/api/admin/blog/card-image-defaults',headers=csrf(client),json=data)
    assert saved.status_code==200,saved.text
    assert saved.json()['values']==data['values']
    assert client.get('/api/blog/card-image-defaults').json()==saved.json()
    assert client.put('/api/admin/blog/card-image-defaults',headers=csrf(client),json=data).status_code==409
    assert client.get('/api/blog/typography').json()==typography
    with SessionLocal() as db:
        assert db.scalar(select(SiteConfig).where(SiteConfig.key=='card_image_defaults')).value==data['values']

def test_card_defaults_reject_unknown_modes_and_extra_keys_and_require_csrf(client):
    current=client.get('/api/blog/card-image-defaults').json()
    payload={'values':current['values'],'expected_revision':current['revision']}
    assert client.put('/api/admin/blog/card-image-defaults',json=payload).status_code==403
    for values in [{**DEFAULTS,'t':'javascript:bad'},{**DEFAULTS,'t':True},{**DEFAULTS,'unknown':'full'}]:
        assert client.put('/api/admin/blog/card-image-defaults',headers=csrf(client),json={**payload,'values':values}).status_code==422
    assert client.get('/api/blog/card-image-defaults').json()==current

def test_card_defaults_reader_access_preserves_admin_boundary(client):
    import secrets,uuid
    from datetime import datetime,timedelta,timezone
    from fastapi.testclient import TestClient
    from test_api import app
    from app.models import User,Session
    from app.security import digest
    token=secrets.token_urlsafe(32)
    with SessionLocal() as db:
        user=User(username='card-reader-'+uuid.uuid4().hex,password_hash='synthetic-unusable-hash');db.add(user);db.flush()
        db.add(Session(user_id=user.id,token_hash=digest(token),expires_at=datetime.now(timezone.utc)+timedelta(hours=1)));db.commit()
    with TestClient(app,base_url='https://testserver') as reader:
        assert reader.get('/api/blog/card-image-defaults').status_code==401
        reader.cookies.set('life_session',token)
        response=reader.get('/api/blog/card-image-defaults')
        assert response.status_code==200
        state=response.json()
        assert reader.put('/api/admin/blog/card-image-defaults',headers=csrf(reader),json={'values':state['values'],'expected_revision':state['revision']}).status_code==403
