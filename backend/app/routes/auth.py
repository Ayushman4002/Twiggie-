import os
import time
from collections import deque
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from app.schemas.auth import EvalRequest
from app.services.auth_service import verify_token, create_eval_user

router = APIRouter()
security = HTTPBearer()
_eval_requests = deque()
_eval_lock = Lock()

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    return verify_token(credentials.credentials)

@router.post("/api/eval/token")
def eval_token_route(data: EvalRequest):
    if os.getenv("EVAL_ENABLED", "true").lower() != "true":
        raise HTTPException(403, "Evaluation token creation is disabled")
    limit = max(1, int(os.getenv("EVAL_MAX_PER_MINUTE", "120")))
    with _eval_lock:
        now = time.monotonic()
        while _eval_requests and now - _eval_requests[0] >= 60:
            _eval_requests.popleft()
        if len(_eval_requests) >= limit:
            raise HTTPException(429, "Evaluation account creation limit reached", headers={"Retry-After": "60"})
        _eval_requests.append(now)
    return create_eval_user(data)
