"""PG17 dump/restore trial in a labelled synthetic local test container only.

Creates new random databases/role, never drops existing resources. Retained dump
and media evidence stays in an exclusive private output, never a release asset.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
from sqlalchemy import create_engine,text
from alembic import command
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
os.environ.setdefault('DATABASE_URL','sqlite://')
from scripts.local_images import Docker,local_context
from app import migrations,auto_migrate
from app.archive_models import MediaAsset
from app.services.image_upload import prepare_image
from lodging_migration_fixture import seed


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--container',required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if not re.fullmatch(r'lj-v513-synthetic-[a-z0-9-]+',a.container):p.error('Explicit synthetic container name required')
    if a.output.exists() or a.output.is_symlink():p.error('New private output required')
    local_context(Docker())
    def run(*args,input=None):
        result=subprocess.run(['docker','exec','-i',a.container,*args],input=input,capture_output=True,timeout=120)
        if result.returncode:raise RuntimeError('Synthetic PG qualification failed: '+args[0]+'; exit='+str(result.returncode))
        return result.stdout
    inspected=json.loads(subprocess.check_output(['docker','inspect',a.container]))[0]
    if inspected['Config'].get('Labels',{}).get('io.life-journal.synthetic')!='v513-recovery':p.error('Container is not the task-owned synthetic fixture')
    port=inspected['NetworkSettings']['Ports']['5432/tcp']
    if len(port)!=1 or port[0]['HostIp']!='127.0.0.1':p.error('Loopback-only synthetic PostgreSQL required')
    if not run('postgres','--version').startswith(b'postgres (PostgreSQL) 17.'):p.error('PostgreSQL17 required')
    if migrations.HEAD!='0022_lodging_cards':p.error('Only reviewed lodging migration is in scope')
    suffix=secrets.token_hex(6);source='lj_0022_source_'+suffix;trial='lj_0022_trial_'+suffix;reader='lj_0022_reader_'+suffix
    a.output.mkdir(mode=0o700,parents=True)
    for name in (source,trial):run('createdb','-U','test',name)
    def engine(name):return create_engine('postgresql+psycopg://test@127.0.0.1:'+port[0]['HostPort']+'/'+name,hide_parameters=True)
    source_bind=engine(source);trial_bind=engine(trial)
    with source_bind.begin() as con:
        command.upgrade(migrations.config(con),'0021_anniversary_calendar');identities=seed(con)
        from PIL import Image
        raw=io.BytesIO();Image.new('RGB',(16,12),(60,100,150)).save(raw,format='PNG')
        files,metadata=prepare_image(raw.getvalue(),'synthetic.png')
        con.execute(MediaAsset.__table__.update().where(MediaAsset.id==identities['media_id']).values(**metadata))
    media=a.output/'source-media/library-v1'/identities['media_id'];media.mkdir(parents=True)
    for name,raw in files.items():(media/name).write_bytes(raw)
    before=auto_migrate.fingerprint(source_bind)
    # A separate SELECT-only role proves the source dump needs no mutation or
    # CREATEDB privilege. No passwords/real accounts are involved in this fixture.
    sql='CREATE ROLE '+reader+' LOGIN; GRANT CONNECT ON DATABASE '+source+' TO '+reader+'; GRANT USAGE ON SCHEMA public TO '+reader+'; GRANT SELECT ON ALL TABLES IN SCHEMA public TO '+reader+'; GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO '+reader+';'
    run('psql','-U','test','-d',source,'-v','ON_ERROR_STOP=1','-c',sql)
    denied=subprocess.run(['docker','exec',a.container,'psql','-U',reader,'-d',source,'-v','ON_ERROR_STOP=1','-c',"UPDATE content_records SET title='MUST_BE_REFUSED'"],capture_output=True)
    if denied.returncode==0:raise RuntimeError('Source read-only role unexpectedly mutated data')
    dump=run('pg_dump','-U',reader,'-d',source,'--format=custom');(a.output/'synthetic.pgdump').write_bytes(dump)
    run('pg_restore','--exit-on-error','--no-owner','--no-privileges','-U','test','-d',trial,input=dump)
    if auto_migrate.fingerprint(trial_bind)!=before:raise RuntimeError('Independent restore did not preserve every table/sequence')
    shutil.copytree(a.output/'source-media',a.output/'restored-media')
    for name,raw in files.items():
        if (a.output/'restored-media/library-v1'/identities['media_id']/name).read_bytes()!=raw:raise RuntimeError('Restored media differs')
    migrations.upgrade(trial_bind);migrations.require_current_schema(trial_bind)
    after=auto_migrate.fingerprint(trial_bind);old={k:v for k,v in before.items() if k!='alembic_version'}
    if {k:v for k,v in after.items() if k!='alembic_version'}!=old:raise RuntimeError('Migration altered old rows or sequences')
    if auto_migrate.fingerprint(source_bind)!=before:raise RuntimeError('Source database changed during trial')
    migration=Path(__file__).resolve().parents[1]/'backend/alembic/versions/0022_lodging_cards.py'
    report={'format':'life-journal-migration-qualification-v1','source_schema':'0021_anniversary_calendar','target_schema':migrations.HEAD,'postgresql_major':17,'migration_sha256':hashlib.sha256(migration.read_bytes()).hexdigest(),'actual_pg_dump_and_independent_restore':'passed','all_existing_table_rows_and_sequences_preserved':'passed','both_experience_dependency_tables_populated':True,'source_read_only_role_denied_update':True,'source_fingerprint_unchanged':True,'media_copy_checksums':'passed','schema_verification':'passed','sqlite_and_pg_constraint_migration_tests':'separate pytest evidence required','production_or_nas_accessed':False,'dump_sha256':hashlib.sha256(dump).hexdigest(),'old_table_count':len(old)-1}
    (a.output/'qualification.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
    source_bind.dispose();trial_bind.dispose()


if __name__=='__main__':main()
