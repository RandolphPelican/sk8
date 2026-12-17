"""drop columns nothing used, case-insensitive usernames, push language

Revision ID: 004
Revises: 003
Create Date: 2026-12-17
"""
from alembic import op
import sqlalchemy as sa

revision = '004'
down_revision = '003'
branch_labels = None
depends_on = None

UNUSED = {
    'users': ['display_name', 'bio', 'avatar_url', 'is_verified', 'last_active'],
    'matches': ['extra_data'],
    'clips': ['video_url', 'thumbnail_url', 'trick_description', 'extra_data'],
}


def upgrade():
    # batch mode so SQLite (local development) can drop columns too
    for table, columns in UNUSED.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.drop_column(column)
    with op.batch_alter_table('users') as batch:
        batch.add_column(sa.Column('language', sa.String(5), nullable=True))
    op.execute("UPDATE users SET email = lower(email)")
    op.create_index('uq_users_username_lower', 'users', [sa.text('lower(username)')], unique=True)


def downgrade():
    op.drop_index('uq_users_username_lower', table_name='users')
    with op.batch_alter_table('users') as batch:
        batch.drop_column('language')
        batch.add_column(sa.Column('display_name', sa.String(100), nullable=True))
        batch.add_column(sa.Column('bio', sa.String(500), nullable=True))
        batch.add_column(sa.Column('avatar_url', sa.String(), nullable=True))
        batch.add_column(sa.Column('is_verified', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column('last_active', sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table('matches') as batch:
        batch.add_column(sa.Column('extra_data', sa.JSON(), nullable=True))
    with op.batch_alter_table('clips') as batch:
        batch.add_column(sa.Column('video_url', sa.String(), nullable=False, server_default=''))
        batch.add_column(sa.Column('thumbnail_url', sa.String(), nullable=True))
        batch.add_column(sa.Column('trick_description', sa.String(500), nullable=True))
        batch.add_column(sa.Column('extra_data', sa.JSON(), nullable=True))
