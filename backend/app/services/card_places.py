"""Transactional, source-authored place identity for location, meal and stay cards.

Called only while the article holds the existing archive writer lock. No GET or
cancelled dialog creates a place, and shared place facts/history are never edited.
"""
import json
import uuid
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import undefer_group
from ..archive_models import Place,PlaceAlias,ResourceReferenceAudit
from ..content_models import RecordRevision
from .places import canonical,norm
from .experiences import entries,parser
KINDS={'l':('地点',{'','地点','地区','城市','region','city'}),'f':('餐厅',{'餐厅','美食','restaurant','food'}),'h':('住宿',{'住宿','酒店','民宿','公寓','青旅','其他','hotel','lodging'})}


def resolve(db,record):
    if record.body_format!=2 or record.deleted_at:return
    relevant=[v for v in entries(record.body,published=record.status=='published') if v['kind'] in KINDS]
    if not relevant:return
    prior=db.scalar(select(RecordRevision).where(RecordRevision.record_id==record.id,RecordRevision.number==record.revision-1))
    old={e['id']:e for e in entries(prior.snapshot.get('body',''))} if prior and prior.snapshot.get('body_format')==2 else {}
    aliases=set(db.scalars(select(PlaceAlias.source_id)));catalog={}
    for place in db.scalars(select(Place).options(undefer_group('place_lifecycle'))):
        if place.id not in aliases and place.deleted_at is None:catalog.setdefault(norm(place.name),[]).append(place)
    deleted=[r.value for r in db.scalars(select(ResourceReferenceAudit).where(ResourceReferenceAudit.key.like('dp:%')))];changes={};intents={}
    for value in relevant:
        fields=dict(value['fields']);previous=old.get(value['id']);pid=fields.get('place_id');decision=fields.get('place_resolution','')
        if fields.get('place_unlinked')=='true' and not pid:continue
        def conflict(message):
            candidates=[{key:getattr(p,key) for key in ('id','name','branch_name','city','region','address','category','active')} for p in catalog.get(norm(value['name']),[])]
            prior_id=previous['fields'].get('place_id') if previous else fields.get('place_id')
            original=db.get(Place,canonical(db,prior_id)) if prior_id else None
            before=previous or {'name':original.name if original else '', 'fields':{k:getattr(original,k) if original else '' for k in ('branch_name','city','region','address')}}
            changes=[{'field':'name','before':before['name'],'after':value['name']}] if norm(before['name'])!=norm(value['name']) else []
            changes.extend({'field':key,'before':before['fields'].get(key,'') or '','after':fields.get(key,'')} for key in ('branch_name','city','region','address') if norm(before['fields'].get(key,''))!=norm(fields.get(key,'')))
            label={'l':'地点','f':'美食','h':'住宿'}[value['kind']]
            raise HTTPException(422,{'message':message+'（'+label+'：'+value['name']+'）；当前草稿保留，请选择具体地点或明确创建新身份','code':'card-place-identity','entry_id':value['id'],'entry_name':value['name'],'entry_kind':value['kind'],'entry_kind_name':label,'original_place':{key:getattr(original,key) for key in ('id','name','branch_name','city','region','address')} if original else None,'changed_fields':changes,'actions':['locate','select_existing','create_new'],'candidates':candidates[:50]})
        if any(len(fields.get(key,''))>limit for key,limit in [('branch_name',200),('country',100),('city',100),('region',100),('address',500),('place_category',100)]):conflict('地点基础信息超过长度限制')
        token=fields.get('place_request_id')
        if not pid and token and token in intents:
            same=db.get(Place,intents[token])
            if norm(value['name'])!=norm(same.name) or any(fields.get(k) and norm(fields[k])!=norm(getattr(same,k)) for k in ('branch_name','city','region','address')):conflict('同一次地点选择出现冲突信息')
            pid=same.id
        fresh_intent=decision=='new' and previous and token!=previous['fields'].get('place_request_id')
        if not pid and previous and previous['fields'].get('place_id') and not fresh_intent:
            unchanged=norm(value['name'])==norm(previous['name']) and all(norm(fields.get(k,''))==norm(previous['fields'].get(k,'')) for k in ('branch_name','city','region','address'))
            if not unchanged and decision!='selected':conflict('旧卡片身份信息改变，需要明确选择地点')
            if unchanged:pid=previous['fields']['place_id']
        if pid:
            place=db.get(Place,canonical(db,pid))
            if not place or place.deleted_at:conflict('关联地点不存在，不会自动复活')
            if decision=='selected' and (norm(value['name'])!=norm(place.name) or any(fields.get(k) and norm(fields[k])!=norm(getattr(place,k)) for k in ('branch_name','city','region','address'))):conflict('选择地点后身份信息再次改变，需要重新选择')
            old_id=previous['fields'].get('place_id') if previous else None
            if not place.active and (not old_id or canonical(db,old_id)!=place.id):conflict('不能新增停用地点关联')
            if previous and old_id and canonical(db,old_id)==place.id and decision!='selected':
                if value['name']!=previous['name'] and norm(value['name'])!=norm(place.name):conflict('名称改变，需要重新确认地点身份')
                if fields.get('branch_name','')!=previous['fields'].get('branch_name','') and norm(fields.get('branch_name'))!=norm(place.branch_name):conflict('分店信息改变，需要重新确认地点身份')
                for key in ('branch_name','city','region','address'):
                    if fields.get(key,'')!=previous['fields'].get(key,'') and fields.get(key) and norm(fields[key])!=norm(getattr(place,key)):conflict('地址或地区改变，需要重新确认地点身份')
        else:
            category,allowed=KINDS[value['kind']];named=[p for p in catalog.get(norm(value['name']),[]) if value['kind']=='l' or norm(p.category) in allowed|{'','地点'}]
            facts={key:norm(fields.get(key,'')) for key in ('branch_name','city','region','address') if fields.get(key,'').strip()}
            possible=[p for p in named if all(norm(getattr(p,k))==v for k,v in facts.items())]
            if decision!='new':
                if any(row.get('name')==norm(value['name']) and (not facts.get('city') or not row.get('city') or facts['city']==row['city']) for row in deleted):conflict('同名地点已删除，不会自动复活')
                if named and not facts:conflict('仅凭名称无法安全匹配地点')
                if len(possible)>1:conflict('存在同名地点或门店')
                if possible and not possible[0].active:conflict('匹配地点已停用')
                if possible and possible[0].address and not facts.get('address') and not facts.get('branch_name'):conflict('门店地址未明确，需要补充或选择地点')
                if named and not possible and not (facts.get('branch_name') and all(p.branch_name and norm(p.branch_name)!=facts['branch_name'] for p in named)) and (not facts.get('city') or any(not p.city or norm(p.city)==facts['city'] for p in named)):conflict('同名地点地址冲突')
            place=possible[0] if possible and decision!='new' else None
            if place is None:
                place=Place(id=str(uuid.uuid4()),name=value['name'],branch_name=fields.get('branch_name','').strip() or None,category=fields.get('lodging_type','酒店') if value['kind']=='h' else category,country=fields.get('country',''),city=fields.get('city',''),region=fields.get('region',''),address=fields.get('address',''),notes='',active=True,revision=1)
                db.add(place);db.flush();catalog.setdefault(norm(place.name),[]).append(place)
        fields['place_id']=place.id;fields.pop('place_resolution',None)
        if token:intents[token]=place.id
        if fields!=value['fields']:changes[value['id']]={**value,'fields':fields}
    if changes:
        lines=record.body.splitlines(keepends=True)
        for token in parser().parse(record.body):
            if token.type!='life_entry' or token.meta['id'] not in changes:continue
            at=token.map[0]+1;line=lines[at];pad=line[:len(line)-len(line.lstrip())];end='\r\n' if line.endswith('\r\n') else '\n' if line.endswith('\n') else ''
            lines[at]=pad+json.dumps(changes[token.meta['id']],ensure_ascii=False,separators=(',',':'))+end
        record.body=''.join(lines);db.flush()
