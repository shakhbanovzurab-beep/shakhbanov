"""AI-часть: поведенческая телеметрия, RecSys и диалоги Leo.

Revision ID: 0002_intelligence
Revises: 0001_core
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_intelligence"
down_revision: str | None = "0001_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _create_model_versions() -> None:
    """Таблица model_versions и её индексы."""
    op.create_table('model_versions',
    sa.Column('version', sa.String(length=32), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('embedding_dim', sa.Integer(), nullable=False),
    sa.Column('user_tower_path', sa.String(length=512), nullable=False),
    sa.Column('item_tower_path', sa.String(length=512), nullable=False),
    sa.Column('feature_spec', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('train_samples', sa.Integer(), nullable=False),
    sa.Column('train_users', sa.Integer(), nullable=False),
    sa.Column('train_items', sa.Integer(), nullable=False),
    sa.Column('epochs', sa.Integer(), nullable=False),
    sa.Column('recall_at_10', sa.Float(), nullable=True),
    sa.Column('ndcg_at_10', sa.Float(), nullable=True),
    sa.Column('coverage', sa.Float(), nullable=True),
    sa.Column('train_loss', sa.Float(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('trained_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_model_versions')),
    sa.UniqueConstraint('version', name=op.f('uq_model_versions_version'))
    )
    op.create_index('ix_model_versions_active', 'model_versions', ['is_active', 'trained_at'], unique=False)
    op.create_index(op.f('ix_model_versions_created_at'), 'model_versions', ['created_at'], unique=False)


def _create_surface_configs() -> None:
    """Таблица surface_configs и её индексы."""
    op.create_table('surface_configs',
    sa.Column('surface', sa.Enum('home_carousel', 'article_footer', 'sidebar', 'search_idle', 'empty_results', name='recsurface', native_enum=False, length=32), nullable=False),
    sa.Column('is_enabled', sa.Boolean(), nullable=False),
    sa.Column('slot_count', sa.Integer(), nullable=False),
    sa.Column('ctr_7d', sa.Float(), nullable=False),
    sa.Column('impressions_7d', sa.Integer(), nullable=False),
    sa.Column('clicks_7d', sa.Integer(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_surface_configs')),
    sa.UniqueConstraint('surface', name=op.f('uq_surface_configs_surface'))
    )
    op.create_index(op.f('ix_surface_configs_created_at'), 'surface_configs', ['created_at'], unique=False)


def _create_leo_system_prompts() -> None:
    """Таблица leo_system_prompts и её индексы."""
    op.create_table('leo_system_prompts',
    sa.Column('version', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('updated_by_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_leo_system_prompts_updated_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_leo_system_prompts')),
    sa.UniqueConstraint('version', name=op.f('uq_leo_system_prompts_version'))
    )
    op.create_index(op.f('ix_leo_system_prompts_created_at'), 'leo_system_prompts', ['created_at'], unique=False)
    op.create_index(op.f('ix_leo_system_prompts_is_active'), 'leo_system_prompts', ['is_active'], unique=False)


def _create_ranking_configs() -> None:
    """Таблица ranking_configs и её индексы."""
    op.create_table('ranking_configs',
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('weight_content_similarity', sa.Float(), nullable=False),
    sa.Column('weight_reading_history', sa.Float(), nullable=False),
    sa.Column('weight_freshness', sa.Float(), nullable=False),
    sa.Column('weight_popularity', sa.Float(), nullable=False),
    sa.Column('weight_diversity', sa.Float(), nullable=False),
    sa.Column('cold_start_strategy', sa.String(length=16), nullable=False),
    sa.Column('freshness_half_life_days', sa.Float(), nullable=False),
    sa.Column('updated_by_id', sa.Uuid(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], name=op.f('fk_ranking_configs_updated_by_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ranking_configs'))
    )
    op.create_index(op.f('ix_ranking_configs_created_at'), 'ranking_configs', ['created_at'], unique=False)
    op.create_index(op.f('ix_ranking_configs_is_active'), 'ranking_configs', ['is_active'], unique=False)


def _create_recommendation_logs() -> None:
    """Таблица recommendation_logs и её индексы."""
    op.create_table('recommendation_logs',
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('request_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('anonymous_id', sa.String(length=64), nullable=True),
    sa.Column('surface', sa.Enum('home_carousel', 'article_footer', 'sidebar', 'search_idle', 'empty_results', name='recsurface', native_enum=False, length=32), nullable=False),
    sa.Column('model_version', sa.String(length=32), nullable=False),
    sa.Column('strategy', sa.String(length=24), nullable=False),
    sa.Column('post_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('scores', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_recommendation_logs_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_recommendation_logs'))
    )
    op.create_index('ix_reclog_created_surface', 'recommendation_logs', ['created_at', 'surface'], unique=False)
    op.create_index(op.f('ix_recommendation_logs_created_at'), 'recommendation_logs', ['created_at'], unique=False)
    op.create_index(op.f('ix_recommendation_logs_request_id'), 'recommendation_logs', ['request_id'], unique=True)


def _create_user_profile_features() -> None:
    """Таблица user_profile_features и её индексы."""
    op.create_table('user_profile_features',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('total_views', sa.BigInteger(), nullable=False),
    sa.Column('total_completions', sa.Integer(), nullable=False),
    sa.Column('avg_completion_rate', sa.Float(), nullable=False),
    sa.Column('avg_dwell_seconds', sa.Float(), nullable=False),
    sa.Column('avg_reading_time_pref', sa.Float(), nullable=False),
    sa.Column('difficulty_pref', sa.Float(), nullable=False),
    sa.Column('favorites_count', sa.Integer(), nullable=False),
    sa.Column('notes_count', sa.Integer(), nullable=False),
    sa.Column('comments_count', sa.Integer(), nullable=False),
    sa.Column('reactions_count', sa.Integer(), nullable=False),
    sa.Column('leo_questions_count', sa.Integer(), nullable=False),
    sa.Column('category_affinity', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('tag_affinity', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('reaction_histogram', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('top_country', sa.String(length=2), nullable=True),
    sa.Column('top_device', sa.Enum('desktop', 'mobile', 'tablet', 'bot', 'unknown', name='devicetype', native_enum=False, length=32), nullable=False),
    sa.Column('reading_locale', sa.Enum('ru', 'en', name='locale', native_enum=False, length=32), nullable=False),
    sa.Column('active_hours', postgresql.ARRAY(sa.Float()), nullable=True),
    sa.Column('recent_post_ids', postgresql.ARRAY(sa.Uuid()), nullable=True),
    sa.Column('computed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_profile_features_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_user_profile_features'))
    )
    op.create_index(op.f('ix_user_profile_features_computed_at'), 'user_profile_features', ['computed_at'], unique=False)
    op.create_index(op.f('ix_user_profile_features_created_at'), 'user_profile_features', ['created_at'], unique=False)


def _create_behavior_events() -> None:
    """Таблица behavior_events и её индексы."""
    op.create_table('behavior_events',
    sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('event_type', sa.Enum('post_impression', 'post_view', 'post_scroll', 'post_read_complete', 'post_favorite', 'post_unfavorite', 'post_reaction', 'post_share', 'note_created', 'comment_created', 'comment_voted', 'search_query', 'rec_click', 'leo_ask', 'leo_citation_click', name='eventtype', native_enum=False, length=32), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('anonymous_id', sa.String(length=64), nullable=True),
    sa.Column('session_id', sa.String(length=64), nullable=False),
    sa.Column('post_id', sa.Uuid(), nullable=True),
    sa.Column('surface', sa.Enum('home_carousel', 'article_footer', 'sidebar', 'search_idle', 'empty_results', name='recsurface', native_enum=False, length=32), nullable=True),
    sa.Column('rec_request_id', sa.Uuid(), nullable=True),
    sa.Column('position', sa.SmallInteger(), nullable=True),
    sa.Column('model_version', sa.String(length=32), nullable=True),
    sa.Column('value', sa.Float(), nullable=True),
    sa.Column('scroll_depth', sa.Float(), nullable=True),
    sa.Column('dwell_seconds', sa.Integer(), nullable=True),
    sa.Column('locale', sa.Enum('ru', 'en', name='locale', native_enum=False, length=32), nullable=True),
    sa.Column('country', sa.String(length=2), nullable=True),
    sa.Column('region', sa.String(length=64), nullable=True),
    sa.Column('device_type', sa.Enum('desktop', 'mobile', 'tablet', 'bot', 'unknown', name='devicetype', native_enum=False, length=32), nullable=False),
    sa.Column('os_family', sa.String(length=32), nullable=True),
    sa.Column('browser_family', sa.String(length=32), nullable=True),
    sa.Column('referrer_host', sa.String(length=160), nullable=True),
    sa.Column('utm_source', sa.String(length=80), nullable=True),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_behavior_events_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_behavior_events_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_behavior_events'))
    )
    op.create_index(op.f('ix_behavior_events_anonymous_id'), 'behavior_events', ['anonymous_id'], unique=False)
    op.create_index(op.f('ix_behavior_events_occurred_at'), 'behavior_events', ['occurred_at'], unique=False)
    op.create_index('ix_behavior_events_post_time', 'behavior_events', ['post_id', 'occurred_at'], unique=False)
    op.create_index('ix_behavior_events_rec_request', 'behavior_events', ['rec_request_id'], unique=False)
    op.create_index(op.f('ix_behavior_events_session_id'), 'behavior_events', ['session_id'], unique=False)
    op.create_index('ix_behavior_events_type_time', 'behavior_events', ['event_type', 'occurred_at'], unique=False)
    op.create_index('ix_behavior_events_user_time', 'behavior_events', ['user_id', 'occurred_at'], unique=False)


def _create_leo_conversations() -> None:
    """Таблица leo_conversations и её индексы."""
    op.create_table('leo_conversations',
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('anonymous_id', sa.String(length=64), nullable=True),
    sa.Column('title', sa.String(length=300), nullable=True),
    sa.Column('locale', sa.Enum('ru', 'en', name='locale', native_enum=False, length=32), nullable=False),
    sa.Column('context_post_id', sa.Uuid(), nullable=True),
    sa.Column('total_tokens', sa.Integer(), nullable=False),
    sa.Column('total_cost_usd', sa.Float(), nullable=False),
    sa.Column('is_flagged', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['context_post_id'], ['posts.id'], name=op.f('fk_leo_conversations_context_post_id_posts'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_leo_conversations_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_leo_conversations'))
    )
    op.create_index('ix_leo_conv_user_updated', 'leo_conversations', ['user_id', 'updated_at'], unique=False)
    op.create_index(op.f('ix_leo_conversations_anonymous_id'), 'leo_conversations', ['anonymous_id'], unique=False)
    op.create_index(op.f('ix_leo_conversations_created_at'), 'leo_conversations', ['created_at'], unique=False)
    op.create_index(op.f('ix_leo_conversations_is_flagged'), 'leo_conversations', ['is_flagged'], unique=False)


def _create_user_post_interactions() -> None:
    """Таблица user_post_interactions и её индексы."""
    op.create_table('user_post_interactions',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('post_id', sa.Uuid(), nullable=False),
    sa.Column('impressions', sa.Integer(), nullable=False),
    sa.Column('clicks', sa.Integer(), nullable=False),
    sa.Column('views', sa.Integer(), nullable=False),
    sa.Column('max_scroll_depth', sa.Float(), nullable=False),
    sa.Column('total_dwell_seconds', sa.Integer(), nullable=False),
    sa.Column('completed', sa.Boolean(), nullable=False),
    sa.Column('is_favorite', sa.Boolean(), nullable=False),
    sa.Column('notes_count', sa.SmallInteger(), nullable=False),
    sa.Column('comments_count', sa.SmallInteger(), nullable=False),
    sa.Column('reaction_emoji', sa.String(length=16), nullable=True),
    sa.Column('shared', sa.Boolean(), nullable=False),
    sa.Column('asked_leo', sa.Boolean(), nullable=False),
    sa.Column('replied_to_user_ids', postgresql.ARRAY(sa.Uuid()), nullable=True),
    sa.Column('discussion_partners', sa.SmallInteger(), nullable=False),
    sa.Column('first_interaction_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_interaction_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('engagement_score', sa.Float(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['posts.id'], name=op.f('fk_user_post_interactions_post_id_posts'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_post_interactions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'post_id', name=op.f('pk_user_post_interactions'))
    )
    op.create_index('ix_upi_post', 'user_post_interactions', ['post_id'], unique=False)
    op.create_index('ix_upi_user_last', 'user_post_interactions', ['user_id', 'last_interaction_at'], unique=False)
    op.create_index(op.f('ix_user_post_interactions_created_at'), 'user_post_interactions', ['created_at'], unique=False)
    op.create_index(op.f('ix_user_post_interactions_last_interaction_at'), 'user_post_interactions', ['last_interaction_at'], unique=False)


def _create_leo_messages() -> None:
    """Таблица leo_messages и её индексы."""
    op.create_table('leo_messages',
    sa.Column('conversation_id', sa.Uuid(), nullable=False),
    sa.Column('role', sa.String(length=16), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('blocks', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('citations', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('prompt_tokens', sa.Integer(), nullable=False),
    sa.Column('completion_tokens', sa.Integer(), nullable=False),
    sa.Column('cost_usd', sa.Float(), nullable=False),
    sa.Column('latency_ms', sa.Integer(), nullable=False),
    sa.Column('model', sa.String(length=80), nullable=True),
    sa.Column('finish_reason', sa.String(length=32), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['conversation_id'], ['leo_conversations.id'], name=op.f('fk_leo_messages_conversation_id_leo_conversations'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_leo_messages'))
    )
    op.create_index('ix_leo_messages_conv_created', 'leo_messages', ['conversation_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_leo_messages_created_at'), 'leo_messages', ['created_at'], unique=False)


def _create_leo_feedback() -> None:
    """Таблица leo_feedback и её индексы."""
    op.create_table('leo_feedback',
    sa.Column('message_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('rating', sa.Integer(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('is_resolved', sa.Boolean(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['message_id'], ['leo_messages.id'], name=op.f('fk_leo_feedback_message_id_leo_messages'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_leo_feedback_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_leo_feedback'))
    )
    op.create_index(op.f('ix_leo_feedback_created_at'), 'leo_feedback', ['created_at'], unique=False)
    op.create_index(op.f('ix_leo_feedback_is_resolved'), 'leo_feedback', ['is_resolved'], unique=False)
    op.create_index(op.f('ix_leo_feedback_message_id'), 'leo_feedback', ['message_id'], unique=False)


def _create_leo_tool_calls() -> None:
    """Таблица leo_tool_calls и её индексы."""
    op.create_table('leo_tool_calls',
    sa.Column('message_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('tool_name', sa.String(length=64), nullable=False),
    sa.Column('arguments', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('result_summary', sa.Text(), nullable=True),
    sa.Column('duration_ms', sa.Integer(), nullable=False),
    sa.Column('is_error', sa.Boolean(), nullable=False),
    sa.Column('step_index', sa.Integer(), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['message_id'], ['leo_messages.id'], name=op.f('fk_leo_tool_calls_message_id_leo_messages'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_leo_tool_calls'))
    )
    op.create_index(op.f('ix_leo_tool_calls_message_id'), 'leo_tool_calls', ['message_id'], unique=False)
    # ### end Alembic commands ###


def upgrade() -> None:
    """Разворачивает эту часть схемы."""
    _create_model_versions()
    _create_surface_configs()
    _create_leo_system_prompts()
    _create_ranking_configs()
    _create_recommendation_logs()
    _create_user_profile_features()
    _create_behavior_events()
    _create_leo_conversations()
    _create_user_post_interactions()
    _create_leo_messages()
    _create_leo_feedback()
    _create_leo_tool_calls()


def _drop_leo_tool_calls() -> None:
    """Снос таблицы leo_tool_calls."""
    op.drop_index(op.f('ix_leo_tool_calls_message_id'), table_name='leo_tool_calls')
    op.drop_table('leo_tool_calls')


def _drop_leo_feedback() -> None:
    """Снос таблицы leo_feedback."""
    op.drop_index(op.f('ix_leo_feedback_message_id'), table_name='leo_feedback')
    op.drop_index(op.f('ix_leo_feedback_is_resolved'), table_name='leo_feedback')
    op.drop_index(op.f('ix_leo_feedback_created_at'), table_name='leo_feedback')
    op.drop_table('leo_feedback')


def _drop_leo_messages() -> None:
    """Снос таблицы leo_messages."""
    op.drop_index(op.f('ix_leo_messages_created_at'), table_name='leo_messages')
    op.drop_index('ix_leo_messages_conv_created', table_name='leo_messages')
    op.drop_table('leo_messages')


def _drop_user_post_interactions() -> None:
    """Снос таблицы user_post_interactions."""
    op.drop_index(op.f('ix_user_post_interactions_last_interaction_at'), table_name='user_post_interactions')
    op.drop_index(op.f('ix_user_post_interactions_created_at'), table_name='user_post_interactions')
    op.drop_index('ix_upi_user_last', table_name='user_post_interactions')
    op.drop_index('ix_upi_post', table_name='user_post_interactions')
    op.drop_table('user_post_interactions')


def _drop_leo_conversations() -> None:
    """Снос таблицы leo_conversations."""
    op.drop_index(op.f('ix_leo_conversations_is_flagged'), table_name='leo_conversations')
    op.drop_index(op.f('ix_leo_conversations_created_at'), table_name='leo_conversations')
    op.drop_index(op.f('ix_leo_conversations_anonymous_id'), table_name='leo_conversations')
    op.drop_index('ix_leo_conv_user_updated', table_name='leo_conversations')
    op.drop_table('leo_conversations')


def _drop_behavior_events() -> None:
    """Снос таблицы behavior_events."""
    op.drop_index('ix_behavior_events_user_time', table_name='behavior_events')
    op.drop_index('ix_behavior_events_type_time', table_name='behavior_events')
    op.drop_index(op.f('ix_behavior_events_session_id'), table_name='behavior_events')
    op.drop_index('ix_behavior_events_rec_request', table_name='behavior_events')
    op.drop_index('ix_behavior_events_post_time', table_name='behavior_events')
    op.drop_index(op.f('ix_behavior_events_occurred_at'), table_name='behavior_events')
    op.drop_index(op.f('ix_behavior_events_anonymous_id'), table_name='behavior_events')
    op.drop_table('behavior_events')


def _drop_user_profile_features() -> None:
    """Снос таблицы user_profile_features."""
    op.drop_index(op.f('ix_user_profile_features_created_at'), table_name='user_profile_features')
    op.drop_index(op.f('ix_user_profile_features_computed_at'), table_name='user_profile_features')
    op.drop_table('user_profile_features')


def _drop_recommendation_logs() -> None:
    """Снос таблицы recommendation_logs."""
    op.drop_index(op.f('ix_recommendation_logs_request_id'), table_name='recommendation_logs')
    op.drop_index(op.f('ix_recommendation_logs_created_at'), table_name='recommendation_logs')
    op.drop_index('ix_reclog_created_surface', table_name='recommendation_logs')
    op.drop_table('recommendation_logs')


def _drop_ranking_configs() -> None:
    """Снос таблицы ranking_configs."""
    op.drop_index(op.f('ix_ranking_configs_is_active'), table_name='ranking_configs')
    op.drop_index(op.f('ix_ranking_configs_created_at'), table_name='ranking_configs')
    op.drop_table('ranking_configs')


def _drop_leo_system_prompts() -> None:
    """Снос таблицы leo_system_prompts."""
    op.drop_index(op.f('ix_leo_system_prompts_is_active'), table_name='leo_system_prompts')
    op.drop_index(op.f('ix_leo_system_prompts_created_at'), table_name='leo_system_prompts')
    op.drop_table('leo_system_prompts')


def _drop_surface_configs() -> None:
    """Снос таблицы surface_configs."""
    op.drop_index(op.f('ix_surface_configs_created_at'), table_name='surface_configs')
    op.drop_table('surface_configs')


def _drop_model_versions() -> None:
    """Снос таблицы model_versions."""
    op.drop_index(op.f('ix_model_versions_created_at'), table_name='model_versions')
    op.drop_index('ix_model_versions_active', table_name='model_versions')
    op.drop_table('model_versions')


def downgrade() -> None:
    """Сносит эту часть схемы."""
    _drop_leo_tool_calls()
    _drop_leo_feedback()
    _drop_leo_messages()
    _drop_user_post_interactions()
    _drop_leo_conversations()
    _drop_behavior_events()
    _drop_user_profile_features()
    _drop_recommendation_logs()
    _drop_ranking_configs()
    _drop_leo_system_prompts()
    _drop_surface_configs()
    _drop_model_versions()
