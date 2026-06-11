"""
Exports router — placeholder.
Implementation: Phase 11 (export logic).
"""
from fastapi import APIRouter

router = APIRouter()


@router.get("")
async def exports_placeholder() -> dict:
    return {"message": "not yet implemented"}
