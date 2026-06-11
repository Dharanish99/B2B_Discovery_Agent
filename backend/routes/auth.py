"""
Auth router — placeholder.
Implementation: Phase 2/3 (BE-002).
"""
from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def auth_placeholder() -> dict:
    return {"message": "not yet implemented"}
