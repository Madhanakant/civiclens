from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..ai import analysis, providers
from ..core import AppError, get_db, get_settings, rate_limit, utcnow
from ..models import Category, DuplicateSuggestion, Feedback, Notification, Report, Role, Status, User
from ..schemas import AssignIn, CategoryIn, FeedbackIn, ReviewIn, StatusIn
from ..services import reports as service
from ..storage import get_storage, new_key, read_limited, sanitize_image
from .deps import current_user, staff, visible_report

router = APIRouter()


def summary(r: Report) -> dict:
    return {
        "id": r.id, "title": r.title, "category": r.category, "status": r.status, "severity": r.severity,
        "priority_level": r.priority_level, "priority_score": r.priority_score, "latitude": r.latitude,
        "longitude": r.longitude, "address": r.address, "department": r.department.name if r.department else None,
        "cluster_id": r.cluster_id, "created_at": r.created_at, "resolved_at": r.resolved_at, "is_demo": r.is_demo,
    }


def detail(db: Session, r: Report, user: User) -> dict:
    is_staff = user.role != Role.citizen
    last = r.analyses[-1] if r.analyses else None
    data = {
        **summary(r),
        "description": r.description, "category_source": r.category_source, "department_id": r.department_id,
        "priority_breakdown": r.priority_breakdown, "resolution_note": r.resolution_note,
        "images": [i["key"] for i in r.images], "proof_images": [i["key"] for i in r.proof_images],
        "first_response_at": r.first_response_at,
        "linked_count": service.reporters_for(db, r),
        "analysis": None if not last else {
            k: getattr(last, k) for k in ("predicted_category", "confidence", "is_uncertain", "is_demo",
                                          "explanation", "severity_reasons", "details", "providers")
        },
        # Citizens see that staff acted, not which individual did.
        "history": [
            {"from_status": h.from_status, "to_status": h.to_status, "note": h.note, "created_at": h.created_at,
             "changed_by": h.changed_by.name if is_staff else None}
            for h in r.history
        ],
        "feedback": None if not r.feedback else {"rating": r.feedback.rating, "comment": r.feedback.comment},
        "is_owner": r.reporter_id == user.id,
        "can_manage": False,
        "allowed_statuses": [],
    }
    if is_staff:
        data["reporter_name"] = r.reporter.name
        if user.role == Role.admin:
            data["reporter_email"] = r.reporter.email
        try:
            service.require_can_manage(user, r)
            data["can_manage"] = True
            data["allowed_statuses"] = sorted(service.TRANSITIONS[r.status])
        except AppError:
            pass
        officer = r.assignments[-1].officer if r.assignments else None
        data["officer_id"] = officer.id if officer else None
        data["officer_name"] = officer.name if officer else None
        rows = db.scalars(
            select(DuplicateSuggestion)
            .where(or_(DuplicateSuggestion.report_id == r.id, DuplicateSuggestion.candidate_id == r.id))
            .order_by(DuplicateSuggestion.score.desc())
        ).all()
        data["duplicates"] = [
            {"id": d.id, "score": d.score, "components": d.components, "state": d.state,
             "other": summary(d.candidate if d.report_id == r.id else d.report)}
            for d in rows
        ]
        data["linked"] = [summary(x) for x in r.cluster.reports if x.id != r.id] if r.cluster else []
    return data


def read_images(files: list[UploadFile]) -> list[bytes]:
    s = get_settings()
    if len(files) > s.max_images_per_report:
        raise AppError(422, f"Attach at most {s.max_images_per_report} photos", "too_many_files")
    return [sanitize_image(read_limited(f, s.max_image_mb)) for f in files]


