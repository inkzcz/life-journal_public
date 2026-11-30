"""Synthetic released-v5.1.13 -> candidate upgrade; no production access or downgrade.

Uses the existing strict Compose environment/mount/project/cleanup guards. Only
the exact published old TAR is accepted; the database and media live in a new
private RUNNER_TEMP directory. This does not reproduce UPGRADE-001.
"""
import argparse
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path
import re
import secrets
import struct
import sys
import tarfile
import tempfile
import urllib.request
import uuid
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parent))
from docker_installation import ROOT, compose, require_unused_project, run, stop_projects
from scripts import release as image_verifier

OLD_TAG='v5.1.13'
OLD_SOURCE='5eca0e2d8c4bd20ac9d20fbabebf44eeef7bb1fe'
OLD_TAR_SHA256='9dc412d52bfafeb982eee6427350eee84e2207bf27757f4c9ab019dc3812917a'



def assert_connections_preserved(before,after):
    assert set(after)==set(before)
    for key in before:
        if key!='places':assert after[key]==before[key],key
    assert len(after['places'])==len(before['places'])
    for old,new in zip(before['places'],after['places']):
        assert {key:new[key] for key in old}==old
        assert set(new)==set(old)|{'branch_name'}
        assert new['branch_name'] is None  # never infer old names during migration


def assert_history_preserved(before,after):
    assert {key:after[key] for key in before}==before
    assert set(after)==set(before)|{'missing_resources'}
    assert after['missing_resources']=={'content':[],'full':[]}


def verify_previous_tar(path):
    path=path.resolve(strict=True)
    with path.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=OLD_TAR_SHA256:
            raise ValueError('Previous published TAR checksum mismatch')
    with tarfile.open(path) as archive:
        images=json.load(archive.extractfile('manifest.json'))
        if len(images)!=1 or images[0]['RepoTags']!=['life-journal:'+OLD_TAG]:
            raise ValueError('Previous TAR is not the sole released business image')
        raw=archive.extractfile(images[0]['Config']).read();config=json.loads(raw)
        labels=config['config']['Labels']
        if (config['os']!='linux' or config['architecture']!='amd64'
                or labels.get('org.opencontainers.image.revision')!=OLD_SOURCE
                or labels.get('org.opencontainers.image.version')!=OLD_TAG):
            raise ValueError('Previous image identity mismatch')
    return 'sha256:'+hashlib.sha256(raw).hexdigest()


def load_previous_image(path,commands=None):
    """Use the existing strict config/OCI graph verifier, including conflict checks.

    Docker image stores can identify an import by the validated OCI parent/index,
    rather than its config digest. These identities are not interchangeable
    strings: the shared verifier hashes every descriptor and proves that all of
    them exclusively reference this exact config, labels and filesystem layers.
    """
    path=path.resolve(strict=True)
    expected=verify_previous_tar(path)
    checksum=path.with_name(path.name+'.sha256')
    with checksum.open('x') as stream:stream.write(OLD_TAR_SHA256+'  '+path.name+'\n')
    result=image_verifier.verify_bundle(path.parent,OLD_SOURCE,OLD_TAG,
        commands or image_verifier.Commands(),specifications={'app':{
            'name':path.name,'checksum':checksum.name,'reference':'life-journal:'+OLD_TAG}})
    if result!={'app':expected}:raise ValueError('Previous verified config differs from pinned archive')
    return expected


