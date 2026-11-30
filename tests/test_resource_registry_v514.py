"""Actual FKs and immutable versions determine delete vs disable; synthetic only."""
import copy,uuid
from sqlalchemy import select,func
from test_content import client,make_type,record_payload,write,field
from test_api import csrf,SessionLocal
from test_templates import create as template,record as template_record
from test_archive import upload
from app.content_models import ContentType,ContentTypeVersion,FieldDefinition,VersionField,ContentRecord,RecordRevision
from app.template_models import ContentTemplate,TemplateVersion
from app.archive_models import MediaAsset
R='/api/admin/resources/'


def inspect(c,kind,id):
    response=c.get(R+kind+'/'+id);assert response.status_code==200,response.text;return response.json()


def act(c,kind,id,info,action='delete',**flags):
    return c.post(R+kind+'/'+id+'/'+action,headers=csrf(c),json={'expected_digest':info['digest'],'confirmation':True,**flags})


def test_unused_type_deletes_only_self_owned_metadata_and_preserves_other_types(client):
    own=make_type(client,[field()]);other=make_type(client)
    info=inspect(client,'type',own['id']);assert info['actions']['delete'] and not info['references']
    assert info['owned_metadata']=={'schema_versions':1,'field_identities':1}
    response=act(client,'type',own['id'],info);assert response.status_code==200,response.text
    with SessionLocal() as db:
        assert db.get(ContentType,own['id']) is None and db.get(ContentType,other['id']) is not None
        for model in (ContentTypeVersion,FieldDefinition,VersionField):assert db.scalar(select(func.count()).select_from(model).where(model.type_id==own['id']))==0


def test_current_history_and_structural_versions_cannot_be_forced_deleted(client):
    type_=make_type(client,[field()]);fid=type_['fields'][0]['id']
    created=write(client,'/records',record_payload(type_,values={fid:'合成原值'})).json()
    with SessionLocal() as db:before=copy.deepcopy(db.get(RecordRevision,(created['id'],1)).snapshot)
    for kind,id in [('type',type_['id']),('field',fid)]:
        info=inspect(client,kind,id);assert not info['actions']['delete'] and info['actions']['disable']
        assert info['usage_counts']['current']==1 and info['usage_counts']['history']==1
        response=act(client,kind,id,info,allow_history=True,cleanup_stale=True);assert response.status_code==409,response.text
    info=inspect(client,'field',fid);disabled=act(client,'field',fid,info,'disable');assert disabled.status_code==200,disabled.text
    latest=client.get('/api/admin/content/types/'+type_['id']).json()
    assert latest['fields'][0]['active'] is False and latest['fields'][0]['required'] is False
    after=client.get('/api/admin/content/records/'+created['id']).json();assert (after['body'],after['values'],after['revision'],after['schema_version'])==(created['body'],created['values'],created['revision'],created['schema_version'])
    with SessionLocal() as db:assert db.get(RecordRevision,(created['id'],1)).snapshot==before


def test_template_history_requires_retention_and_disable_keeps_readable_record(client):
    template_=template(client);created=template_record(client,template_)
    info=inspect(client,'template',template_['id']);assert info['usage_counts']['current']==1 and info['usage_counts']['history']==1
    assert act(client,'template',template_['id'],info,allow_history=True).status_code==409
    result=act(client,'template',template_['id'],info,'disable');assert result.status_code==200,result.text
    assert client.get('/api/blog/records/'+created['id']).status_code==200
    after=client.get('/api/admin/content/records/'+created['id']).json();assert after['body']==created['body'] and after['template']['version']==created['template']['version']
    with SessionLocal() as db:
        assert db.get(ContentTemplate,template_['id']).active is False
        assert db.get(TemplateVersion,(template_['id'],1)) is not None


def test_unused_template_deletes_its_versions_without_deleting_the_associated_type(client):
    own=template(client);info=inspect(client,'template',own['id']);assert info['actions']['delete']
    response=act(client,'template',own['id'],info);assert response.status_code==200,response.text
    with SessionLocal() as db:
        assert db.get(ContentTemplate,own['id']) is None and db.get(ContentType,own['type_id']) is not None
        assert db.scalar(select(func.count()).select_from(TemplateVersion).where(TemplateVersion.template_id==own['id']))==0


def test_album_delete_only_removes_its_photo_associations(client):
    media=upload(client).json();response=client.post('/api/admin/photo-albums',headers=csrf(client),json={'name':'合成相册','media_ids':[media['id']],'cover_id':media['id']});assert response.status_code==200,response.text
    album=response.json();info=inspect(client,'album',album['id']);assert info['owned_metadata']['photo_associations']==1 and info['actions']['delete']
    assert act(client,'album',album['id'],info).status_code==200
    assert client.get('/api/library-media/'+media['id']+'/preview').status_code==200
    with SessionLocal() as db:assert db.get(MediaAsset,media['id']).deleted_at is None


