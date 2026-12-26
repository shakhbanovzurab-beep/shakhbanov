"""Сборка публичного API из роутеров слайсов."""

from fastapi import APIRouter

from app.core.config import settings
from app.features.admin.router import router as admin_router
from app.features.audio.router import router as audio_router
from app.features.auth.router import router as auth_router
from app.features.comments.router import router as comments_router
from app.features.events.router import router as events_router
from app.features.favorites.router import router as favorites_router
from app.features.feedback.router import router as feedback_router
from app.features.lab.router import router as lab_router
from app.features.leo.router import router as leo_router
from app.features.media.router import router as media_router
from app.features.news.router import router as news_router
from app.features.newsletter.router import router as newsletter_router
from app.features.notes.router import router as notes_router
from app.features.notifications.push.router import router as push_router
from app.features.notifications.router import router as notifications_router
from app.features.payments.admin_router import admin_router as payments_admin_router
from app.features.payments.router import router as payments_router
from app.features.posts.router import router as posts_router
from app.features.projects.router import admin_router as projects_admin_router
from app.features.projects.router import router as projects_router
from app.features.reactions.router import router as reactions_router
from app.features.recsys.router import router as recsys_router
from app.features.search.router import router as search_router
from app.features.seo.router import router as seo_router
from app.features.taxonomy.router import router as taxonomy_router
from app.features.users.router import router as users_router

api_router = APIRouter(prefix=settings.api_prefix)
api_router.include_router(admin_router)
api_router.include_router(audio_router)
api_router.include_router(auth_router)
api_router.include_router(comments_router)
api_router.include_router(events_router)
api_router.include_router(favorites_router)
api_router.include_router(feedback_router)
api_router.include_router(lab_router)
api_router.include_router(media_router)
api_router.include_router(newsletter_router)
api_router.include_router(notes_router)
api_router.include_router(reactions_router)
api_router.include_router(leo_router)
api_router.include_router(posts_router)
api_router.include_router(projects_router)
api_router.include_router(news_router)
api_router.include_router(projects_admin_router)
api_router.include_router(notifications_router)
api_router.include_router(push_router)
api_router.include_router(payments_router)
api_router.include_router(payments_admin_router)
api_router.include_router(recsys_router)
api_router.include_router(search_router)
api_router.include_router(taxonomy_router)
api_router.include_router(users_router)

seo_router_root = seo_router

__all__ = ["api_router", "seo_router_root"]
