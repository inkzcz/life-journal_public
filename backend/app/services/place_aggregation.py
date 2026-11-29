"""Display-only grouping over complete filtered facts; never merges identities."""
import hashlib,json,unicodedata
from datetime import date
from decimal import Decimal,InvalidOperation


def normalized(value):return ' '.join(unicodedata.normalize('NFKC',value or '').casefold().split())


def category_key(value):
    value=normalized(value)
    return {'餐厅':'food','美食':'food','restaurant':'food','food':'food','酒店':'lodging','住宿':'lodging','hotel':'lodging','lodging':'lodging'}.get(value,value)


def group_key(fact,view):
    place=fact.get('place')
    # Unknown/missing identity is its own readable experience, never a fabricated
    # place UUID or a name-only inferred merge with an existing establishment.
    if not place:identity=['unbound',fact['record_id'],fact['id']]
    elif view=='branches':identity=['place',place['id']]
    elif not category_key(place.get('category')):identity=['unknown-category',place['id']]
    else:identity=['name',normalized(place['name']),category_key(place.get('category'))]
    return hashlib.sha256(json.dumps(identity,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def valid_day(value):
    try:return date.fromisoformat(value).isoformat() if value else None
    except (ValueError,TypeError):return None


def stay_nights(fields):
    start,end=valid_day(fields.get('check_in')),valid_day(fields.get('check_out'))
    return (date.fromisoformat(end)-date.fromisoformat(start)).days if start and end and end>=start else None


def summarize(facts,view,sort='newest'):
    groups={}
    for fact in facts:
        key=group_key(fact,view);place=fact.get('place');fields=fact.get('fields') or {}
        group=groups.setdefault(key,{'key':key,'name':place['name'] if place else fact['name'],'place':place if view=='branches' else None,'unbound':not bool(place),'count':0,'place_count':0,'cities':set(),'latest_date':None,'total_nights':0,'known_night_count':0,'rating_groups':{},'_places':set()})
        group['count']+=1
        if place:group['_places'].add(place['id'])
        city=fact.get('city') or (place.get('city') if place else '')
        if city:group['cities'].add(city)
        day=valid_day(fact.get('day'))
        if day and (not group['latest_date'] or day>group['latest_date']):group['latest_date']=day
        if fact.get('kind')=='h':
            nights=stay_nights(fields)
            if nights is not None:group['total_nights']+=nights;group['known_night_count']+=1
        try:
            rating,scale=Decimal(fields.get('rating','')),Decimal(fields.get('rating_scale',''))
            if rating.is_finite() and scale.is_finite() and scale>0 and 0<=rating<=scale:
                scale=format(scale.normalize(),'f');ratings=group['rating_groups'].setdefault(scale,[]);ratings.append(rating)
        except (InvalidOperation,TypeError,ValueError):pass
    result=[]
    for group in groups.values():
        group['place_count']=len(group.pop('_places'));group['cities']=sorted(group['cities'])
        group['rating_groups']=[{'scale':scale,'count':len(values),'average':format(sum(values)/len(values),'.2f')} for scale,values in sorted(group['rating_groups'].items(),key=lambda item:Decimal(item[0]))]
        result.append(group)
    if sort=='name':result.sort(key=lambda g:(normalized(g['name']),g['key']))
    elif sort=='oldest':result.sort(key=lambda g:(g['latest_date'] is None,g['latest_date'] or '',g['key']))
    else:result.sort(key=lambda g:(g['latest_date'] is not None,g['latest_date'] or '',g['key']),reverse=True)
    return result


def place_facts(db,ids):
    from sqlalchemy import select
    from sqlalchemy.orm import undefer_group
    from ..archive_models import Place,PlaceAlias
    aliases={row.source_id:row.target_id for row in db.scalars(select(PlaceAlias))}
    result={}
    for identity in ids:
        seen=set();target=identity
        while target in aliases and target not in seen:seen.add(target);target=aliases[target]
        if target in seen:continue
        result[identity]=target
    rows={};targets=sorted(set(result.values()))
    for at in range(0,len(targets),250):
        rows.update({p.id:{key:getattr(p,key) for key in ('id','name','branch_name','category','city','region','address')} for p in db.scalars(select(Place).options(undefer_group('place_lifecycle')).where(Place.id.in_(targets[at:at+250]),Place.deleted_at.is_(None)))})
    return {identity:rows.get(target) for identity,target in result.items()}


def source_entries(db,record_ids,*,include_fields=True):
    from sqlalchemy import select
    from ..content_models import ContentRecord
    from .experiences import entries
    result={};identities=sorted(record_ids)
    for at in range(0,len(identities),250):
        for identity,body,fmt in db.execute(select(ContentRecord.id,ContentRecord.body,ContentRecord.body_format).where(ContentRecord.id.in_(identities[at:at+250]))):
            result[identity]={entry['id']:entry if include_fields else {'id':entry['id'],'kind':entry['kind'],'fields':{}} for entry in entries(body)} if fmt==2 else {}
    return result
