"""Business rules for reports. Routes stay thin and call into here."""
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ai import analysis, duplicates, priority
from ..core import AppError, get_settings, utcnow
from ..models import (
    AIAnalysis, Assignment, AuditLog, Department, DuplicateSuggestion, IssueCluster,
    Notification, Report, Role, Status, StatusHistory, User,
)
from ..storage import get_storage, new_key

TRANSITIONS = {
    "reported": {"verified", "rejected"},
    "verified": {"assigned", "rejected"},
    "assigned": {"in_progress", "verified", "rejected"},
    "in_progress": {"resolved", "assigned"},
    "resolved": {"in_progress"},
    "rejected": {"reported"},
}
OPEN = ["reported", "verified", "assigned", "in_progress"]


def audit(db: Session, actor: User | None, action: str, target: str, **detail):
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action, target=target, detail=detail))


def reporters_for(db: Session, report: Report) -> int:
    if not report.cluster_id:
        return 1
    return db.scalar(select(func.count(func.distinct(Report.reporter_id))).where(Report.cluster_id == report.cluster_id)) or 1


def refresh_priority(db: Session, report: Report):
    confidence = 1.0 if report.category_source != "ai" else (report.analyses[-1].confidence if report.analyses else 0.0)
    # Resolved reports keep the age they had when they were closed.
    now = report.resolved_at or utcnow()
    report.priority_score, report.priority_level, report.priority_breakdown = priority.score_priority(
        report.severity, report.category, reporters_for(db, report), report.created_at, confidence, now
    )


def find_duplicates(db: Session, report: Report):
    s = get_settings()
    dlat = s.duplicate_radius_m / 111_000
    candidates = db.scalars(
        select(Report).where(
            Report.id != report.id,
            Report.status.in_(OPEN),
            Report.latitude.between(report.latitude - dlat, report.latitude + dlat),
            Report.created_at >= utcnow() - timedelta(days=90),
        ).limit(500)
    ).all()
    for other in candidates:
        result = duplicates.compare(report, other, s.duplicate_radius_m)
        if result and result["score"] >= s.duplicate_threshold:
            db.add(DuplicateSuggestion(report_id=report.id, candidate_id=other.id, **result))


def create_report(db: Session, user: User, *, title: str, description: str, latitude: float, longitude: float,
                  address: str, category: str | None, images: list[bytes], is_demo: bool = False) -> Report:
    result = analysis.analyze(f"{title}. {description}", images)
    storage = get_storage()
    stored = []
    for data in images:
        key = new_key()
        storage.save(key, data)
        stored.append({"key": key, **duplicates.fingerprint(data)})

    chosen = category or result["predicted_category"]
    severity = result["severity"]
    if category and category != result["predicted_category"]:
        severity, _ = analysis.severity_rules(category, f"{title}. {description}")
    report = Report(
        reporter_id=user.id, title=title, description=description, latitude=latitude, longitude=longitude,
        address=address, category=chosen, category_source="citizen" if category else "ai",
        severity=severity, images=stored, is_demo=is_demo or user.is_demo, created_at=utcnow(),
    )
    report.analyses.append(AIAnalysis(**result))
    report.history.append(StatusHistory(to_status=Status.reported.value, changed_by_id=user.id, note="Report submitted"))
    db.add(report)
    db.flush()
    refresh_priority(db, report)
    find_duplicates(db, report)
    db.commit()
    return report


def correct_category(db: Session, user: User, report: Report, category: str):
    if user.role == Role.citizen and report.status != "reported":
        raise AppError(409, "The category is locked once staff have reviewed the report", "locked")
    old = report.category
    report.category = category
    report.category_source = "citizen" if user.role == Role.citizen else "staff"
    report.severity, reasons = analysis.severity_rules(category, f"{report.title}. {report.description}")
    report.updated_at = utcnow()
    refresh_priority(db, report)
    # Candidates depend on category, so recompute the ones nobody has reviewed.
    for s in db.scalars(select(DuplicateSuggestion).where(DuplicateSuggestion.report_id == report.id, DuplicateSuggestion.state == "pending")):
        db.delete(s)
    db.flush()
    reviewed = db.scalar(select(func.count()).select_from(DuplicateSuggestion).where(DuplicateSuggestion.report_id == report.id))
    if not reviewed:
        find_duplicates(db, report)
    audit(db, user, "category.corrected", f"report:{report.id}", old=old, new=category)
    db.commit()


