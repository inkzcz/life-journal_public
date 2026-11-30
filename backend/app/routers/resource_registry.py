"""Admin-only resource-local inspection and explicit CAS guarded operations."""
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,HTTPException
from pydantic import Field,StrictBool
from sqlalchemy.exc import IntegrityError
from ..archive_schemas import StrictModel,Confirmed
from ..dependencies import db_dep,require_dynamic_blog
from ..services import resource_registry
router=APIRouter(prefix='/api/admin/resources',dependencies=[Depends(require_dynamic_blog)])
Kind=Literal['media','place','tag','section','template','type','field','folder','album','rule']
class Action(StrictModel):
    expected_digest:str=Field(pattern=r'^[0-9a-f]{64}$')
    confirmation:Confirmed
    allow_history:StrictBool=False
    cleanup_stale:StrictBool=False

@router.get('/{kind}/{identity}')
def inspect(kind:Kind,identity:UUID,db=Depends(db_dep)):
    return resource_registry.inspect_resource(db,kind,str(identity))

@router.post('/{kind}/{identity}/{action}')
def mutate(kind:Kind,identity:UUID,action:Literal['delete','disable'],data:Action,db=Depends(db_dep),actor=Depends(require_dynamic_blog)):
    if action=='disable' and (data.allow_history or data.cleanup_stale):raise HTTPException(422,'停用不接受删除范围授权')
    try:return resource_registry.mutate(db,kind,str(identity),data.expected_digest,action,actor.id,allow_history=data.allow_history,cleanup_stale=data.cleanup_stale)
    except IntegrityError:
        db.rollback();raise HTTPException(409,'出现新的数据库引用约束，操作已完整回滚；请刷新检查，禁止绕过外键') from None
