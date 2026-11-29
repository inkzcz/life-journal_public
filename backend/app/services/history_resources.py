"""Explicit recovery of unavailable resources into a NEW draft, never old history."""
from copy import deepcopy
import json,re
from fastapi import HTTPException
from ..archive_models import MediaAsset,Place
from ..tag_models import Tag
from .resource_usage import snapshot_media_ids
from .places import snapshot_places,canonical
from .experiences import entries


def scope_snapshot(snapshot,scope):
    result=deepcopy(snapshot)
    if scope!='full':
        result.pop('connections',None);result.pop('life',None)
    return result


def missing(db,snapshot,scope='content'):
    selected=scope_snapshot(snapshot,scope);result=[]
    for identity in sorted(snapshot_media_ids(selected)):
        row=db.get(MediaAsset,identity)
        if row is None or row.deleted_at:
            result.append({'kind':'media','id':identity,'name':row.title or row.filename if row else '历史图片',
                           'reason':'purged' if row is None or row.purged_at else 'trash','actions':['skip','replace'],
                           'note':'永久删除的原文件不能从历史文字恢复；可跳过或替换。' if row is None or row.purged_at else '图片在回收站；可先单独恢复图片，或明确跳过/替换。'})
    for identity in sorted(snapshot_places(selected)):
        row=db.get(Place,canonical(db,identity))
        if row is None or row.deleted_at or not row.active:
            result.append({'kind':'place','id':identity,'name':row.name if row else '历史地点',
                           'reason':'deleted' if row is None or row.deleted_at else 'inactive','actions':['skip','replace'],
                           'note':'解除关联保留卡片/经历文字；不复活已删除或停用地点。'})
    from .tags import resolve as resolve_tag
    for identity in sorted(set(selected.get('tag_ids',[]))):
        original=db.get(Tag,identity)
        row=resolve_tag(db,identity) if original else None
        if row is None or row.deleted_at:
            name=next((t['name'] for t in selected.get('tags',[]) if t.get('id')==identity),original.name if original else '历史标签')
            result.append({'kind':'tag','id':identity,'name':name,'reason':'deleted','actions':['skip','replace'],'note':'标签已删除；明确跳过或选择可用标签，不自动复活原身份。'})
    return result


def rewrite_media_text(source,mapping):
    """Recognized links/images only; preserve code, opaque nodes and UUID prose."""
    from .body_media import narrative_parser
    lines=source.splitlines(keepends=True);protected=set()
    for token in narrative_parser().parse(source):
        if token.type in ('fence','code_block','life_entry','private_media') and token.map:
            protected.update(range(*token.map))
    def rewrite(chunk):
        spans=[]
        def shield(match):
            spans.append(match[0]);return '\x00LJCODE'+str(len(spans)-1)+'\x00'
        chunk=re.sub(r'(?<![\\`])(`+)(?!`)([\s\S]*?)(?<!`)\1(?!`)',shield,chunk)
        for identity,target in mapping.items():
            url=r'(?:/api)?/library-media/'+re.escape(identity)+r'/(?:original|preview|thumbnail)(?:\?[^\s)\"\'<>]*)?'
            link=r'(!?)\[([^\]\n]*)\]\('+url+r'(?:[ \t]+(?:"[^"\n]*"|\'[^\'\n]*\'))?[ \t]*\)'
            if target:
                replace=lambda text:re.sub(r'(/library-media/)'+re.escape(identity)+r'(?=/)',lambda m:m[1]+target,text)
                chunk=re.sub(link,lambda m:replace(m[0]),chunk)
                chunk=re.sub(r'<[^>]*'+url+r'[^>]*>',lambda m:replace(m[0]),chunk,flags=re.I)
            else:
                chunk=re.sub(link,lambda m:'[已跳过不可用图片]' if m[1] else m[2],chunk)
                chunk=re.sub(r'<img\b[^>]*'+url+r'[^>]*>','[已跳过不可用图片]',chunk,flags=re.I)
                chunk=re.sub(r'<a\b[^>]*'+url+r'[^>]*>([^<]*)</a>',lambda m:m[1],chunk,flags=re.I)
        for index,text in enumerate(spans):chunk=chunk.replace('\x00LJCODE'+str(index)+'\x00',text)
        return chunk
    result=[];normal=[]
    for index,line in enumerate(lines):
        if index in protected:
            if normal:result.append(rewrite(''.join(normal)));normal=[]
            result.append(line)
        else:normal.append(line)
    if normal:result.append(rewrite(''.join(normal)))
    return ''.join(result)


def rewrite_place_marks(source,bindings,mapping):
    from .markdown_marks import parse,MARK,IDENTITY,UNLINKED
    from .marked_places import key
    bound={ref['source_key']:ref['place_id'] for ref in bindings};edits=[]
    for mark in parse(source).marks:
        pid=mark.get('place_id') or bound.get(key(mark,mark['region']))
        if pid not in mapping:continue
        raw=MARK.match(source,mark['offset'])
        if raw is None:raise HTTPException(409,'无法准确定位历史地点标记；原历史保留，请先核对源码')
        text=raw[0];tail=text[len(text.rstrip(' \t')):];core=text[:-len(tail)] if tail else text
        core=UNLINKED.sub('',IDENTITY.sub('',core)).rstrip()
        replacement=core+' {#place:'+(mapping[pid] or 'none')+'}'+tail
        edits.append((raw.start(),raw.end(),replacement))
    for start,end,value in sorted(edits,reverse=True):source=source[:start]+value+source[end:]
    return source