def require_can_manage(user: User, report: Report):
    if user.role == Role.admin:
        return
    if user.role == Role.officer and user.department_id and report.department_id in (None, user.department_id):
        return
    raise AppError(403, "This report belongs to another department, or you have no department yet", "forbidden")


def _set_status(db: Session, user: User, report: Report, status: str, note: str):
    old = report.status
    if status not in TRANSITIONS[old]:
        raise AppError(409, f"Cannot move from {old.replace('_', ' ')} to {status.replace('_', ' ')}", "bad_transition")
    now = utcnow()
    report.status, report.updated_at = status, now
    report.first_response_at = report.first_response_at or now
    report.resolved_at = now if status == "resolved" else None
    if status == "resolved":
        report.resolution_note = note
    db.add(StatusHistory(report_id=report.id, from_status=old, to_status=status, note=note, changed_by_id=user.id))
    db.add(Notification(user_id=report.reporter_id, report_id=report.id,
                        message=f"Report #{report.id} is now {status.replace('_', ' ')}"))
    refresh_priority(db, report)


def change_status(db: Session, user: User, report: Report, status: str, note: str, apply_to_linked: bool):
    require_can_manage(user, report)
    note = note.strip()
    if status in ("resolved", "rejected") and not note:
        raise AppError(422, "Add a note explaining the resolution or rejection", "note_required")
    if status == "assigned" and not report.department_id:
        raise AppError(422, "Assign a department first", "assignment_required")
    _set_status(db, user, report, status, note)
    if apply_to_linked and report.cluster_id:
        for other in report.cluster.reports:
            allowed = user.role == Role.admin or other.department_id in (None, user.department_id)
            if other.id != report.id and allowed and status in TRANSITIONS[other.status]:
                other.department_id = other.department_id or report.department_id
                _set_status(db, user, other, status, note)
    db.commit()


def assign(db: Session, user: User, report: Report, department_id: int, officer_id: int | None):
    require_can_manage(user, report)
    if report.status in ("resolved", "rejected"):
        raise AppError(409, "Reopen the report before assigning it", "bad_transition")
    dept = db.get(Department, department_id)
    if not dept or not dept.is_active:
        raise AppError(422, "Unknown or inactive department", "invalid")
    if officer_id:
        officer = db.get(User, officer_id)
        if not officer or officer.role != Role.officer or officer.department_id != department_id or not officer.is_active:
            raise AppError(422, "That officer is not in the selected department", "invalid")
    report.department_id = department_id
    db.add(Assignment(report_id=report.id, department_id=department_id, officer_id=officer_id, assigned_by_id=user.id))
    if report.status == "reported":
        _set_status(db, user, report, "verified", "Verified during assignment")
    if report.status == "verified":
        _set_status(db, user, report, "assigned", f"Assigned to {dept.name}")
    audit(db, user, "report.assigned", f"report:{report.id}", department=dept.name, officer_id=officer_id)
    db.commit()


def review_duplicate(db: Session, user: User, suggestion: DuplicateSuggestion, confirm: bool):
    require_can_manage(user, suggestion.report)
    require_can_manage(user, suggestion.candidate)
    if suggestion.state != "pending":
        raise AppError(409, "This suggestion was already reviewed", "already_reviewed")
    suggestion.state = "confirmed" if confirm else "rejected"
    suggestion.reviewed_by_id = user.id
    if confirm:
        a, b = suggestion.report, suggestion.candidate
        cluster_id = a.cluster_id or b.cluster_id
        if not cluster_id:
            cluster = IssueCluster(created_by_id=user.id)
            db.add(cluster)
            db.flush()
            cluster_id = cluster.id
        # If both were already in clusters, move the whole of the second one across.
        old = {c for c in (a.cluster_id, b.cluster_id) if c and c != cluster_id}
        members = [a, b] + (list(db.scalars(select(Report).where(Report.cluster_id.in_(old)))) if old else [])
        for r in members:
            r.cluster_id = cluster_id
        db.flush()
        for r in db.scalars(select(Report).where(Report.cluster_id == cluster_id)):
            refresh_priority(db, r)
    audit(db, user, f"duplicate.{suggestion.state}", f"suggestion:{suggestion.id}",
          report=suggestion.report_id, candidate=suggestion.candidate_id)
    db.commit()
