from fastapi import APIRouter

router = APIRouter()


@router.get("/me")
async def me():
    # TODO: replace stub with real auth tied to Telegram user id
    return {"user_id": 1}
