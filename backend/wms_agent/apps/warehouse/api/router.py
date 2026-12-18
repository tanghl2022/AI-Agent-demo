from fastapi import APIRouter
from .chat_controller import router as chat_router
from .agent_stream_router import router as stream_router
from .skills_router import router as skills_router
from .models_router import router as models_router
from .knowledge_router import router as knowledge_router
from .inquiry_router import router as inquiry_router

router = APIRouter()
router.include_router(chat_router)
router.include_router(stream_router)
router.include_router(models_router)
router.include_router(skills_router)
router.include_router(knowledge_router)
router.include_router(inquiry_router)
