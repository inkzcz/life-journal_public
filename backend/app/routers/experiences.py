"""Private topic views of the existing published article graph."""
from typing import Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, cast, String
from sqlalchemy.orm import defer
from ..dependencies import db_dep, current_user
from ..experience_models import Experience
from ..content_models import ContentRecord
from ..services.blog import readable
router = APIRouter(prefix='/api/experiences', dependencies=[Depends(current_user)])

@router.get('')
def listing(kind:Literal['l','f','m','s','g','t','h'], page:int=Query(1,ge=1,le=100000), transport_type:str=Query('',max_length=100), view:Literal['experiences','branches','names']='experiences', group_by:Literal['branches','names']='names', group_key:str=Query('',max_length=64,pattern=r'^(?:[a-f0-9]{64})?$'), search:str=Query('',max_length=200), city:str=Query('',max_length=100), sort:Literal['newest','oldest','name']='newest', db=Depends(db_dep)):
    q=select(Experience,ContentRecord).options(defer(ContentRecord.body),defer(ContentRecord.values)).join(ContentRecord,ContentRecord.id==Experience.record_id).where(Experience.active.is_(True),Experience.kind==kind,ContentRecord.id.in_(readable().with_only_columns(ContentRecord.id)))
    if transport_type:q=q.where(Experience.fields['transport_type'].as_string()==transport_type)
    if view!='experiences' or group_key or kind=='h':
        if kind not in ('h','f','l') and (view!='experiences' or group_key):
            from fastapi import HTTPException
            raise HTTPException(422,'此专题不支持地点聚合')
        from ..services.place_aggregation import place_facts,source_entries,summarize,group_key as identity_key
        rows=db.execute(q.order_by(Experience.record_id,Experience.position)).all()
        sources=source_entries(db,{r.id for e,r in rows})
        valid=[(e,r,sources.get(r.id,{}).get(e.id)) for e,r in rows]
        valid=[(e,r,entry) for e,r,entry in valid if entry and entry['kind']==kind]
        places=place_facts(db,{entry['fields']['place_id'] for e,r,entry in valid if entry['fields'].get('place_id')})
        facts=[]
        for e,r,entry in valid:
            fields=entry['fields'];place=places.get(fields.get('place_id'))
            if search and search.casefold() not in ' '.join(str(v or '') for v in [entry['name'],r.title,fields.get('branch_name'),fields.get('city'),fields.get('address'),*(place.values() if place else [])]).casefold():continue
            if city and (fields.get('city') or (place.get('city') if place else ''))!=city:continue
            facts.append({'id':e.id,'record_id':r.id,'kind':kind,'name':entry['name'],'place':place,'city':fields.get('city') or (place.get('city') if place else ''),'fields':fields,'day':fields.get('check_in') if kind=='h' else fields.get('date'),'_row':(e,r,entry)})
        if group_key:facts=[f for f in facts if identity_key(f,group_by)==group_key]
        summary={'experience_count':len(facts),'place_count':len({f['place']['id'] for f in facts if f['place']})}
        if view!='experiences':
            groups=summarize(facts,view,sort)
            return {'items':[],'groups':groups[(page-1)*24:page*24],'total':len(groups),'page':page,'page_size':24,'summary':summary,'view':view}
        if sort=='name':facts.sort(key=lambda f:(f['name'],f['record_id'],f['id']))
        else:facts.sort(key=lambda f:(f['day'] or f['_row'][1].display_date.isoformat(),f['record_id'],f['id']),reverse=sort!='oldest')
        return {'items':[{'id':e.id,'kind':e.kind,'name':entry['name'],'fields':entry['fields'],'media_ids':entry['media_ids'],'place':f['place'],'record_id':r.id,'record_title':r.title,'display_date':r.display_date.isoformat(),'anchor':'entry-'+e.id} for f in facts[(page-1)*24:page*24] for e,r,entry in [f['_row']]],'total':len(facts),'page':page,'page_size':24,'summary':summary,'view':view}
    total=db.scalar(select(func.count()).select_from(q.subquery()))
    # ISO calendar date projection is portable between PostgreSQL and SQLite.
    day=func.coalesce(func.nullif(Experience.fields['check_in'].as_string(),''),func.nullif(Experience.fields['date'].as_string(),''),func.nullif(func.substr(Experience.fields['departure_at'].as_string(),1,10),''),cast(ContentRecord.display_date,String))
    rows=db.execute(q.order_by(day.desc(),Experience.record_id,Experience.position).offset((page-1)*24).limit(24))
    return {'items':[{'id':e.id,'kind':e.kind,'name':e.name,'fields':{k:v for k,v in e.fields.items() if k!='media_ids'},'media_ids':e.fields.get('media_ids',[]),'record_id':r.id,'record_title':r.title,'display_date':r.display_date.isoformat(),'anchor':'entry-'+e.id} for e,r in rows], 'total':total,'page':page,'page_size':24}

@router.get('/trips')
def trips(page:int=Query(1,ge=1,le=100000),db=Depends(db_dep)):
    from ..services.record_mode import travel_expression
    from ..services.blog import page_records
    q=readable().where(travel_expression(db))
    return page_records(db,q,page,24)

@router.get('/places')
def places(page:int=Query(1,ge=1,le=100000),db=Depends(db_dep)):
    from ..archive_models import Place,RecordPlace
    q=select(Place).where(Place.id.in_(select(RecordPlace.place_id).where(RecordPlace.record_id.in_(readable().with_only_columns(ContentRecord.id)))))
    total=db.scalar(select(func.count()).select_from(q.subquery()))
    return {'items':[{'id':p.id,'name':p.name,'branch_name':p.branch_name,'city':p.city,'region':p.region,'records':[{'id':rid,'title':title} for rid,title in db.execute(readable().with_only_columns(ContentRecord.id,ContentRecord.title).join(RecordPlace,RecordPlace.record_id==ContentRecord.id).where(RecordPlace.place_id==p.id).limit(50))]} for p in db.scalars(q.order_by(Place.name,Place.id).offset((page-1)*24).limit(24))],'total':total,'page':page,'page_size':24}