@router.post("/reports", status_code=201, tags=["reports"], dependencies=[Depends(rate_limit("report", 20, 3600))])
def create_report(
    title: str = Form(min_length=4, max_length=160),
    description: str = Form("", max_length=4000),
    latitude: float = Form(ge=-90, le=90),
    longitude: float = Form(ge=-180, le=180),
    address: str = Form("", max_length=300),
    category: Category | None = Form(None),
    images: list[UploadFile] = File(default=[]),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    title, description = title.strip(), description.strip()
    photos = read_images(images)
    if not description and not photos:
        raise AppError(422, "Add a description or at least one photo", "invalid")
    report = service.create_report(
        db, user, title=title, description=description, latitude=latitude, longitude=longitude,
        address=address.strip(), category=category.value if category else None, images=photos,
    )
    return detail(db, report, user)


@router.get("/reports", tags=["reports"])
def list_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    mine: bool = False,
    status: Status | None = None,
    category: Category | None = None,
    priority: Literal["critical", "high", "medium", "low"] | None = None,
    department_id: int | None = None,
    q: str = Query("", max_length=100),
    sort: Literal["newest", "oldest", "priority"] = "newest",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    where = []
    if mine or user.role == Role.citizen:
        where.append(Report.reporter_id == user.id)
    for column, value in ((Report.status, status), (Report.category, category), (Report.priority_level, priority),
                          (Report.department_id, department_id)):
        if value is not None:
            where.append(column == getattr(value, "value", value))
    if q.strip():
        term = q.strip()
        match = [Report.title.icontains(term, autoescape=True), Report.address.icontains(term, autoescape=True),
                 Report.description.icontains(term, autoescape=True)]
        if term.lstrip("#").isdigit() and len(term) < 10:
            match.append(Report.id == int(term.lstrip("#")))
        where.append(or_(*match))
    order = {"newest": [Report.created_at.desc()], "oldest": [Report.created_at.asc()],
             "priority": [Report.priority_score.desc(), Report.created_at.asc()]}[sort]
    total = db.scalar(select(func.count()).select_from(Report).where(*where))
    rows = db.scalars(select(Report).where(*where).order_by(*order, Report.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [summary(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/reports/{report_id}", tags=["reports"])
def get_report(report: Report = Depends(visible_report), user: User = Depends(current_user), db: Session = Depends(get_db)):
    return detail(db, report, user)


@router.get("/reports/{report_id}/images/{key}", tags=["reports"])
def get_image(key: str, report: Report = Depends(visible_report)):
    if key not in [i["key"] for i in report.images + report.proof_images]:
        raise AppError(404, "Image not found", "not_found")
    return Response(get_storage().load(key), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})


@router.patch("/reports/{report_id}/category", tags=["reports"])
def correct_category(body: CategoryIn, report: Report = Depends(visible_report),
                     user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role != Role.citizen:
        service.require_can_manage(user, report)
    service.correct_category(db, user, report, body.category.value)
    db.refresh(report)
    return detail(db, report, user)


@router.post("/reports/{report_id}/status", tags=["management"])
def set_status(body: StatusIn, report: Report = Depends(visible_report),
               user: User = Depends(staff), db: Session = Depends(get_db)):
    service.change_status(db, user, report, body.status.value, body.note, body.apply_to_linked)
    db.refresh(report)
    return detail(db, report, user)


@router.post("/reports/{report_id}/assign", tags=["management"])
def assign(body: AssignIn, report: Report = Depends(visible_report),
           user: User = Depends(staff), db: Session = Depends(get_db)):
    service.assign(db, user, report, body.department_id, body.officer_id)
    db.refresh(report)
    return detail(db, report, user)


@router.post("/reports/{report_id}/proof", tags=["management"])
def upload_proof(images: list[UploadFile] = File(), report: Report = Depends(visible_report),
                 user: User = Depends(staff), db: Session = Depends(get_db)):
    service.require_can_manage(user, report)
    photos = read_images(images)
    if len(report.proof_images) + len(photos) > get_settings().max_images_per_report:
        raise AppError(422, "Too many proof photos on this report", "too_many_files")
    added = []
    for data in photos:
        key = new_key()
        get_storage().save(key, data)
        added.append({"key": key})
    report.proof_images = report.proof_images + added
    report.updated_at = utcnow()
    service.audit(db, user, "report.proof_added", f"report:{report.id}", count=len(added))
    db.commit()
    return detail(db, report, user)


@router.post("/reports/{report_id}/feedback", status_code=201, tags=["reports"])
def give_feedback(body: FeedbackIn, report: Report = Depends(visible_report),
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    if report.reporter_id != user.id:
        raise AppError(403, "Only the person who filed the report can rate it", "forbidden")
    if report.status != "resolved":
        raise AppError(409, "Feedback opens once the report is resolved", "not_resolved")
    if report.feedback:
        raise AppError(409, "Feedback was already submitted", "already_submitted")
    report.feedback = Feedback(user_id=user.id, rating=body.rating, comment=body.comment.strip())
    db.commit()
    return detail(db, report, user)


@router.post("/duplicates/{suggestion_id}/review", tags=["management"])
def review_duplicate(suggestion_id: int, body: ReviewIn, user: User = Depends(staff), db: Session = Depends(get_db)):
    suggestion = db.get(DuplicateSuggestion, suggestion_id)
    if not suggestion:
        raise AppError(404, "Suggestion not found", "not_found")
    service.review_duplicate(db, user, suggestion, body.confirm)
    return {"state": suggestion.state}


@router.get("/duplicates", tags=["management"])
def pending_duplicates(user: User = Depends(staff), db: Session = Depends(get_db)):
    rows = db.scalars(select(DuplicateSuggestion).where(DuplicateSuggestion.state == "pending")
                      .order_by(DuplicateSuggestion.score.desc()).limit(50)).all()
    return [{"id": d.id, "score": d.score, "components": d.components,
             "report": summary(d.report), "candidate": summary(d.candidate)} for d in rows]


# ---------------------------------------------------------------- AI helpers


@router.post("/ai/preview", tags=["ai"], dependencies=[Depends(rate_limit("preview", 30, 600))])
def preview(title: str = Form("", max_length=160), description: str = Form("", max_length=4000),
            images: list[UploadFile] = File(default=[]), user: User = Depends(current_user)):
    return analysis.analyze(f"{title}. {description}", read_images(images))


@router.post("/ai/transcribe", tags=["ai"], dependencies=[Depends(rate_limit("transcribe", 10, 600))])
def transcribe(audio: UploadFile = File(), user: User = Depends(current_user)):
    model = providers.transcriber()
    if not model.available:
        model.transcribe(b"")  # raises the explanatory 503
    data = read_limited(audio, get_settings().max_audio_mb)
    # Check the container signature: WebM, Ogg, WAV, MP3 or MP4.
    if not (data[:4] in (b"\x1aE\xdf\xa3", b"OggS", b"RIFF") or data[:3] == b"ID3" or data[4:8] == b"ftyp"):
        raise AppError(415, "Unsupported audio format", "bad_file_type")
    try:
        return {"text": model.transcribe(data)}
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AppError(503, "Transcription failed. Please type the description instead.", "ai_unavailable") from exc


# ---------------------------------------------------------------- public map and notifications


@router.get("/public/map", tags=["public"], dependencies=[Depends(rate_limit("map", 120, 60))])
def public_map(category: Category | None = None, status: Status | None = None,
               since: date | None = None, until: date | None = None, db: Session = Depends(get_db)):
    """Anonymised: no names, descriptions, addresses or photos, and locations rounded to about 11 m."""
    where = [Report.status != "rejected"] if status is None else [Report.status == status.value]
    if category:
        where.append(Report.category == category.value)
    if since:
        where.append(Report.created_at >= datetime.combine(since, time.min, timezone.utc))
    if until:
        where.append(Report.created_at < datetime.combine(until + timedelta(days=1), time.min, timezone.utc))
    rows = db.scalars(select(Report).where(*where).order_by(Report.created_at.desc()).limit(2000)).all()
    return [{"id": r.id, "category": r.category, "status": r.status, "priority_level": r.priority_level,
             "latitude": round(r.latitude, 4), "longitude": round(r.longitude, 4),
             "created_at": r.created_at.date(), "is_demo": r.is_demo} for r in rows]


@router.get("/notifications", tags=["notifications"])
def notifications(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(Notification.user_id == user.id)
                      .order_by(Notification.id.desc()).limit(30)).all()
    return [{"id": n.id, "report_id": n.report_id, "message": n.message, "is_read": n.is_read,
             "created_at": n.created_at} for n in rows]


@router.post("/notifications/read", status_code=204, tags=["notifications"])
def mark_read(user: User = Depends(current_user), db: Session = Depends(get_db)):
    for n in db.scalars(select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))):
        n.is_read = True
    db.commit()
