"""Exact old columns/bytes survive additive 0022->0023; no inferred branches."""
import uuid
from datetime import datetime,timezone
from sqlalchemy import inspect,text,MetaData,Table
from alembic import command
import pytest
from test_migrations import migration_db
from lodging_migration_fixture import seed,rows
from app.migrations import config,upgrade,require_current_schema,HEAD
from app.auto_migrate import approved,GateError


def test_released_schema22_all_original_values_and_media_survive(migration_db,tmp_path):
    bind=migration_db
    with bind.begin() as con:
        command.upgrade(config(con),'0022_lodging_cards');identities=seed(con)
        old=MetaData();places=Table('places',old,autoload_with=con);operations=Table('media_purge_operations',old,autoload_with=con)
        pid=str(uuid.uuid4());stamp=datetime(2026,1,1,tzinfo=timezone.utc)
        con.execute(places.insert().values(id=pid,name='合成旧名称（不自动拆分门店）',country='',region='旧地区',city='旧城市',address='旧地址',category='酒店',notes='原说明',latitude=None,longitude=None,active=True,revision=4,created_at=stamp,updated_at=stamp))
        actor=con.scalar(text("SELECT id FROM users WHERE username='lodging-migration-synthetic'"))
        con.execute(operations.insert().values(id=str(uuid.uuid4()),media_id=identities['media_id'],actor_id=actor,request_key=str(uuid.uuid4()),state='cancelled',manifest={'original':'a'*64,'preview.webp':'b'*64},error_code='',created_at=stamp,updated_at=stamp))
    before=rows(bind);released={name:[col['name'] for col in inspect(bind).get_columns(name)] for name in before}
    original=tmp_path/'synthetic-original';original.write_bytes(b'unchanged synthetic media')
    upgrade(bind);upgrade(bind);require_current_schema(bind)
    assert HEAD=='0023_resource_lifecycle'
    assert rows(bind,columns=released)==before
    assert original.read_bytes()==b'unchanged synthetic media'
    with bind.connect() as con:
        assert con.scalar(text('SELECT purged_at FROM media_assets')) is None
        assert con.scalar(text('SELECT allow_history FROM media_purge_operations')) in (False,0)
        assert tuple(con.execute(text('SELECT branch_name,deleted_at FROM places')).one())==(None,None)
        if bind.dialect.name=='sqlite':
            assert con.exec_driver_sql('PRAGMA foreign_keys').scalar_one()==1
            assert con.exec_driver_sql('PRAGMA foreign_key_check').all()==[]
        command.check(config(con))
    additions={'places':{'branch_name','deleted_at'},'media_assets':{'purged_at'},'media_purge_operations':{'allow_history'}}
    for name,extra in additions.items():
        assert {c['name'] for c in inspect(bind).get_columns(name)}==set(released[name])|extra
    # Auto-migration eligibility is not granted merely because DDL works. The
    # source/backup/independent restore qualification must be completed separately.
    with pytest.raises(GateError):approved('0022_lodging_cards',HEAD)
    with pytest.raises(RuntimeError,match='禁止删除经历及历史正文'):
        with bind.begin() as con:command.downgrade(config(con),'0022_lodging_cards')
    assert rows(bind,columns=released)==before
