"""Реестр ORM-моделей: единая точка импорта для Alembic и тестов."""

from app.core.db import Base
from app.features.audio.models import AudioSegment, PostAudio
from app.features.auth.models import BackupCode, LoginCode, OAuthAccount, RefreshToken, TwoFactor
from app.features.comments.models import Comment, CommentAttachment, CommentVote
from app.features.events.models import BehaviorEvent, UserPostInteraction, UserProfileFeature
from app.features.favorites.models import Favorite
from app.features.feedback.models import FeedbackMessage
from app.features.lab.models import Exercise
from app.features.leo.models import (
    AgentAction,
    Conversation,
    Feedback,
    Message,
    SystemPrompt,
    ToolCall,
)
from app.features.news.draft_models import NewsClaim, NewsDraft, NewsDraftLocale, NewsPublication
from app.features.news.entity_models import NewsEntity, NewsEventEntity
from app.features.news.models import (
    NewsCandidate,
    NewsDecisionLog,
    NewsEvent,
    NewsEventMember,
    NewsEvidence,
    NewsRun,
)
from app.features.news.source_models import NewsFeed, NewsSource, NewsSourceTrust
from app.features.newsletter.models import Subscriber
from app.features.notes.models import Note
from app.features.notifications.models import Notification
from app.features.notifications.push.models import PushDelivery, PushSubscription
from app.features.payments.models import Payment, PaymentEvent
from app.features.payments.shop_models import Product, ProductPost, Purchase
from app.features.posts.models import (
    Post,
    PostSlugHistory,
    PostStats,
    PostTranslation,
    ReadingProgress,
)
from app.features.projects.models import Project
from app.features.reactions.models import Reaction
from app.features.recsys.models import ModelVersion, RankingConfig, RecommendationLog, SurfaceConfig
from app.features.search.models import PostChunk
from app.features.seo.indexnow.models import IndexNowBatch, IndexNowUrl
from app.features.seo.models import Redirect
from app.features.taxonomy.models import Category, Series, Tag, post_tags
from app.features.users.mailing.models import ConsentEvent, DigestDelivery
from app.features.users.models import EmailChangeRequest, User, UserSettings

__all__ = [
    "AgentAction",
    "AudioSegment",
    "BackupCode",
    "Base",
    "BehaviorEvent",
    "Category",
    "Comment",
    "CommentAttachment",
    "CommentVote",
    "ConsentEvent",
    "Conversation",
    "DigestDelivery",
    "EmailChangeRequest",
    "Exercise",
    "Favorite",
    "Feedback",
    "FeedbackMessage",
    "IndexNowBatch",
    "IndexNowUrl",
    "LoginCode",
    "Message",
    "ModelVersion",
    "NewsCandidate",
    "NewsClaim",
    "NewsDecisionLog",
    "NewsDraft",
    "NewsDraftLocale",
    "NewsEntity",
    "NewsEvent",
    "NewsEventEntity",
    "NewsEventMember",
    "NewsEvidence",
    "NewsFeed",
    "NewsPublication",
    "NewsRun",
    "NewsSource",
    "NewsSourceTrust",
    "Note",
    "Notification",
    "OAuthAccount",
    "Payment",
    "PaymentEvent",
    "Post",
    "PostAudio",
    "PostChunk",
    "PostSlugHistory",
    "PostStats",
    "PostTranslation",
    "Product",
    "ProductPost",
    "Project",
    "Purchase",
    "PushDelivery",
    "PushSubscription",
    "RankingConfig",
    "Reaction",
    "ReadingProgress",
    "RecommendationLog",
    "Redirect",
    "RefreshToken",
    "Series",
    "Subscriber",
    "SurfaceConfig",
    "SystemPrompt",
    "Tag",
    "ToolCall",
    "TwoFactor",
    "User",
    "UserPostInteraction",
    "UserProfileFeature",
    "UserSettings",
    "post_tags",
]
