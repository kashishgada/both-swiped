from fastapi import APIRouter

router = APIRouter()


# GET and HEAD both answer: uptime pingers (e.g. UptimeRobot's free tier) issue
# a HEAD, which a plain @router.get rejects with 405. Starlette drops the body
# for HEAD on its own, so the same handler serves both.
@router.api_route("/health", methods=["GET", "HEAD"])
def health() -> dict[str, str]:
    return {"status": "ok"}
