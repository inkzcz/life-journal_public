"""Real PG17 complete synthetic backup/independent restores, no auto-edge bypass.

Explicit DDL is performed ONLY on newly allocated trial databases after a real
source dump/media copy. Existing runtime auto-migration eligibility is untouched.
The existing test container must have the exact synthetic label and loopback
binding. Output contains synthetic backup data and must remain private; only the
sanitized qualification.json is suitable for source evidence after review.
"""
import argparse,hashlib,io,json,os,re,secrets,shutil,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path
from sqlalchemy import create_engine,text,MetaData,Table
from sqlalchemy.engine import URL
from alembic import command
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
os.environ.setdefault('DATABASE_URL','sqlite://')
from app import migrations,auto_migrate
from app.services.write_barrier import frozen
from app.services.image_upload import prepare_image
from lodging_migration_fixture import seed


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--container',required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.container!='lj-v513-synthetic-pg-recovery':parser.error('Only the pre-verified task synthetic container is supported')
    if args.output.exists() or args.output.is_symlink():parser.error('A new private output is required')
    from scripts.local_images import Docker,local_context
    local_context(Docker())
    info=json.loads(subprocess.check_output(['docker','inspect',args.container],text=True))[0]
    if info['Name']!='/'+args.container or info['Config'].get('Labels',{}).get('io.life-journal.synthetic')!='v513-recovery':parser.error('Synthetic container identity mismatch')
    bindings=info['NetworkSettings']['Ports']['5432/tcp']
    if len(bindings)!=1 or bindings[0]['HostIp']!='127.0.0.1':parser.error('Only loopback test database is allowed')
    variables=dict(item.split('=',1) for item in info['Config']['Env'] if '=' in item);user=variables.get('POSTGRES_USER','postgres')
    if not re.fullmatch('[a-z_][a-z0-9_]*',user):parser.error('Unexpected test role')
    def run(*argv,input=None,check=True):
        result=subprocess.run(['docker','exec','-i',args.container,*argv],input=input,capture_output=True,timeout=180)
        if check and result.returncode:raise RuntimeError('Synthetic PostgreSQL command failed: '+argv[0]+'; exit='+str(result.returncode))
        return result.stdout if check else result
    if not run('postgres','--version').startswith(b'postgres (PostgreSQL) 17.'):parser.error('PG17 is required')
    if migrations.HEAD!='0023_resource_lifecycle':parser.error('Only the exact 0022 to 0023 qualification is supported')
    suffix=secrets.token_hex(6);source='lj_0023_source_'+suffix;trial='lj_0023_trial_'+suffix;restored='lj_0023_restored_'+suffix;reader='lj_0023_reader_'+suffix
    owned=[];engines=[];role_created=False
    def engine(name):
        bind=create_engine(URL.create('postgresql+psycopg',username=user,password=variables.get('POSTGRES_PASSWORD'),host='127.0.0.1',port=int(bindings[0]['HostPort']),database=name),hide_parameters=True);engines.append(bind);return bind
    args.output.mkdir(mode=0o700,parents=True)
    try:
        for name in (source,trial,restored):run('createdb','-U',user,name);owned.append(name)
        source_bind,trial_bind,restored_bind=map(engine,(source,trial,restored))
        with source_bind.begin() as con:
            command.upgrade(migrations.config(con),'0022_lodging_cards');identities=seed(con)
            from PIL import Image
            raw=io.BytesIO();Image.new('RGB',(16,12),(60,100,150)).save(raw,format='PNG');files,metadata=prepare_image(raw.getvalue(),'synthetic.png')
            assets=Table('media_assets',MetaData(),autoload_with=con);con.execute(assets.update().where(assets.c.id==identities['media_id']).values(**metadata))
            places=Table('places',MetaData(),autoload_with=con);stamp=datetime(2026,1,1,tzinfo=timezone.utc)
            con.execute(places.insert().values(id=secrets.token_hex(16),name='合成旧店名（不得拆分）',country='',region='合成地区',city='合成城市',address='合成地址',category='酒店',notes='合成旧说明',latitude=None,longitude=None,active=True,revision=3,created_at=stamp,updated_at=stamp))
        media=args.output/'source-media/library-v1'/identities['media_id'];media.mkdir(parents=True)
        for name,raw in files.items():(media/name).write_bytes(raw)
        old_model=auto_migrate.metadata(source_bind);before=auto_migrate.fingerprint(source_bind,old_model)
        run('psql','-U',user,'-d',source,'-v','ON_ERROR_STOP=1','-c','CREATE ROLE '+reader+' LOGIN; GRANT CONNECT ON DATABASE '+source+' TO '+reader+'; GRANT USAGE ON SCHEMA public TO '+reader+'; GRANT SELECT ON ALL TABLES IN SCHEMA public TO '+reader+'; GRANT SELECT ON ALL SEQUENCES IN SCHEMA public TO '+reader)
        role_created=True
        denied=run('psql','-U',reader,'-d',source,'-v','ON_ERROR_STOP=1','-c',"UPDATE content_records SET title='must fail'",check=False)
        if denied.returncode==0:raise RuntimeError('SELECT-only source reader unexpectedly changed rows')
        with frozen(source_bind):
            auto_migrate.validate_media(source_bind,args.output/'source-media')
            dump=run('pg_dump','-U',reader,'-d',source,'--format=custom','--no-owner','--no-acl');(args.output/'schema22.pgdump').write_bytes(dump)
            shutil.copytree(args.output/'source-media',args.output/'trial-media')
            run('pg_restore','--exit-on-error','--single-transaction','--no-owner','--no-privileges','-U',user,'-d',trial,input=dump)
            if auto_migrate.fingerprint(trial_bind,old_model)!=before:raise RuntimeError('Independent restore changed old rows/sequences')
            migrations.upgrade(trial_bind);migrations.require_current_schema(trial_bind)
            projected=auto_migrate.fingerprint(trial_bind,old_model)
            if {k:v for k,v in projected.items() if k!='alembic_version'}!={k:v for k,v in before.items() if k!='alembic_version'}:raise RuntimeError('DDL changed pre-existing column values or sequences')
            with trial_bind.connect() as con:
                if con.scalar(text('SELECT count(*) FROM places WHERE branch_name IS NOT NULL OR deleted_at IS NOT NULL')):raise RuntimeError('Old place facts were inferred')
                if con.scalar(text('SELECT count(*) FROM media_assets WHERE purged_at IS NOT NULL')):raise RuntimeError('Old files were marked purged')
            after=auto_migrate.fingerprint(trial_bind)
            new_dump=run('pg_dump','-U',user,'-d',trial,'--format=custom','--no-owner','--no-acl');(args.output/'schema23.pgdump').write_bytes(new_dump)
            run('pg_restore','--exit-on-error','--single-transaction','--no-owner','--no-privileges','-U',user,'-d',restored,input=new_dump)
            shutil.copytree(args.output/'trial-media',args.output/'restored-media')
            migrations.require_current_schema(restored_bind)
            if auto_migrate.fingerprint(restored_bind)!=after:raise RuntimeError('Post-upgrade independent restore changed values')
            for folder in ('trial-media','restored-media'):
                for name,raw in files.items():
                    if (args.output/folder/'library-v1'/identities['media_id']/name).read_bytes()!=raw:raise RuntimeError('Restored media bytes differ')
            if auto_migrate.fingerprint(source_bind,old_model)!=before:raise RuntimeError('Source changed during qualification')
        migration=Path(__file__).resolve().parents[1]/'backend/alembic/versions/0023_resource_lifecycle.py'
        report={'format':'life-journal-migration-qualification-v1','source_schema':'0022_lodging_cards','target_schema':migrations.HEAD,'postgresql_major':17,'migration_sha256':hashlib.sha256(migration.read_bytes()).hexdigest(),'actual_pg_dump_and_independent_restore':'passed','post_upgrade_dump_and_second_independent_restore':'passed','all_preexisting_columns_and_sequences_preserved':'passed','new_columns_defaults_verified':True,'old_names_not_split':True,'source_read_only_role_denied_update':True,'source_fingerprint_unchanged':True,'media_copy_checksums':'passed','schema_verification':'passed','production_or_nas_accessed':False,'source_dump_sha256':hashlib.sha256(dump).hexdigest(),'target_dump_sha256':hashlib.sha256(new_dump).hexdigest(),'old_table_count':len(before)-1,'scope':'Actual PostgreSQL17 tools via docker exec; complete synthetic DB dumps and media copies. Application backup CLI, automatic initdb rehearsal, API read and Docker upgrade remain separate required tests.'}
        (args.output/'qualification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(report,ensure_ascii=False,indent=2))
    finally:
        for bind in engines:bind.dispose()
        for name in reversed(owned):run('dropdb','--if-exists','-U',user,name)
        if role_created:run('psql','-U',user,'-d','postgres','-v','ON_ERROR_STOP=1','-c','DROP ROLE '+reader)
if __name__=='__main__':main()