def synthetic_png(tint=(128,153,136)):
    def chunk(name,data):
        return struct.pack('!I',len(data))+name+data+struct.pack('!I',zlib.crc32(name+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!IIBBBBB',8,8,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes(tint)*8)*8))+chunk(b'IEND',b'')


def api(project,env):
    port=int(compose(project,env,'port','web','80').strip().rsplit(':',1)[1])
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def request(path,data=None,method=None,content_type=None,extra_headers=None):
        headers=dict(extra_headers or {})
        if data is not None:
            headers['x-csrf-token']=request('/api/auth/csrf')['csrf_token']
            headers['Content-Type']=content_type or 'application/json'
        body=data if isinstance(data,bytes) else json.dumps(data).encode() if data is not None else None
        with opener.open(urllib.request.Request('http://127.0.0.1:'+str(port)+path,data=body,headers=headers,method=method),timeout=20) as response:
            raw=response.read()
            return json.loads(raw) if 'application/json' in response.headers.get('Content-Type','') else raw
    return request


def seed_protected_media_fixture(request,execute_sql,payload,media_items):
    """Real API seed shared by the Docker drill and disposable SQL regression.

    The only deliberate stale data is one derived index row; no user history is
    rewritten or purged. A caller must supply an isolated fixture SQL executor.
    """
    media=media_items[0]
    # Keep current, history-only, trash and stale-derived references distinct.
    shared_payload={**payload,'title':'合成共享图片文章','body':'共享正文图片\n\n:::lj-media-v1\n'+json.dumps({'id':media['id'],'alt':'合成共享照片'})+'\n:::\n','life':{}}
    shared=request('/api/admin/content/records',shared_payload)
    history_payload={**shared_payload,'title':'合成历史图片文章','body':'历史图片\n\n:::lj-media-v1\n'+json.dumps({'id':media_items[1]['id'],'alt':'合成历史照片'})+'\n:::\n'}
    history_record=request('/api/admin/content/records',history_payload)
    history_update={k:v for k,v in history_payload.items() if k!='type_id'}
    history_update.update(body='当前正文保留；旧图仅在历史版本中。',expected_revision=history_record['revision'])
    history_current=request('/api/admin/content/records/'+history_record['id'],history_update,method='PUT')
    historic=request('/api/admin/recovery/history/'+history_record['id']+'/'+str(history_record['revision']))
    trash_record=request('/api/admin/content/records',{**shared_payload,'title':'合成回收站图片文章'})
    request('/api/admin/content/records/'+trash_record['id'],{'expected_revision':trash_record['revision']},method='DELETE')
    trashed=request('/api/admin/recovery/trash/'+trash_record['id'])
    appearance=request('/api/admin/blog/appearance')
    appearance_payload={k:v for k,v in appearance.items() if k!='revision'}
    appearance_payload.update(theme='soft',mode='dark',colors={'soft':{'dark':{'accent':'#508677'}}},expected_revision=appearance['revision'])
    saved_appearance=request('/api/admin/blog/appearance',appearance_payload,method='PUT')
    typography=request('/api/blog/typography')
    # A deliberate derived-only stale row is never used as current source.
    stale_record=str(uuid.UUID(shared['id']));stale_media=str(uuid.UUID(media_items[2]['id']))
    stale_sql="INSERT INTO record_body_media (record_id,media_id) VALUES ('"+stale_record+"','"+stale_media+"')"
    execute_sql(stale_sql)
    # The deliberate derived index edit changes the API's body_media_ids. Capture
    # the actual pre-upgrade baseline after that edit, rather than comparing the
    # upgraded response with an earlier, already-obsolete POST response.
    shared=request('/api/admin/content/records/'+shared['id'])
    assert stale_media in shared['body_media_ids'] and stale_media not in shared['body']
    return (shared, history_record, history_current, historic, trash_record, trashed, saved_appearance, typography, stale_record, stale_media)


def assert_only_place_bindings_added(before,after):
    # This is the drill's own top-level three-line fixture format, not a second
    # application Markdown parser. The host need not install backend/native deps.
    pattern=re.compile(r'(?m)^:::lj-entry-v1\r?\n([^\r\n]*)\r?\n:::(?=\r?$)')
    old_matches=list(pattern.finditer(before));new_matches=list(pattern.finditer(after))
    assert len(old_matches)==len(new_matches)
    for old_match,new_match in zip(old_matches,new_matches):
        old=json.loads(old_match[1]);new=json.loads(new_match[1]);expected=dict(new);fields=dict(new['fields'])
        if old['kind'] in ('l','f','h') and not old['fields'].get('place_id'):
            assert fields.pop('place_id',None)
        expected['fields']=fields;assert expected==old
    def skeleton(body,matches):
        for match in reversed(matches):body=body[:match.start(1)]+'<CARD-JSON>'+body[match.end(1):]
        return body
    assert skeleton(before,old_matches)==skeleton(after,new_matches)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image-tag',required=True)
    parser.add_argument('--previous-tar',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    if args.output.exists() or args.output.is_symlink():raise ValueError('Fresh report path required')
    if args.image_tag!='v5.1.14' and not re.fullmatch(r'v5\.1\.14-candidate\.[0-9a-f]{7,40}',args.image_tag):raise ValueError('Only the reviewed v5.1.14 release or source-bound candidate is accepted')
    host=os.getenv('DOCKER_HOST','')
    if host and not host.startswith(('unix://','npipe://')):raise ValueError('Local Docker only')
    endpoint=json.loads(run('docker','context','inspect','--format','{{json .Endpoints.docker.Host}}'))
    if not endpoint.startswith(('unix://','npipe://')):raise ValueError('Local Docker context required')
    expected=load_previous_image(args.previous_tar)
    old_image_id=json.loads(run('docker','image','inspect','life-journal:'+OLD_TAG))[0]['Id']
    candidate_image=json.loads(run('docker','image','inspect','life-journal:'+args.image_tag))[0]
    from scripts.test_pillow_relink import validate_relink_image
    validate_relink_image(args.image_tag,candidate_image)
    source_commit=candidate_image['Config']['Labels']['org.opencontainers.image.revision']
    run('docker','image','inspect','postgres:17-alpine')
    private=Path(tempfile.mkdtemp(prefix='lj-version-upgrade-',dir=os.getenv('RUNNER_TEMP',tempfile.gettempdir())))
    base=private/'install';base.mkdir()
    for name in ('postgres','media','backups'):(base/name).mkdir()
    password=secrets.token_urlsafe(30);setup=secrets.token_urlsafe(36)
    values={'POSTGRES_DB':'lj_validation','POSTGRES_USER':'lj_validation','POSTGRES_PASSWORD':password,
        'SETUP_KEY':setup,'COOKIE_SECURE':'false','IMAGE_TAG':OLD_TAG,'POSTGRES_IMAGE':'postgres:17-alpine',
        'WEB_BIND_IP':'127.0.0.1','WEB_PORT':'0','DB_DATA_DIR':str(base/'postgres'),
        'MEDIA_DATA_DIR':str(base/'media'),'BACKUP_DATA_DIR':str(base/'backups')}
    env=base/'.env'
    def write_settings():
        env.write_text(''.join(k+'='+v+'\n' for k,v in values.items()));env.chmod(0o600)
    write_settings()
    project='lj-install-'+secrets.token_hex(5)
    started=[]
    try:
        require_unused_project(project);compose(project,env,'config','--quiet')
        started.append((project,env,None))
        compose(project,env,'up','-d','--pull','never','--wait','--wait-timeout','240')
        request=api(project,env)
        # Use the same cookie jar and CSRF-protected endpoint, without printing credentials.
        request('/api/setup/complete',{'username':'synthetic-install','password':password,'title':'Synthetic version upgrade'},
                extra_headers={'Authorization':'Bearer '+setup})
        request('/api/auth/login',{'username':'synthetic-install','password':password})
        old_ai=request('/api/admin/exchange/settings')
        ai_id=str(uuid.uuid4())
        request('/api/admin/exchange/settings',{'expected_revision':old_ai['revision'],'default_provider':ai_id,'providers':[{'id':ai_id,'name':'合成历史 AI 配置','kind':'openai','base_url':'https://synthetic.example/v1','model':'synthetic-old-model','key_env':'LJ_AI_KEY_SYNTHETIC_UPGRADE','enabled':False,'vision':True}],'rules':old_ai['rules']},method='PUT')
        saved_ai=request('/api/admin/exchange/settings')
        t=request('/api/admin/content/types',{'slug':'synthetic-upgrade-'+secrets.token_hex(5),'name':'合成旧类型',
            'fields':[{'kind':'short_text','name':'保留的旧字段','position':0}]})
        boundary='synthetic-'+secrets.token_hex(12)
        data=('--'+boundary+'\r\nContent-Disposition: form-data; name="file"; filename="synthetic.png"\r\nContent-Type: image/png\r\n\r\n').encode()+synthetic_png()+('\r\n--'+boundary+'--\r\n').encode()
        media=request('/api/admin/archive/media',data,content_type='multipart/form-data; boundary='+boundary)
        # Three distinct synthetic images exercise multi-image, shared and stale references.
        media_items=[media]
        for number,tint in enumerate(((88,121,180),(177,130,90)),2):
            image_bytes=synthetic_png(tint)
            upload_data=('--'+boundary+'\r\nContent-Disposition: form-data; name="file"; filename="synthetic-'+str(number)+'.png"\r\nContent-Type: image/png\r\n\r\n').encode()+image_bytes+('\r\n--'+boundary+'--\r\n').encode()
            media_items.append(request('/api/admin/archive/media',upload_data,content_type='multipart/form-data; boundary='+boundary))
        card={'id':str(uuid.uuid4()),'kind':'m','name':'合成旧电影','fields':{'review':'原评价'},'media_ids':[item['id'] for item in media_items[:2]]}
        cards=[card]
        for kind in ('l','f','s','g','t','h'):
            fields={'description':'旧值原样保留'} if kind in ('l','g') else {'review':'旧评价'} if kind in ('f','s') else {'transport_type':'高铁','departure':'重庆','destination':'成都','departure_station':'沙坪坝','departure_at':'2026-11-13T15:43+08:00','arrival_at':'2026-11-13T17:36+08:00','departure_zone':'Asia/Shanghai','arrival_zone':'Asia/Shanghai'}
            if kind=='h':fields={'lodging_type':'酒店','city':'合成旧城','address':'合成旧街1号','check_in':'2026-10-30','check_out':'2026-11-02','room_type':'合成旧房型','review':'原入住体验'}
            cards.append({'id':str(uuid.uuid4()),'kind':kind,'name':'合成历史卡片-'+kind,'fields':fields,'media_ids':[item['id'] for item in media_items[:2]]})
        legacy_notification={'enabled':False,'url_template':'https://notify.example.invalid/?content={content}','timezone':'Asia/Shanghai','time':'09:00','expected_revision':0}
        request('/api/admin/calendar/notification',legacy_notification,method='PUT')
        saved_notification=request('/api/admin/calendar/notification')
        event=request('/api/admin/calendar/events',{'name':'合成历史通知记录','rule':{'calendar':'solar','year':2026,'month':11,'day':13},'reminders':{'enabled':False}})
        log_id=str(uuid.uuid4())
        sql="INSERT INTO anniversary_reminders (id,anniversary_id,occurrence,\"offset\",channel,state,planned_at,attempted_at,sent_at,attempts,http_status,error) VALUES ('"+log_id+"','"+str(uuid.UUID(event['id']))+"','2026-11-13',0,'get:1','sent','2026-11-13 01:00:00+00','2026-11-13 01:00:01+00','2026-11-13 01:00:02+00',1,200,'')"
        compose(project,env,'exec','-T','db','psql','-v','ON_ERROR_STOP=1','-U','lj_validation','-d','lj_validation','-c',sql)
        old_logs=request('/api/admin/calendar/logs');assert len(old_logs)==1 and old_logs[0]['id']==log_id
        old_template=request('/api/admin/templates',{'slug':'synthetic-old-template-'+secrets.token_hex(5),'name':'合成历史旅行模板','fields':[],'modules':[{'id':str(uuid.uuid4()),'kind':'body'},{'id':str(uuid.uuid4()),'kind':'itinerary'}]})
        bound=request('/api/admin/content/records',{'type_id':old_template['type_id'],'schema_version':old_template['schema_version'],'title':'显式日常覆盖旧旅行模板','body':'保留旧模板及绑定','body_format':2,'display_date':'2026-11-22','status':'draft','values':{},'template':{'id':old_template['id'],'version':old_template['version']},'article':{'travel_enabled':False}})

        payload={'type_id':t['id'],'schema_version':t['revision'],'title':'合成 v5.1.13 文章','body_format':2,'marker_version':2,
            'body':('## 合成长篇游记\n\n'+('沿江步行、在车站记录旅途与心情。'*1000)+'\n\n')+'\n\n'.join(':::lj-entry-v1\n'+json.dumps(item,ensure_ascii=False)+'\n:::' for item in cards)+'\n','display_date':'2026-11-22',
            'status':'draft','values':{t['fields'][0]['id']:'原动态字段值'},'article':{'travel_enabled':True},
            'connections':{'media':[{'id':media['id'],'cover':True,'caption':'合成照片'}],'places':[],'links':[]},
            'life':{'start_date':'2026-11-22','end_date':'2026-11-22','activities':[{'id':str(uuid.uuid4()),'day':'2026-11-22','title':'原行程','media_ids':[media['id']]}]}}
        original=request('/api/admin/content/records',payload)
        def execute_fixture_sql(query):
            return compose(project,env,'exec','-T','db','psql','-v','ON_ERROR_STOP=1','-U','lj_validation','-d','lj_validation','-c',query)
        (shared, history_record, history_current, historic, trash_record, trashed, saved_appearance, typography, stale_record, stale_media)=seed_protected_media_fixture(request,execute_fixture_sql,payload,media_items)
        def stale_count(target_project,target_env):
            query="SELECT count(*) FROM record_body_media WHERE record_id='"+stale_record+"' AND media_id='"+stale_media+"'"
            return compose(target_project,target_env,'exec','-T','db','psql','-U','lj_validation','-d','lj_validation','-Atc',query).strip()
        assert stale_count(project,env)=='1'
        backup=json.loads(compose(project,env,'exec','--user','10001:10001','-T','maintenance','python','-m','app.backup','create').strip().splitlines()[-1])
        compose(project,env,'exec','--user','10001:10001','-T','maintenance','python','-m','app.backup','verify','--id',backup['id'])
        before=compose(project,env,'exec','-T','db','psql','-U','lj_validation','-d','lj_validation','-Atc','SELECT version_num FROM alembic_version').strip()
        assert before=='0022_lodging_cards'
        compose(project,env,'stop','web','api','maintenance')
        values['IMAGE_TAG']=args.image_tag;write_settings()
        compose(project,env,'up','-d','--pull','never','--wait','--wait-timeout','240')
        request=api(project,env);request('/api/auth/login',{'username':'synthetic-install','password':password})
        upgraded=request('/api/admin/content/records/'+original['id'])
        upgraded_ai=request('/api/admin/exchange/settings')
        for key in ('revision','default_provider','rules'):assert upgraded_ai[key]==saved_ai[key],key
        assert len(upgraded_ai['providers'])==len(saved_ai['providers'])==1
        for key,value in saved_ai['providers'][0].items():assert upgraded_ai['providers'][0][key]==value,key
        upgraded_notification=request('/api/admin/calendar/notification')
        for key in ('enabled','url_template','timezone','time','expected_revision'):assert upgraded_notification[key]==saved_notification[key],key
        assert upgraded_notification['method']=='GET' and upgraded_notification['headers']==[]
        assert request('/api/admin/calendar/logs')==old_logs
        assert request('/api/admin/templates/'+old_template['id'])==old_template
        bound_after=request('/api/admin/content/records/'+bound['id'])
        for key in ('id','type_id','template','body','article'):assert bound_after[key]==bound[key],key

        for key in ('id','type_id','schema_version','body','values','life','article','connections'):
            if key=='connections':assert_connections_preserved(original[key],upgraded[key])
            else:assert upgraded[key]==original[key],key
        assert request('/api/library-media/'+media['id']+'/original')==synthetic_png()
        assert request('/api/library-media/'+media_items[1]['id']+'/original')==synthetic_png((88,121,180))
        assert request('/api/admin/content/records/'+shared['id'])==shared
        assert_history_preserved(historic,request('/api/admin/recovery/history/'+history_record['id']+'/'+str(history_record['revision'])))
        assert request('/api/admin/recovery/trash/'+trash_record['id'])==trashed
        assert request('/api/admin/blog/appearance')==saved_appearance
        assert request('/api/blog/typography')==typography
        assert stale_count(project,env)=='1'
        defaults=request('/api/blog/card-image-defaults')
        assert defaults=={'values':{'l':'full','f':'full','m':'full','s':'full','g':'full','t':'hidden','h':'full'},'revision':0}
        assert all('image_display' not in item['fields'] for item in cards)
        # Restore an old revision only in this disposable fixture and check its image.
        recovered=request('/api/admin/recovery/history/'+history_record['id']+'/'+str(history_record['revision'])+'/restore',{'expected_revision':history_current['revision'],'confirmation':True,'scope':'content'})
        assert recovered['body']==history_record['body'] and recovered['status']=='draft'
        default=request('/api/admin/content/types/default-article',{})
        assert default['fields']==[] and default['active'] is True
        for enabled in (False,True):
            update={k:v for k,v in payload.items() if k!='type_id'}
            update['expected_revision']=upgraded['revision'];update['article']={'travel_enabled':enabled}
            upgraded=request('/api/admin/content/records/'+original['id'],update,method='PUT')
            assert_only_place_bindings_added(original['body'],upgraded['body'])
            for key in ('values','life'):assert upgraded[key]==original[key],key
            # Automatic place bindings add derived place connections only; media
            # and record links remain byte/identity equivalent.
            for key in ('media','links','incoming'):assert upgraded['connections'][key]==original['connections'][key],key
            assert upgraded['article']['travel_enabled'] is enabled
        # Exercise new lodging + actual HEIF conversion after the qualified
        # upgrade, then include both UUIDs in restart/backup/independent restore.
        from heif_samples import heif_sample
        raw_heif=heif_sample(orientation=6)
        upload_data=('--'+boundary+'\r\nContent-Disposition: form-data; name="file"; filename="synthetic-stay.HEIC"\r\nContent-Type: image/heic\r\n\r\n').encode()+raw_heif+('\r\n--'+boundary+'--\r\n').encode()
        stay_media=request('/api/admin/archive/media',upload_data,content_type='multipart/form-data; boundary='+boundary)
        assert stay_media['mime_type']=='image/jpeg' and (stay_media['width'],stay_media['height'])==(48,64)
        stay_bytes=request('/api/library-media/'+stay_media['id']+'/original')
        assert stay_bytes.startswith(b'\xff\xd8') and stay_bytes!=raw_heif
        stay_card={'id':str(uuid.uuid4()),'kind':'h','name':'合成升级后酒店','fields':{'city':'合成城市','address':'合成街1号','check_in':'2026-12-30','check_out':'2027-01-02','rating':'4.5','rating_scale':'5','image_display':'hidden'},'media_ids':[stay_media['id']]}
        stay=request('/api/admin/content/records',{**payload,'title':'合成升级后日常住宿','body':':::lj-entry-v1\n'+json.dumps(stay_card,ensure_ascii=False)+'\n:::','article':{'travel_enabled':False},'life':{},'connections':{'media':[],'places':[],'links':[]}})
        bound_stay=json.loads(stay['body'].splitlines()[1]);stay_pid=bound_stay['fields']['place_id']
        assert bound_stay['id']==stay_card['id'] and bound_stay['media_ids']==[stay_media['id']]
        assert stay['article']['travel_enabled'] is False
        stay_history=request('/api/admin/archive/places/'+stay_pid)['experience_history']
        assert stay_history['stay_count']==1 and stay_history['total_nights']==3
        compose(project,env,'restart');compose(project,env,'up','-d','--pull','never','--wait','--wait-timeout','240')
        request=api(project,env);request('/api/auth/login',{'username':'synthetic-install','password':password})
        assert request('/api/admin/content/records/'+original['id'])['body']==upgraded['body']
        assert request('/api/admin/content/records/'+stay['id'])['body']==stay['body']
        assert request('/api/library-media/'+stay_media['id']+'/original')==stay_bytes
        after=compose(project,env,'exec','-T','db','psql','-U','lj_validation','-d','lj_validation','-Atc','SELECT version_num FROM alembic_version').strip()
        assert before=='0022_lodging_cards' and after=='0023_resource_lifecycle'
        upgraded_backup=json.loads(compose(project,env,'exec','--user','10001:10001','-T','maintenance','python','-m','app.backup','create').strip().splitlines()[-1])
        compose(project,env,'exec','--user','10001:10001','-T','maintenance','python','-m','app.backup','verify','--id',upgraded_backup['id'])
        restore_base=private/'restore';restore_base.mkdir()
        for name in ('postgres','media','backups'):(restore_base/name).mkdir()
        restore_values={**values,'DB_DATA_DIR':str(restore_base/'postgres'),'MEDIA_DATA_DIR':str(restore_base/'media'),'BACKUP_DATA_DIR':str(base/'backups')}
        restore_env=restore_base/'.env';restore_env.write_text(''.join(k+'='+v+'\n' for k,v in restore_values.items()));restore_env.chmod(0o600)
        restore_override=private/'restore.yaml'
        restore_override.write_text(json.dumps({'services':{'maintenance':{'volumes':[str(base/'backups')+':/backups:ro',str(restore_base/'media')+':/data/media:rw']}}}))
        restore_project='lj-restore-'+secrets.token_hex(5)
        require_unused_project(restore_project);compose(restore_project,restore_env,'config','--quiet',override=restore_override)
        started.append((restore_project,restore_env,restore_override))
        compose(restore_project,restore_env,'up','-d','--pull','never','--wait','--wait-timeout','120','db',override=restore_override)
        compose(restore_project,restore_env,'run','--rm','--no-deps','-e','CONTAINER_ROLE=api','maintenance','python','-c','pass',override=restore_override)
        restore_output=compose(restore_project,restore_env,'run','--rm','--no-deps','maintenance','python','-m','app.backup','restore','--id',upgraded_backup['id'],'--confirm-empty-target',override=restore_override)
        restore_receipt=json.loads(restore_output.strip().splitlines()[-1])
        assert restore_receipt['database_restore']=='passed' and restore_receipt['media_restore']=='passed'
        compose(restore_project,restore_env,'up','-d','--pull','never','--wait','--wait-timeout','240',override=restore_override)
        restored_request=api(restore_project,restore_env)
        restored_request('/api/auth/login',{'username':'synthetic-install','password':password})
        assert restored_request('/api/admin/content/records/'+original['id'])['body']==upgraded['body']
        assert restored_request('/api/admin/content/records/'+shared['id'])==shared
        assert restored_request('/api/admin/content/records/'+stay['id'])['body']==stay['body']
        assert restored_request('/api/library-media/'+stay_media['id']+'/original')==stay_bytes
        restored_stays=restored_request('/api/admin/archive/places/'+stay_pid)['experience_history']
        assert restored_stays['stay_count']==1 and restored_stays['total_nights']==3
        assert_history_preserved(historic,restored_request('/api/admin/recovery/history/'+history_record['id']+'/'+str(history_record['revision'])))
        assert restored_request('/api/admin/recovery/trash/'+trash_record['id'])==trashed
        assert restored_request('/api/admin/blog/appearance')==saved_appearance
        assert restored_request('/api/blog/typography')==typography
        assert restored_request('/api/blog/card-image-defaults')==defaults
        assert restored_request('/api/library-media/'+media['id']+'/original')==synthetic_png()
        assert restored_request('/api/library-media/'+media_items[1]['id']+'/original')==synthetic_png((88,121,180))
        assert stale_count(restore_project,restore_env)=='1'
    finally:
        stop_projects(started)
    report={'image_tag':args.image_tag,'source_commit':source_commit,'synthetic_schema_upgrade':'passed','from_version':'5.1.13','to_version':'5.1.14',
        'new_lodging_heif_place_restart_and_restore':'passed','old_business_tar_sha256':OLD_TAR_SHA256,'schema_before':before,'schema_after':after,
        'old_image_config_digest':expected,'old_image_store_id':old_image_id,
        'old_ai_configuration_and_secret_references':'preserved','old_backup_created_and_verified':True,'existing_article_fields_cards_media_itinerary':'preserved',
        'new_default_type_and_travel_toggles':'passed','candidate_restart_persistence':'passed','legacy_get_notification_configuration_and_logs':'preserved','six_historical_card_kinds':'preserved','seven_historical_card_kinds':'preserved','old_template_binding_and_explicit_daily_mode':'preserved',
        'old_multi_image_and_shared_media':'preserved','old_revision_and_trash_media':'preserved','old_stale_index_identity':'preserved',
        'old_site_settings_and_custom_theme':'preserved','old_long_article':'preserved','legacy_missing_image_display':'preserved',
        'new_card_image_defaults':'passed','old_history_restore':'passed','upgraded_backup_and_independent_restore':'passed',
        'production_or_nas_accessed':False,'UPGRADE-001':'Not reproduced or claimed fixed'}
    args.output.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))


if __name__=='__main__':main()
