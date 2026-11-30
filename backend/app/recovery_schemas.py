from .archive_schemas import Confirmed
from typing import Literal
from uuid import UUID
from pydantic import Field,model_validator
from .archive_schemas import StrictModel
class RevisionIn(StrictModel):
    expected_revision:int=Field(ge=1)
class TrashItem(RevisionIn):
    id:UUID
class TrashBatch(StrictModel):
    items:list[TrashItem]=Field(min_length=1,max_length=100)
    confirmation:Confirmed
    @model_validator(mode='after')
    def unique(self):
        if len({x.id for x in self.items})!=len(self.items):raise ValueError('记录重复')
        return self
class ResourceResolution(StrictModel):
    kind:Literal['media','place','tag']
    id:UUID
    action:Literal['skip','replace']
    target_id:UUID|None=None
    @model_validator(mode='after')
    def target(self):
        if (self.action=='replace')!=(self.target_id is not None):raise ValueError('替换必须选择具体资源，跳过不能携带目标')
        return self

class HistoryRestore(RevisionIn):
    resolve_place_aliases:bool=False
    scope:Literal['content','full']='content'
    resources:list[ResourceResolution]=Field(default_factory=list,max_length=1000)
    confirmation:Confirmed
class RecoverySettings(StrictModel):
    retention_days:Literal[7,30,90,'never']=30
    cleanup_confirmed:bool=False
    backup_enabled:bool=True
    frequency:Literal['daily','weekly']='daily'
    weekday:int=Field(default=0,ge=0,le=6)
    hour:int=Field(default=2,ge=0,le=23)
    minute:int=Field(default=0,ge=0,le=59)
    timezone:Literal['Asia/Shanghai','UTC','Asia/Tokyo','America/New_York','Europe/London']='Asia/Shanghai'
    keep:int=Field(default=7,ge=1,le=52)
class SettingsEdit(RecoverySettings):
    cleanup_reviewed:bool=False
    expected_revision:int=Field(ge=0)
class QueueIn(StrictModel):
    expected_settings_revision:int|None=Field(default=None,ge=0)
    kind:Literal['backup','verify','cleanup']
    artifact_id:UUID|None=None
    confirmation:Confirmed
    @model_validator(mode='after')
    def valid(self):
        if (self.kind=='verify')!=(self.artifact_id is not None):raise ValueError('备份标识不匹配')
        return self
