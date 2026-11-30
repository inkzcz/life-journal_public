"""Original synthetic source, media and dependent FK rows for 0021->0022 drills."""
import json
import uuid
from datetime import date
from sqlalchemy import MetaData,select
from app.models import User
from app.content_models import ContentType,ContentTypeVersion,ContentRecord,RecordRevision
from app.archive_models import MediaAsset
from app.experience_models import Experience,ExperienceMedia,ActivityExperience
from app.life_models import TripActivity


def seed(connection):
    tid,rid,eid,mid,aid=(str(uuid.uuid4()) for _ in range(5))
    user=connection.execute(User.__table__.insert().values(username='lodging-migration-synthetic',password_hash='synthetic-not-for-login').returning(User.id)).scalar_one()
    connection.execute(ContentType.__table__.insert().values(id=tid,slug='lodging-migration-synthetic',name='合成历史类型'))
    connection.execute(ContentTypeVersion.__table__.insert().values(type_id=tid,number=1,created_by=user))
    value={'id':eid,'kind':'m','name':'历史合成卡片','fields':{},'media_ids':[mid]}
    body='旧正文保留\n\n:::lj-entry-v1\n'+json.dumps(value,ensure_ascii=False)+'\n:::\n\n@h 历史住宿标记'
    connection.execute(ContentRecord.__table__.insert().values(id=rid,type_id=tid,schema_version=1,title='合成历史文章',body=body,body_format=2,display_date=date(2026,11,29),status='draft'))
    connection.execute(RecordRevision.__table__.insert().values(record_id=rid,number=1,snapshot={'body':body,'marker_version':1,'body_format':2},actor_id=user))
    connection.execute(MediaAsset.__table__.insert().values(id=mid,filename='synthetic.jpg',mime_type='image/jpeg',size=8,width=2,height=2,sha256='a'*64,preview_sha256='b'*64,uploaded_by=user))
    connection.execute(Experience.__table__.insert().values(record_id=rid,id=eid,kind='m',name=value['name'],fields={'media_ids':[mid]},position=0,active=True))
    connection.execute(ExperienceMedia.__table__.insert().values(record_id=rid,entry_id=eid,media_id=mid,position=0,active=True))
    connection.execute(TripActivity.__table__.insert().values(id=aid,record_id=rid,title='合成行程',day=date(2026,11,29),position=0))
    connection.execute(ActivityExperience.__table__.insert().values(activity_id=aid,record_id=rid,entry_id=eid))
    return {'record_id':rid,'entry_id':eid,'media_id':mid,'body':body}


def rows(bind,*,columns=None):
    model=MetaData();model.reflect(bind=bind);result={}
    with bind.connect() as connection:
        for table in model.sorted_tables:
            if table.name=='alembic_version':continue
            selected=[table.c[name] for name in columns[table.name]] if columns is not None else list(table.c)
            result[table.name]=[list(row) for row in connection.execute(select(*selected).order_by(*table.primary_key.columns))]
    return result
