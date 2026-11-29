"""Expand the existing card constraint without rewriting source or identities."""
from alembic import op
import sqlalchemy as sa
revision='0022_lodging_cards'
down_revision='0021_anniversary_calendar'
branch_labels=depends_on=None


def upgrade():
    connection=op.get_bind()
    if connection.dialect.name=='postgresql':
        op.drop_constraint('ck_experience_kind','experiences',type_='check')
        op.create_check_constraint('ck_experience_kind','experiences',"kind IN ('l','f','m','s','g','t','h')")
        return
    if connection.dialect.name!='sqlite':raise RuntimeError('Unsupported lodging migration dialect')
    # SQLite cannot ALTER CHECK. Preserve dependent rows in one real transaction,
    # keeping foreign_keys enabled throughout. No private snapshots are rewritten.
    if not connection.connection.driver_connection.in_transaction:connection.exec_driver_sql('BEGIN IMMEDIATE')
    children=('experience_media','activity_experiences');inspector=sa.inspect(connection)
    actual={name for name in inspector.get_table_names() if any(f['referred_table']=='experiences' for f in inspector.get_foreign_keys(name))}
    if actual!=set(children):raise RuntimeError('Unexpected experience dependencies; migration stopped')
    metadata=sa.MetaData();metadata.reflect(bind=connection,only=children)
    counts={}
    for name in children:
        temp='__lj_0022_'+name
        if connection.exec_driver_sql('SELECT 1 FROM sqlite_temp_master WHERE name=?',(temp,)).first():raise RuntimeError('Migration scratch-table conflict')
        connection.exec_driver_sql('CREATE TEMP TABLE "'+temp+'" AS SELECT * FROM "'+name+'"')
        counts[name]=connection.exec_driver_sql('SELECT count(*) FROM "'+name+'"').scalar_one()
        op.drop_table(name)
    with op.batch_alter_table('experiences',recreate='always') as batch:
        batch.drop_constraint('ck_experience_kind',type_='check')
        batch.create_check_constraint('ck_experience_kind',"kind IN ('l','f','m','s','g','t','h')")
    for name in children:
        metadata.tables[name].create(connection)
        columns=','.join('"'+c.name+'"' for c in metadata.tables[name].columns)
        connection.exec_driver_sql('INSERT INTO "'+name+'" ('+columns+') SELECT '+columns+' FROM "__lj_0022_'+name+'"')
        if connection.exec_driver_sql('SELECT count(*) FROM "'+name+'"').scalar_one()!=counts[name]:raise RuntimeError('Dependent row preservation failed')
        connection.exec_driver_sql('DROP TABLE "__lj_0022_'+name+'"')
    if connection.exec_driver_sql('PRAGMA foreign_key_check').first():raise RuntimeError('Foreign-key preservation failed')


def downgrade():
    raise RuntimeError('旧版本不支持住宿卡片；请在隔离空目标恢复升级前备份，禁止删除经历及历史正文')
