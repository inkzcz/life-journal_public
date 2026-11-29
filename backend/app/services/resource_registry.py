"""Inspect actual resource ownership before delete/disable. No snapshot rewriting."""
import hashlib,json,secrets
from sqlalchemy import select,delete,func
from fastapi import HTTPException
from ..models import now,Journal
from ..content_models import ContentType,ContentTypeVersion,FieldDefinition,VersionField,ContentRecord,RecordRevision
from ..template_models import ContentTemplate,TemplateVersion,RecordTemplate
from ..archive_models import MediaAsset,Place,MediaFolder
from ..tag_models import Tag,RecordTag,JournalTagIdentity
from ..blog_models import Section,SectionType,NavigationItem,SiteConfig
from ..v5_models import RecordMediaFolder,MediaArchiveRule,MediaArchivePlan,FoodContentType
from ..album_models import Album,AlbumPhoto
from .archive import write_lock
from .resource_usage import reference,usage_summary
from .resource_lifecycle import require_deletable

MODELS={'media':MediaAsset,'place':Place,'tag':Tag,'section':Section,'template':ContentTemplate,'type':ContentType,'field':FieldDefinition,'folder':MediaFolder,'album':Album,'rule':MediaArchiveRule}
NAMES={'media':'图片','place':'地点','tag':'标签','section':'栏目','template':'模板','type':'内容类型','field':'动态字段','folder':'逻辑文件夹','album':'手工相册','rule':'归档规则'}
STRUCTURAL={'type','template','field'}


def system(row,kind,source_kind=None,**extra):
    return {'id':str(row.id),'title':getattr(row,'name',kind),'kind':kind,'category':'system','active':False,
            'source_url':'/admin/resources/'+source_kind+'/'+str(row.id) if source_kind else '/admin/site',**extra}


def config_references(db,kind,identity):
    """Known display configuration only; never expose transport/AI credentials."""
    result=[]
    for cfg in db.scalars(select(SiteConfig).where(SiteConfig.key=='layout')):
        if not isinstance(cfg.value,dict):
            result.append(system(cfg,'站点布局无法解析',revision=cfg.revision));continue
        modules=cfg.value.get('modules',[])
        if not isinstance(modules,list):
            result.append(system(cfg,'站点模块集合无法解析',revision=cfg.revision));continue
        for module in modules:
            if not isinstance(module,dict):
                result.append(system(cfg,'站点模块无法解析',revision=cfg.revision));continue
            record_ids=module.get('record_ids',[])
            if not isinstance(record_ids,list):
                result.append(system(cfg,'站点模块文章集合无法解析',revision=cfg.revision));continue
            if kind=='media':
                from .resource_usage import markdown_media_ids
                text=module.get('text','')
                if not isinstance(text,str):
                    result.append(system(cfg,'站点模块文字无法解析',revision=cfg.revision));continue
                if module.get('kind')=='text' and identity in markdown_media_ids(text):
                    result.append(system(cfg,'首页文字模块图片',revision=cfg.revision,source_id=module.get('id')))
            present=(kind=='section' and module.get('section_id')==identity or kind=='type' and module.get('type_id')==identity or kind=='record' and identity in record_ids)
            if present:result.append(system(cfg,'首页模块：'+str(module.get('title') or module.get('kind') or '保留配置'),revision=cfg.revision,source_id=module.get('id')))
    return result


def _row(db,kind,identity):
    model=MODELS.get(kind)
    if model is None:raise HTTPException(404,'不支持的资源类型；不会猜测或删除其他表')
    row=db.get(model,identity)
    if row is None:raise HTTPException(404,'资源不存在')
    return row


