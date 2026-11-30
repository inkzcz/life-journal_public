"""Nullable branch facts and explicit history-only deletion identities.

Additive only: original UUIDs, source bodies, immutable revisions, existing file
operations and foreign keys remain untouched. No automatic branch inference.
"""
from alembic import op
import sqlalchemy as sa
revision='0023_resource_lifecycle'
down_revision='0022_lodging_cards'
branch_labels=depends_on=None


def upgrade():
    op.add_column('places',sa.Column('branch_name',sa.String(200),nullable=True,server_default=sa.text('NULL')))
    op.add_column('places',sa.Column('deleted_at',sa.DateTime(timezone=True),nullable=True,server_default=sa.text('NULL')))
    op.add_column('media_assets',sa.Column('purged_at',sa.DateTime(timezone=True),nullable=True,server_default=sa.text('NULL')))
    op.add_column('media_purge_operations',sa.Column('allow_history',sa.Boolean(),nullable=False,server_default=sa.false()))


def downgrade():
    raise RuntimeError('禁止删除经历及历史正文；拒绝丢弃历史删除身份和明确授权日志；请前向修复或在独立目标恢复旧版完整备份')
