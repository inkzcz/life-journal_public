"""Resource-local, writer-locked lifecycle proof; immutable history is never edited."""
from fastapi import HTTPException
from sqlalchemy import select,delete
from ..content_models import ContentRecord,RecordBodyMedia,RecordRevision
from ..experience_models import Experience,ExperienceMedia
from ..v5_models import FoodOccurrence
from .resource_usage import usage_summary,snapshot_media_ids
from .experiences import entries


def require_deletable(rows,*,allow_history=False):
    blockers=[r for r in rows if r.get('category')!='history']
    if blockers or (rows and not allow_history):
        raise HTTPException(409,{'code':'resource-references','message':'资源仍有保护引用；历史独占删除也需要本次明确授权，不会自动清理正文或历史',
            'references':rows,'usage_counts':usage_summary(rows),'history_only':bool(rows) and not blockers,
            'actions':['inspect_sources','cleanup_proven_indexes','refresh_references']+(['delete_history_only'] if rows and not blockers else [])})


def current_entries(record):
    return entries(record.body) if record.body_format==2 else []


def prune_proven_edges(db,kind,identity):
    """Only the named resource's derived edges, while caller owns writer lock.

    Parse failures abort/rollback. Recycle-bin and independent manual associations
    are never removable here. The subsequent full usage audit remains mandatory.
    """
    count=0
    if kind=='media':
        from .content import fields_for
        for edge in list(db.scalars(select(RecordBodyMedia).where(RecordBodyMedia.media_id==identity))):
            record=db.get(ContentRecord,edge.record_id)
            if not record or record.deleted_at:continue
            ids=snapshot_media_ids({'body':record.body,'body_format':record.body_format,'values':record.values,'fields':fields_for(db,record.type_id,record.schema_version)})
            if identity not in ids:db.delete(edge);count+=1
        for edge in list(db.scalars(select(ExperienceMedia).where(ExperienceMedia.media_id==identity))):
            record=db.get(ContentRecord,edge.record_id)
            if not record or record.deleted_at:continue
            if not any(e['id']==edge.entry_id and identity in e['media_ids'] for e in current_entries(record)):
                db.delete(edge);count+=1
    elif kind=='place':
        from .places import canonical
        from .index_lifecycle import food_detach_candidates
        for edge in food_detach_candidates(db):
            if edge['place_id']!=identity:continue
            row=db.get(FoodOccurrence,edge['id'])
            if row.revision!=edge['expected_revision']:raise HTTPException(409,'派生索引已变化，请刷新')
            row.place_id=None;row.revision+=1;count+=1
        for row in db.scalars(select(Experience)):
            if row.fields.get('place_id')!=identity:continue
            record=db.get(ContentRecord,row.record_id)
            if not record or record.deleted_at or any(e['id']==row.id for e in current_entries(record)):continue
            # A retained identity alone is insufficient: immutable source must
            # prove this exact historical edge, not a same-name coincidence.
            proven=False
            for saved in db.scalars(select(RecordRevision).where(RecordRevision.record_id==record.id)):
                if saved.snapshot.get('body_format')!=2:continue
                for value in entries(saved.snapshot.get('body','')):
                    pid=value['fields'].get('place_id')
                    if value['id']==row.id and pid and canonical(db,pid)==identity:proven=True
            if proven:
                row.fields={k:v for k,v in row.fields.items() if k!='place_id'};count+=1
    else:raise ValueError('Unsupported resource lifecycle')
    db.flush();return count
