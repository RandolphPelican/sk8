"""store timestamps with time zone

Revision ID: 002
Revises: 001
"""
from alembic import op
import sqlalchemy as sa

revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None

COLUMNS = {
    'users': ['created_at', 'updated_at', 'last_active'],
    'matches': ['created_at', 'started_at', 'completed_at', 'last_activity'],
    'clips': ['recorded_at', 'uploaded_at'],
    'queue_entries': ['joined_at', 'heartbeat_at'],
    'reports': ['created_at'],
    'blocks': ['created_at'],
}


def _convert(timezone: bool):
    # SQLite has no timestamp types to change
    if op.get_bind().dialect.name != 'postgresql':
        return
    for table, columns in COLUMNS.items():
        for column in columns:
            # existing values were written as UTC
            op.alter_column(table, column, type_=sa.DateTime(timezone=timezone),
                            postgresql_using=f"{column} AT TIME ZONE 'UTC'")


def upgrade():
    _convert(True)


def downgrade():
    _convert(False)
