"""initial tables — v2 schema (honor system, live queue, moderation)

Revision ID: 001
Revises:
Create Date: 2026-08-14
"""
from alembic import op
import sqlalchemy as sa

revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('users',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('username', sa.String(50), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('hashed_password', sa.String(), nullable=False),
        sa.Column('stance', sa.String(7), nullable=False),
        sa.Column('wins', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('losses', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('current_streak', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('display_name', sa.String(100), nullable=True),
        sa.Column('bio', sa.String(500), nullable=True),
        sa.Column('avatar_url', sa.String(), nullable=True),
        sa.Column('expo_push_token', sa.String(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('is_verified', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.Column('last_active', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_users_username', 'users', ['username'], unique=True)
    op.create_index('ix_users_email', 'users', ['email'], unique=True)

    op.create_table('matches',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('player1_id', sa.String(), nullable=False),
        sa.Column('player2_id', sa.String(), nullable=True),  # null while open game pending
        sa.Column('mode', sa.String(6), nullable=False),
        sa.Column('status', sa.String(9), nullable=False),
        sa.Column('target_letters', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('current_turn_user_id', sa.String(), nullable=True),
        sa.Column('current_set_clip_id', sa.String(), nullable=True),
        sa.Column('player1_letters', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('player2_letters', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('winner_id', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column('started_at', sa.DateTime(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('last_activity', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column('extra_data', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['player1_id'], ['users.id']),
        sa.ForeignKeyConstraint(['player2_id'], ['users.id']),
        sa.ForeignKeyConstraint(['current_turn_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['winner_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_matches_player1_id', 'matches', ['player1_id'])
    op.create_index('ix_matches_player2_id', 'matches', ['player2_id'])
    op.create_index('ix_matches_winner_id', 'matches', ['winner_id'])

    op.create_table('clips',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('match_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('clip_type', sa.String(11), nullable=False),
        sa.Column('declared_landed', sa.Boolean(), nullable=True),
        sa.Column('video_url', sa.String(), nullable=False, server_default=''),
        sa.Column('thumbnail_url', sa.String(), nullable=True),
        sa.Column('duration_seconds', sa.Float(), nullable=False),
        sa.Column('file_size_bytes', sa.Integer(), nullable=False),
        sa.Column('upload_complete', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('trick_name', sa.String(200), nullable=True),
        sa.Column('trick_description', sa.String(500), nullable=True),
        sa.Column('is_highlight', sa.Boolean(), nullable=False, server_default='0'),
        sa.Column('recorded_at', sa.DateTime(), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column('extra_data', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_clips_match_id', 'clips', ['match_id'])
    op.create_index('ix_clips_user_id', 'clips', ['user_id'])

    op.create_table('queue_entries',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('target_letters', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('joined_at', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column('heartbeat_at', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column('matched_match_id', sa.String(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['matched_match_id'], ['matches.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_queue_entries_user_id', 'queue_entries', ['user_id'], unique=True)

    op.create_table('reports',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('reporter_id', sa.String(), nullable=False),
        sa.Column('reported_user_id', sa.String(), nullable=False),
        sa.Column('clip_id', sa.String(), nullable=True),
        sa.Column('reason', sa.String(1000), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.ForeignKeyConstraint(['reporter_id'], ['users.id']),
        sa.ForeignKeyConstraint(['reported_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['clip_id'], ['clips.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_reports_reporter_id', 'reports', ['reporter_id'])
    op.create_index('ix_reports_reported_user_id', 'reports', ['reported_user_id'])

    op.create_table('blocks',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('blocker_id', sa.String(), nullable=False),
        sa.Column('blocked_id', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False, server_default=sa.func.current_timestamp()),
        sa.ForeignKeyConstraint(['blocker_id'], ['users.id']),
        sa.ForeignKeyConstraint(['blocked_id'], ['users.id']),
        sa.UniqueConstraint('blocker_id', 'blocked_id', name='uq_block_pair'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_blocks_blocker_id', 'blocks', ['blocker_id'])
    op.create_index('ix_blocks_blocked_id', 'blocks', ['blocked_id'])


def downgrade():
    op.drop_table('blocks')
    op.drop_table('reports')
    op.drop_table('queue_entries')
    op.drop_table('clips')
    op.drop_table('matches')
    op.drop_table('users')
