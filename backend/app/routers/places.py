from ..archive_schemas import Confirmed
from uuid import UUID
from typing import Literal
from pydantic import Field
from fastapi import APIRouter,Depends
from ..dependencies import db_dep,require_dynamic_blog
from ..archive_schemas import StrictModel,ResourceDelete
from ..content_schemas import DeleteIn
from ..services import places
from ..services.archive import place,place_data
router=APIRouter(prefix='/api/admin/archive/places',dependencies=[Depends(require_dynamic_blog)])
class Merge(StrictModel):
    target_id:UUID
    expected_revision:int=Field(ge=1)
    target_revision:int=Field(ge=1)
    confirmation:Confirmed
@router.delete('/{id}')
def remove(id:UUID,data:ResourceDelete,db=Depends(db_dep)):return places.delete_place(db,str(id),data.expected_revision,allow_history=data.allow_history,cleanup_stale=data.cleanup_stale)
@router.get('/{id}/duplicates')
def duplicates(id:UUID,db=Depends(db_dep)):return places.duplicates(db,str(id))
@router.get('/{id}/merge-preview')
def preview(id:UUID,target_id:UUID,db=Depends(db_dep)):
    return {'source':place_data(place(db,id)),'target':place_data(place(db,target_id)),'references':places.usages(db,str(id))}
@router.post('/{id}/merge')
def merge(id:UUID,data:Merge,db=Depends(db_dep),actor=Depends(require_dynamic_blog)):
    return places.merge(db,str(id),str(data.target_id),data.expected_revision,data.target_revision,actor.id)

class IndexMaintenance(StrictModel):
    digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    action:Literal['rebuild','cleanup']
    confirmation:Confirmed

@router.get('/maintenance/index-preview')
def index_preview(db=Depends(db_dep)):
    from ..services.index_lifecycle import preview
    return preview(db)

@router.post('/maintenance/index-apply')
def index_apply(data:IndexMaintenance,db=Depends(db_dep)):
    from ..services.index_lifecycle import apply
    return apply(db,data.digest,data.action)