def inspect_resource(db,kind,identity):
    row=_row(db,kind,identity);refs=[];owned={};name=getattr(row,'name',None) or getattr(row,'title',None) or getattr(row,'filename',None) or NAMES[kind]
    active=getattr(row,'active',getattr(row,'enabled',True));revision=getattr(row,'revision',None)
    data={key:getattr(row,key) for key in ('id','name','active','enabled','revision','updated_at','deleted_at','merged_into','parent_id','type_id') if hasattr(row,key)}
    if kind=='media':
        from .resource_usage import media_usage
        refs=media_usage(db,identity)
        data['purged_at']=row.purged_at;name=row.title or row.filename
    elif kind=='place':
        from .places import usages
        refs=usages(db,identity);data['branch_name']=row.branch_name
    elif kind=='tag':
        for record in db.scalars(select(ContentRecord).join(RecordTag,RecordTag.record_id==ContentRecord.id).where(RecordTag.tag_id==identity)):
            refs.append(reference(record,'标签关联'))
        for legacy in db.scalars(select(Journal).join(JournalTagIdentity,JournalTagIdentity.journal_id==Journal.id).where(JournalTagIdentity.tag_id==identity)).unique():
            refs.append({'id':'legacy-journal-'+str(legacy.id),'title':legacy.title,'kind':'旧版日记标签身份','category':'system','active':False,'source_url':'/admin/tags'})
        aliases=list(db.scalars(select(Tag).where(Tag.merged_into==identity)))
        for alias in aliases:refs.append(system(alias,'合并标签身份保留','tag'))
        owned['merged_aliases']=len(aliases)
    elif kind=='type':
        from .content import type_data
        data['schema']=type_data(db,row)
        for record in db.scalars(select(ContentRecord).where(ContentRecord.type_id==identity)):refs.append(reference(record,'内容类型'))
        for template in db.scalars(select(ContentTemplate).where(ContentTemplate.type_id==identity)):refs.append(system(template,'模板关联的类型','template'))
        for section in db.scalars(select(Section).join(SectionType,SectionType.section_id==Section.id).where(SectionType.type_id==identity)):refs.append(system(section,'栏目类型绑定','section'))
        for version in db.scalars(select(TemplateVersion).where(TemplateVersion.type_id==identity)):
            template=db.get(ContentTemplate,version.template_id)
            if template:refs.append(system(template,'模板版本解释依赖','template',revision=version.number))
        if db.get(FoodContentType,identity):refs.append(system(row,'美食内容类型索引配置','type'))
        owned={'schema_versions':db.scalar(select(func.count()).select_from(ContentTypeVersion).where(ContentTypeVersion.type_id==identity)),
               'field_identities':db.scalar(select(func.count()).select_from(FieldDefinition).where(FieldDefinition.type_id==identity))}
    elif kind=='template':
        from .templates import template_data
        data['schema']=template_data(db,row)
        for record in db.scalars(select(ContentRecord).join(RecordTemplate,RecordTemplate.record_id==ContentRecord.id).where(RecordTemplate.template_id==identity)):refs.append(reference(record,'模板绑定'))
        for binding in db.scalars(select(FoodContentType).where(FoodContentType.template_id==identity)):
            parent=db.get(ContentType,binding.type_id)
            if parent:refs.append(system(parent,'美食类型配置','type'))
        owned['template_versions']=db.scalar(select(func.count()).select_from(TemplateVersion).where(TemplateVersion.template_id==identity))
    elif kind=='field':
        from .content import fields_for
        parent=db.get(ContentType,row.type_id)
        current=next((f for f in fields_for(db,row.type_id,parent.revision) if f['id']==identity),None)
        name=current['name'] if current else '保留字段身份';active=bool(current and current['active']);revision=parent.revision
        data.update(parent_revision=parent.revision,current_field=current)
        for version in db.scalars(select(VersionField).where(VersionField.field_id==identity)):
            refs.append(system(parent,'不可变类型版本中的字段','type',revision=version.version))
        for record in db.scalars(select(ContentRecord)):
            bound=record.type_id==row.type_id and db.get(VersionField,(row.type_id,record.schema_version,identity)) is not None
            if bound or identity in record.values:refs.append(reference(record,'动态字段结构/值'))
    elif kind=='section':
        for nav in db.scalars(select(NavigationItem).where(NavigationItem.section_id==identity)):refs.append(system(nav,'站点导航'))
        for parent in db.scalars(select(ContentType).join(SectionType,SectionType.type_id==ContentType.id).where(SectionType.section_id==identity)):refs.append(system(parent,'栏目内容类型绑定','type'))
    elif kind=='folder':
        for child in db.scalars(select(MediaFolder).where(MediaFolder.parent_id==identity)):refs.append(system(child,'子文件夹','folder'))
        for media in db.scalars(select(MediaAsset).where(MediaAsset.folder_id==identity)):refs.append(system(media,'文件夹中的图片（含回收站）','media'))
        for record in db.scalars(select(ContentRecord).join(RecordMediaFolder,RecordMediaFolder.record_id==ContentRecord.id).where(RecordMediaFolder.folder_id==identity)):refs.append(reference(record,'文章专属文件夹'))
        for rule in db.scalars(select(MediaArchiveRule).where(MediaArchiveRule.parent_id==identity)):refs.append(system(rule,'归档规则的目标父目录','rule'))
    elif kind=='album':owned['photo_associations']=db.scalar(select(func.count()).select_from(AlbumPhoto).where(AlbumPhoto.album_id==identity))
    elif kind=='rule':
        for plan in db.scalars(select(MediaArchivePlan).where(MediaArchivePlan.rule_id==identity)):
            refs.append({'id':plan.id,'title':'已完成归档日志' if plan.completed else '待执行归档计划','kind':'归档计划保留的规则身份','category':'system','active':False,'source_url':'/admin/content','revision':plan.rule_revision})
    if kind in {'tag','type','template','field'}:
        for saved in db.scalars(select(RecordRevision).execution_options(yield_per=100)):
            snap=saved.snapshot
            if not isinstance(snap,dict):
                refs.append({'id':saved.record_id,'title':'历史来源无法解析','kind':'未知历史结构','category':'system','active':False,'revision':saved.number});continue
            collections={'tag':(('tag_ids',list),('tags',list)),'field':(('values',dict),('fields',list))}.get(kind,())
            if any(key in snap and not isinstance(snap[key],shape) for key,shape in collections):
                refs.append({'id':saved.record_id,'title':'历史来源无法解析','kind':'历史字段集合格式异常','category':'system','active':False,'revision':saved.number});continue
            uses=(kind=='tag' and (identity in snap.get('tag_ids',[]) or any(t.get('id')==identity for t in snap.get('tags',[]) if isinstance(t,dict))) or
                  kind=='type' and snap.get('type_id')==identity or
                  kind=='template' and isinstance(snap.get('template'),dict) and snap['template'].get('id')==identity or
                  kind=='field' and (identity in snap.get('values',{}) or any(f.get('id')==identity for f in snap.get('fields',[]) if isinstance(f,dict))))
            if uses:refs.append(reference(db.get(ContentRecord,saved.record_id),'历史修订中的'+NAMES[kind],history=True,revision=saved.number))
    if kind in {'section','type'}:refs.extend(config_references(db,kind,identity))
    state='purged' if data.get('purged_at') else 'deleted' if data.get('deleted_at') else 'merged' if data.get('merged_into') else 'active' if active else 'inactive'
    history_only=bool(refs) and all(r.get('category')=='history' for r in refs)
    can_delete=not refs or kind in {'media','place','tag'} and all(r.get('category') in ('history','inactive') for r in refs)
    if kind=='tag' and any(r.get('category')=='inactive' for r in refs):can_delete=False
    can_disable=kind in {'type','template','field','section','rule'} and bool(active)
    reason='历史恢复仍依赖不可变结构版本；不能删除其解释依据，可明确停用以保留旧数据。' if kind in STRUCTURAL and refs else '先解除或替换当前、回收站及其他真实依赖，再重新核验。' if refs else '无外部引用；只删除本资源及其专属元数据，不删除文章或共享媒体。'
    if state in ('deleted','purged','merged'):can_delete=False;can_disable=False
    canonical={'resource':data,'references':sorted((json.dumps(r,ensure_ascii=False,sort_keys=True,default=str) for r in refs)),'owned_metadata':owned}
    digest=hashlib.sha256(json.dumps(canonical,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()
    return {'format':'life-journal-resource-usage-v1','kind':kind,'resource':{'id':identity,'name':name,'state':state,'revision':revision},'references':refs,'usage_counts':usage_summary(refs),'owned_metadata':owned,'digest':digest,
            'actions':{'delete':can_delete,'disable':can_disable,'history_confirmation':history_only or any(r.get('category')=='history' for r in refs),'cleanup_stale':kind in {'media','place'} and any(r.get('category')=='inactive' for r in refs)},'reason':reason}


def mutate(db,kind,identity,digest,action,actor,*,allow_history=False,cleanup_stale=False):
    write_lock(db);info=inspect_resource(db,kind,identity)
    if not secrets.compare_digest(info['digest'],digest):raise HTTPException(409,{'message':'资源或引用已变化，请重新读取；未执行操作','references':info['references']})
    row=_row(db,kind,identity)
    if action=='disable':
        if not info['actions']['disable']:raise HTTPException(409,'此资源不支持停用或已经停用；未将停用伪装成删除')
        if kind=='type':
            from .content import type_data,save_version,fields_for
            from ..content_schemas import TypeCreate
            payload=type_data(db,row);previous=fields_for(db,row.id,row.revision);row.active=False;row.revision+=1
            save_version(db,row,TypeCreate.model_validate({k:payload[k] for k in ('slug','name','description','fields')}|{'active':False}),actor,previous=previous)
        elif kind in ('template','field'):
            from .templates import template_data,save_template
            from ..template_schemas import TemplateUpdate
            template=row if kind=='template' else db.scalar(select(ContentTemplate).where(ContentTemplate.type_id==row.type_id))
            if template:
                payload=template_data(db,template)
                if kind=='template':payload['active']=False
                else:
                    for item in payload['fields']:
                        if item['key']==identity:item['field'].update(active=False,required=False)
                data=TemplateUpdate.model_validate({k:payload[k] for k in ('slug','name','description','active','fields','modules','expected_type_revision')}|{'expected_revision':template.revision})
                save_template(db,data,actor,template)
            else:
                from .content import type_data,save_version,fields_for
                from ..content_schemas import TypeCreate
                parent=db.get(ContentType,row.type_id);payload=type_data(db,parent);previous=fields_for(db,parent.id,parent.revision)
                for item in payload['fields']:
                    if item['id']==identity:item.update(active=False,required=False)
                parent.revision+=1;save_version(db,parent,TypeCreate.model_validate({k:payload[k] for k in ('slug','name','description','active','fields')}),actor,previous=previous)
        elif kind=='section':row.active=False;row.revision+=1;row.updated_at=now()
        elif kind=='rule':row.enabled=False;row.revision+=1
        db.commit();return {'state':'disabled','kind':kind,'id':identity,'history_preserved':True}
    if action!='delete':raise HTTPException(422,'不支持的资源操作')
    if not info['actions']['delete']:raise HTTPException(409,{'message':info['reason'],'references':info['references']})
    if kind=='place':
        from .places import delete_place
        return delete_place(db,identity,row.revision,allow_history=allow_history,cleanup_stale=cleanup_stale)
    if kind=='media':
        from .resource_lifecycle import prune_proven_edges
        from .resource_usage import assert_media_unused
        if cleanup_stale:prune_proven_edges(db,'media',identity)
        assert_media_unused(db,identity,allow_history=allow_history);row.deleted_at=now();row.revision+=1
    elif kind=='tag':require_deletable(info['references'],allow_history=allow_history);row.deleted_at=now();row.updated_at=now()
    else:
        # Structural resources with any reference are never force-deleted merely
        # by setting allow_history. Only self-owned metadata can be removed.
        require_deletable(info['references'])
        if kind=='type':
            db.execute(delete(VersionField).where(VersionField.type_id==identity));db.execute(delete(FieldDefinition).where(FieldDefinition.type_id==identity));db.execute(delete(ContentTypeVersion).where(ContentTypeVersion.type_id==identity))
        elif kind=='template':db.execute(delete(TemplateVersion).where(TemplateVersion.template_id==identity))
        elif kind=='album':db.execute(delete(AlbumPhoto).where(AlbumPhoto.album_id==identity))
        db.delete(row)
    db.commit();return {'state':'deleted' if kind!='media' else 'trashed','kind':kind,'id':identity,'history_preserved':True}