def test_digest_cas_and_real_csrf_are_not_replaced_by_click_acknowledgement(client):
    type_=make_type(client);info=inspect(client,'type',type_['id'])
    payload={'expected_digest':info['digest'],'confirmation':True}
    assert client.post(R+'type/'+type_['id']+'/delete',json=payload).status_code==403
    assert client.post(R+'type/'+type_['id']+'/delete',headers=csrf(client),json={**payload,'confirmation':'true'}).status_code==422
    with SessionLocal() as db:db.get(ContentType,type_['id']).name='合成并发改名';db.commit()
    response=act(client,'type',type_['id'],info);assert response.status_code==409,response.text
    with SessionLocal() as db:assert db.get(ContentType,type_['id']).name=='合成并发改名'


def test_malformed_layout_is_a_protected_dependency_not_a_delete_bypass(client):
    from app.blog_models import SiteConfig
    type_=make_type(client)
    with SessionLocal() as db:
        existing=db.scalar(select(SiteConfig).where(SiteConfig.key=='layout'))
        before=copy.deepcopy(existing.value) if existing else None
        if existing is None:
            existing=SiteConfig(id=str(uuid.uuid4()),key='layout',value={'modules':None});db.add(existing)
        else:existing.value={'modules':None}
        db.commit();config_id=existing.id
    try:
        info=inspect(client,'type',type_['id'])
        assert info['usage_counts']['system']==1 and not info['actions']['delete']
        assert act(client,'type',type_['id'],info,allow_history=True).status_code==409
    finally:
        with SessionLocal() as db:
            config=db.get(SiteConfig,config_id)
            if before is None:db.delete(config)
            else:config.value=before
            db.commit()


def test_malformed_history_collection_preserves_resource_and_snapshot(client):
    type_=make_type(client);created=write(client,'/records',record_payload(type_)).json()
    from app.tag_models import Tag
    tag_id=str(uuid.uuid4())
    with SessionLocal() as db:
        db.add(Tag(id=tag_id,name='合成历史边界标签',normalized_name='合成历史边界标签'))
        saved=db.get(RecordRevision,(created['id'],1));before=copy.deepcopy(saved.snapshot)
        saved.snapshot={**before,'tag_ids':None};db.commit()
    try:
        info=inspect(client,'tag',tag_id)
        assert info['usage_counts']['system']==1 and not info['actions']['delete']
        assert act(client,'tag',tag_id,info,allow_history=True).status_code==409
        with SessionLocal() as db:assert db.get(RecordRevision,(created['id'],1)).snapshot['tag_ids'] is None
    finally:
        with SessionLocal() as db:db.get(RecordRevision,(created['id'],1)).snapshot=before;db.commit()


def test_layout_markdown_media_and_featured_article_protect_real_sources(client):
    from app.blog_models import SiteConfig
    from test_recovery import deleted,action
    media=upload(client).json();type_=make_type(client);record=write(client,'/records',record_payload(type_)).json()
    with SessionLocal() as db:
        existing=db.scalar(select(SiteConfig).where(SiteConfig.key=='layout'))
        before=copy.deepcopy(existing.value) if existing else None
        value={'modules':[{'id':str(uuid.uuid4()),'kind':'text','text':'![合成图片](/api/library-media/'+media['id']+'/preview)'},{'id':str(uuid.uuid4()),'kind':'featured','record_ids':[record['id']],'enabled':False}]}
        if existing is None:existing=SiteConfig(id=str(uuid.uuid4()),key='layout',value=value);db.add(existing)
        else:existing.value=value
        db.commit();config_id=existing.id
    try:
        info=inspect(client,'media',media['id']);assert info['usage_counts']['system']==1 and not info['actions']['delete']
        assert act(client,'media',media['id'],info).status_code==409
        trashed=deleted(client,record);result=action(client,[trashed],'purge').json()['items'][0]
        assert result['status']==409
        with SessionLocal() as db:assert db.get(ContentRecord,record['id']) is not None and db.get(MediaAsset,media['id']).deleted_at is None
    finally:
        with SessionLocal() as db:
            config=db.get(SiteConfig,config_id)
            if before is None:db.delete(config)
            else:config.value=before
            db.commit()


def test_tag_alias_is_a_real_identity_dependency_not_disposable_owned_metadata(client):
    from app.tag_models import Tag
    target_id,alias_id=str(uuid.uuid4()),str(uuid.uuid4())
    with SessionLocal() as db:
        db.add(Tag(id=target_id,name='合成目标标签',normalized_name='合成目标标签-'+target_id));db.flush()
        db.add(Tag(id=alias_id,name='合成旧别名',normalized_name='合成旧别名-'+alias_id,merged_into=target_id));db.commit()
    info=inspect(client,'tag',target_id)
    assert info['usage_counts']['system']==1 and not info['actions']['delete']
    assert act(client,'tag',target_id,info,allow_history=True).status_code==409
    assert client.delete('/api/admin/tags/'+target_id,headers=csrf(client)).status_code==409
    usage=client.get('/api/admin/tags/'+target_id+'/usage').json();assert usage['can_delete_everywhere'] is False
    response=client.post('/api/admin/tags/'+target_id+'/delete-everywhere',headers=csrf(client),json={'name':'合成目标标签','confirmation_token':usage['confirmation_token'],'allow_history':True});assert response.status_code==409
    with SessionLocal() as db:assert db.get(Tag,alias_id).merged_into==target_id and db.get(Tag,target_id).deleted_at is None
