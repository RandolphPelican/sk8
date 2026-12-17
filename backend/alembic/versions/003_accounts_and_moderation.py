"""terms acceptance, account deletion, clip takedown

Revision ID: 003
Revises: 002
Create Date: 2026-12-16
"""
from alembic import op
import sqlalchemy as sa

revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('terms_version', sa.String(20), nullable=True))
    op.add_column('users', sa.Column('terms_accepted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('clips', sa.Column('removed_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column('clips', 'removed_at')
    op.drop_column('users', 'deleted_at')
    op.drop_column('users', 'terms_accepted_at')
    op.drop_column('users', 'terms_version')
