"""
AI router — placeholder.
Implementation: Phase 6+ (AI service layer).
"""
from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def ai_placeholder() -> dict:
    return {"message": "not yet implemented"}
