"""API v1 routers."""

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.compare import router as compare_router
from app.api.v1.coverage import router as coverage_router
from app.api.v1.documents import router as documents_router
from app.api.v1.feedback import router as feedback_router
from app.api.v1.health import router as health_router
from app.api.v1.investment import router as investment_router
from app.api.v1.reports import router as reports_router
from app.api.v1.research import router as research_router
from app.api.v1.search import router as search_router
from app.api.v1.valuation import router as valuation_router
from app.api.v1.watchlist import router as watchlist_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router, tags=["auth"])
api_router.include_router(coverage_router, tags=["coverage"])
api_router.include_router(admin_router, tags=["admin"])
api_router.include_router(search_router, tags=["search"])
api_router.include_router(valuation_router, tags=["valuation"])
api_router.include_router(investment_router, tags=["investment"])
api_router.include_router(research_router, tags=["research"])
api_router.include_router(compare_router, tags=["compare"])
api_router.include_router(feedback_router, tags=["feedback"])
api_router.include_router(documents_router, tags=["documents"])
api_router.include_router(reports_router, tags=["reports"])
api_router.include_router(watchlist_router, tags=["watchlist"])
