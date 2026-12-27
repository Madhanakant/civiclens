"""Admin management, analytics and public statistics."""
from collections import Counter, defaultdict
from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..ai import providers
from ..core import AppError, get_db, utcnow
from ..models import AIAnalysis, AuditLog, Department, Report, Role, StatusHistory, User
from ..schemas import DepartmentIn, DepartmentOut, UserAdminIn, UserOut
from ..services.reports import OPEN, audit
from .deps import admin_only, staff

router = APIRouter()


@router.get("/admin/users", tags=["admin"])
def users(page: int = Query(1, ge=1), q: str = Query("", max_length=100),
          user: User = Depends(admin_only), db: Session = Depends(get_db)):
    where = [or_(User.name.icontains(q, autoescape=True), User.email.icontains(q, autoescape=True))] if q else []
    rows = db.scalars(select(User).where(*where).order_by(User.id).offset((page - 1) * 20).limit(20)).all()
    return {"items": [UserOut.model_validate(u) for u in rows],
            "total": db.scalar(select(func.count()).select_from(User).where(*where)), "page": page, "page_size": 20}


@router.patch("/admin/users/{user_id}", response_model=UserOut, tags=["admin"])
def update_user(user_id: int, body: UserAdminIn, actor: User = Depends(admin_only), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if not target:
        raise AppError(404, "User not found", "not_found")
    if target.id == actor.id and (body.role != Role.admin or not body.is_active):
        raise AppError(409, "You cannot remove your own admin access", "self_lockout")
    if body.role == Role.officer and not (body.department_id and db.get(Department, body.department_id)):
        raise AppError(422, "Officers need a department", "invalid")
    before = {"role": target.role, "department_id": target.department_id, "is_active": target.is_active}
    target.role = body.role.value
    target.department_id = body.department_id if body.role == Role.officer else None
    target.is_active = body.is_active
    target.token_version += 1
    audit(db, actor, "user.updated", f"user:{target.id}", before=before,
          after={"role": target.role, "department_id": target.department_id, "is_active": target.is_active})
    db.commit()
    return target


@router.get("/departments", response_model=list[DepartmentOut], tags=["admin"])
def departments(user: User = Depends(staff), db: Session = Depends(get_db)):
    return db.scalars(select(Department).order_by(Department.name)).all()


@router.get("/officers", tags=["management"])
def officers(user: User = Depends(staff), db: Session = Depends(get_db)):
    rows = db.scalars(select(User).where(User.role == "officer", User.is_active.is_(True)).order_by(User.name))
    return [{"id": u.id, "name": u.name, "department_id": u.department_id} for u in rows]


def save_department(db: Session, actor: User, dept: Department, body: DepartmentIn) -> Department:
    dept.name, dept.description, dept.is_active = body.name.strip(), body.description, body.is_active
    db.add(dept)
    try:
        db.flush()
    except IntegrityError as exc:
        raise AppError(409, "A department with that name already exists", "duplicate_name") from exc
    audit(db, actor, "department.saved", f"department:{dept.id}", name=dept.name, active=dept.is_active)
    db.commit()
    return dept


@router.post("/admin/departments", response_model=DepartmentOut, status_code=201, tags=["admin"])
def create_department(body: DepartmentIn, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    return save_department(db, user, Department(), body)


@router.put("/admin/departments/{dept_id}", response_model=DepartmentOut, tags=["admin"])
def update_department(dept_id: int, body: DepartmentIn, user: User = Depends(admin_only), db: Session = Depends(get_db)):
    dept = db.get(Department, dept_id)
    if not dept:
        raise AppError(404, "Department not found", "not_found")
    return save_department(db, user, dept, body)


@router.get("/admin/audit", tags=["admin"])
def audit_trail(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    statuses = db.scalars(select(StatusHistory).order_by(StatusHistory.id.desc()).limit(100)).all()
    actions = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(100)).all()
    return {
        "status_changes": [{"id": h.id, "report_id": h.report_id, "from_status": h.from_status, "to_status": h.to_status,
                            "by": h.changed_by.name, "note": h.note, "created_at": h.created_at} for h in statuses],
        "actions": [{"id": a.id, "actor": a.actor.name if a.actor else "system", "action": a.action,
                     "target": a.target, "detail": a.detail, "created_at": a.created_at} for a in actions],
    }


@router.get("/admin/ai-accuracy", tags=["admin"])
def ai_accuracy(user: User = Depends(admin_only), db: Session = Depends(get_db)):
    """Compares the first AI prediction with the current category, on human-reviewed, non-demo reports."""
    reports = db.scalars(select(Report).where(
        Report.is_demo.is_(False), or_(Report.category_source != "ai", Report.status != "reported"),
        Report.status != "rejected")).all()
    per = defaultdict(lambda: {"tp": 0, "predicted": 0, "actual": 0})
    total = correct = 0
    for r in reports:
        if not r.analyses:
            continue
        predicted = r.analyses[0].predicted_category
        total += 1
        correct += predicted == r.category
        per[predicted]["predicted"] += 1
        per[r.category]["actual"] += 1
        per[predicted]["tp"] += predicted == r.category
    return {
        "reviewed": total,
        "accuracy": round(correct / total, 3) if total else None,
        "uncertain_rate": db.scalar(select(func.avg(case((AIAnalysis.is_uncertain, 1.0), else_=0.0)))),
        "per_category": [{"category": c, "precision": round(v["tp"] / v["predicted"], 3) if v["predicted"] else None,
                          "recall": round(v["tp"] / v["actual"], 3) if v["actual"] else None, "support": v["actual"]}
                         for c, v in sorted(per.items())],
    }


def hours(start, end) -> float:
    return (end - start).total_seconds() / 3600


def mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 1) if values else None


@router.get("/analytics", tags=["analytics"])
def analytics(days: int = Query(30, ge=7, le=365), user: User = Depends(staff), db: Session = Depends(get_db)):
    since = utcnow() - timedelta(days=days - 1)
    since = since.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = db.execute(select(
        Report.status, Report.category, Report.created_at, Report.resolved_at, Report.first_response_at,
        Department.name, Report.latitude, Report.longitude, Report.priority_level, Report.is_demo,
    ).outerjoin(Department, Report.department_id == Department.id).where(Report.created_at >= since)).all()

    trend = {(since + timedelta(days=i)).date().isoformat(): {"created": 0, "resolved": 0} for i in range(days)}
    departments: dict[str, list] = defaultdict(list)
    spots: dict[tuple, Counter] = defaultdict(Counter)
    for r in rows:
        day = r.created_at.date().isoformat()
        if day in trend:
            trend[day]["created"] += 1
        if r.resolved_at and r.resolved_at.date().isoformat() in trend:
            trend[r.resolved_at.date().isoformat()]["resolved"] += 1
        departments[r.name or "Unassigned"].append(r)
        if r.status != "rejected":
            spots[(round(r.latitude / 0.005) * 0.005, round(r.longitude / 0.005) * 0.005)][r.category] += 1
    done = [r for r in rows if r.resolved_at]
    return {
        "days": days,
        "total": len(rows),
        "resolved": sum(r.status == "resolved" for r in rows),
        "pending": sum(r.status in OPEN for r in rows),
        "rejected": sum(r.status == "rejected" for r in rows),
        "demo_count": sum(r.is_demo for r in rows),
        "avg_resolution_hours": mean([hours(r.created_at, r.resolved_at) for r in done]),
        "avg_response_hours": mean([hours(r.created_at, r.first_response_at) for r in rows if r.first_response_at]),
        "categories": [{"category": c, "count": n} for c, n in Counter(r.category for r in rows).most_common()],
        "priorities": dict(Counter(r.priority_level for r in rows if r.status in OPEN)),
        "trend": [{"date": d, **v} for d, v in trend.items()],
        "departments": [{
            "name": name, "total": len(items), "resolved": sum(r.status == "resolved" for r in items),
            "avg_resolution_hours": mean([hours(r.created_at, r.resolved_at) for r in items if r.resolved_at]),
        } for name, items in sorted(departments.items())],
        "hotspots": [{"latitude": round(k[0], 4), "longitude": round(k[1], 4), "count": sum(c.values()),
                      "top_category": c.most_common(1)[0][0]}
                     for k, c in sorted(spots.items(), key=lambda kv: -sum(kv[1].values()))[:8] if sum(c.values()) > 1],
    }


@router.get("/public/stats", tags=["public"])
def public_stats(db: Session = Depends(get_db)):
    counts = dict(db.execute(select(Report.status, func.count()).group_by(Report.status)).all())
    times = db.execute(select(Report.created_at, Report.resolved_at).where(Report.resolved_at.is_not(None))).all()
    return {
        "total": sum(counts.values()), "resolved": counts.get("resolved", 0),
        "open": sum(counts.get(s, 0) for s in OPEN),
        "avg_resolution_hours": mean([hours(a, b) for a, b in times]),
        "includes_demo_data": bool(db.scalar(select(Report.id).where(Report.is_demo.is_(True)).limit(1))),
    }


@router.get("/public/config", tags=["public"])
def public_config():
    image, text, voice = providers.image_classifier(), providers.text_classifier(), providers.transcriber()
    return {"image_model": image.name, "image_demo": image.is_demo, "text_model": text.name, "text_demo": text.is_demo,
            "server_transcription": voice.available, "similarity_model": providers.similarity_model().name}
