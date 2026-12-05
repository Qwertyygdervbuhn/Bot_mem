from aiogram import Router
from handlers.ai_edit import router as ai_edit_router
from handlers.meme import router as meme_router
from handlers.profile import profile_router
from handlers.start import router as start_router


def setup_routers() -> Router:
    router = Router()
    router.include_router(start_router)
    router.include_router(meme_router)
    router.include_router(ai_edit_router)
    router.include_router(profile_router)  # всегда последним
    return router