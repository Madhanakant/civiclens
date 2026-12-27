import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..core import AppError, decode_token, get_db
from ..models import Report, Role, User

bearer = HTTPBearer(auto_error=False)


def current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not cred:
        raise AppError(401, "Sign in required", "unauthenticated")
    try:
        payload = decode_token(cred.credentials)
    except jwt.PyJWTError as exc:
        raise AppError(401, "Your session has expired. Sign in again.", "unauthenticated") from exc
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active or user.token_version != payload.get("ver"):
        raise AppError(401, "Your session is no longer valid. Sign in again.", "unauthenticated")
    return user


def require(*roles: Role):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in [r.value for r in roles]:
            raise AppError(403, "You do not have permission for this action", "forbidden")
        return user

    return dependency


staff = require(Role.officer, Role.admin)
admin_only = require(Role.admin)


def visible_report(report_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> Report:
    report = db.get(Report, report_id)
    # 404 rather than 403, so other people's report ids are not confirmed.
    if not report or (user.role == Role.citizen and report.reporter_id != user.id):
        raise AppError(404, "Report not found", "not_found")
    return report
