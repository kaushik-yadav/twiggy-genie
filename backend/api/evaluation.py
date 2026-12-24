from fastapi import APIRouter, Request

from backend.api.dependencies import Database, client_ip
from backend.schemas import EvalProfile, EvalToken
from backend.services import accounts

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token")
def create_eval_token(body: EvalProfile, request: Request, db: Database) -> EvalToken:
    """Create a fresh user with this profile and return their MCP bearer token."""
    accounts.limit_eval_tokens(db, client_ip(request))
    user = accounts.create_eval_user(db, **body.model_dump())
    token, _ = accounts.issue_token(db, user.id, "mcp", "Eval token")
    return EvalToken(token=token)