def resolve(db,snapshot,scope,choices):
    required=missing(db,snapshot,scope)
    wanted={(r['kind'],r['id']):r for r in required};selected={}
    for item in choices:
        key=(item.kind,str(item.id))
        if key in selected or key not in wanted:raise HTTPException(422,'恢复资源选择重复或不属于本次缺失清单，请重新读取')
        target=str(item.target_id) if item.target_id else None
        if target:
            row=db.get({'media':MediaAsset,'place':Place,'tag':Tag}[item.kind],target)
            if row is None or row.deleted_at or (item.kind=='place' and not row.active) or (item.kind=='tag' and row.merged_into):raise HTTPException(409,'替换资源已不可用，请重新选择；原文与历史未修改')
        selected[key]=target
    if set(selected)!=set(wanted):raise HTTPException(409,{'code':'history-resource-resolution','message':'请逐项选择跳过/解除关联或替换；不会静默丢弃或复活资源','missing_resources':required})
    if not required:return deepcopy(snapshot),[]
    result=deepcopy(snapshot);medias={key[1]:target for key,target in selected.items() if key[0]=='media'};places={key[1]:target for key,target in selected.items() if key[0]=='place'}
    notes=['已按本次明确选择处理不可用资源，原始历史修订保持不变。']
    if 'tag_ids' in result:result['tag_ids']=list(dict.fromkeys(target for identity in result['tag_ids'] if (target:=selected.get(('tag',identity),identity)) is not None))
    result['body']=rewrite_place_marks(result.get('body',''),result.get('marked_places',[]),places)
    def media_ids(values):return list(dict.fromkeys(target for identity in values if (target:=medias.get(identity,identity)) is not None))
    if result.get('body_format',1)==2:
        from .body_media import narrative_parser
        lines=result.get('body','').splitlines(keepends=True);edits=[]
        for token in narrative_parser().parse(result.get('body','')):
            if token.type not in ('private_media','life_entry'):continue
            data=deepcopy(token.meta);start,end=token.map
            if token.type=='private_media':
                target=medias.get(data['id'],data['id'])
                if target is None:
                    edits.append((start,end,'[已跳过不可用图片]\n'));continue
                data['id']=target
            else:
                data['media_ids']=media_ids(data['media_ids']);pid=data['fields'].get('place_id')
                if pid in places:
                    target=places[pid]
                    for key in ('place_id','place_resolution','place_request_id'):data['fields'].pop(key,None)
                    if target is None:data['fields']['place_unlinked']='true'
                    else:
                        row=db.get(Place,target);data['fields'].pop('place_unlinked',None);data['fields']['place_id']=target;data['name']=row.name
                        for key in ('city','region','address'):data['fields'][key]=getattr(row,key)
                        if row.branch_name:data['fields']['branch_name']=row.branch_name
            if data==token.meta:continue
            original=lines[start+1];padding=original[:len(original)-len(original.lstrip())];ending='\r\n' if original.endswith('\r\n') else '\n'
            replacement=''.join(lines[start:start+1])+padding+json.dumps(data,ensure_ascii=False,separators=(',',':'))+ending+''.join(lines[start+2:end])
            edits.append((start,end,replacement))
        for start,end,value in sorted(edits,reverse=True):lines[start:end]=[value]
        result['body']=''.join(lines)
    result['body']=rewrite_media_text(result.get('body',''),medias)
    for field in result.get('fields',[]):
        key=field.get('id');value=result.get('values',{}).get(key)
        if field.get('kind')=='markdown' and isinstance(value,str):result['values'][key]=rewrite_media_text(value,medias)
    # Bindings in the new draft only. Immutable snapshots and FK identities stay.
    result['marked_places']=[{**ref,'place_id':places.get(ref['place_id'],ref['place_id'])} for ref in result.get('marked_places',[]) if places.get(ref['place_id'],ref['place_id']) is not None]
    if scope=='full':
        con=result.get('connections',{})
        con['media']=[{**ref,'id':medias.get(ref['id'],ref['id'])} for ref in con.get('media',[]) if medias.get(ref['id'],ref['id']) is not None]
        con['media']=list({ref['id']:ref for ref in reversed(con['media'])}.values())[::-1]
        con['places']=[{**ref,'id':places.get(ref['id'],ref['id'])} for ref in con.get('places',[]) if places.get(ref['id'],ref['id']) is not None]
        life=result.get('life',{})
        life['photos']=[{**p,'media_id':medias.get(p['media_id'],p['media_id']),'place_id':places.get(p.get('place_id'),p.get('place_id'))} for p in life.get('photos',[]) if medias.get(p['media_id'],p['media_id']) is not None]
        for item in life.get('activities',[]):
            item['media_ids']=media_ids(item.get('media_ids',[]))
            if item.get('place_id') in places:item['place_id']=places[item['place_id']]
    return result,notes
