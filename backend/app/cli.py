"""Usage:
  python -m app.cli create-admin EMAIL NAME     (password from ADMIN_PASSWORD or a prompt)
  python -m app.cli bootstrap                   (first admin and departments, used by hosted builds)
  python -m app.cli seed-demo                   (development only)
  python -m app.cli reprioritize                (run daily so report age is reflected)
"""
import getpass
import io
import os
import sys
from datetime import timedelta

from PIL import Image, ImageDraw
from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select

from .core import get_settings, hash_password, new_session, utcnow
from .models import Department, Report, User
from .schemas import check_password
from .services import reports as service

DEMO_PASSWORD = "DemoPass123"
# Sample locations around central Coimbatore.
DEMO_REPORTS = [
    ("Deep pothole near bus stand", "Large deep pothole near the bus stand. A rider fell yesterday.", 11.0183, 76.9668),
    ("Pothole by the bus stand", "Big pothole on the road near the bus stand, dangerous for bikes.", 11.0185, 76.9669),
    ("Garbage bin overflowing", "Garbage dustbin overflowing near the market for three days.", 11.0050, 76.9610),
    ("Water pipe burst", "Burst pipe, water gushing across the street.", 11.0120, 76.9750),
    ("Street light not working", "Street light not working near the school for a week.", 11.0260, 76.9560),
    ("Blocked drain", "Drain clogged and sewage stagnant behind the clinic.", 10.9980, 76.9700),
    ("Cracked road surface", "Cracked road with small cracks along the lane.", 11.0300, 76.9800),
    ("Open manhole", "Open manhole with missing cover near the children's park.", 11.0090, 76.9520),
]


def demo_photo(seed: int) -> bytes:
    img = Image.new("RGB", (640, 420), (40 + seed * 17 % 90, 55, 75))
    draw = ImageDraw.Draw(img)
    draw.ellipse((140 + seed * 13 % 90, 120, 470, 320), fill=(20, 24, 32))
    draw.text((20, 20), "DEMO DATA - not a real photograph", fill=(255, 255, 255))
    out = io.BytesIO()
    img.save(out, "JPEG")
    return out.getvalue()


def create_admin(db, email: str, name: str):
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: ")
    if len(password) < 8:
        sys.exit("Password must have at least 8 characters")
    check_password(password)
    try:
        TypeAdapter(EmailStr).validate_python(email)
    except ValueError:
        sys.exit("Enter a valid email address")
    if db.scalar(select(User).where(User.email == email.lower())):
        sys.exit("That email is already registered")
    db.add(User(email=email.lower(), name=name, password_hash=hash_password(password), role="admin"))
    db.commit()
    print("Admin created")


def bootstrap(db):
    """Creates the first admin from ADMIN_EMAIL and ADMIN_PASSWORD, if both are set and no admin exists."""
    email = os.environ.get("ADMIN_EMAIL", "").strip()
    if not email or not os.environ.get("ADMIN_PASSWORD"):
        print("ADMIN_EMAIL / ADMIN_PASSWORD not set: no admin created")
    elif db.scalar(select(User).where(User.role == "admin")):
        print("An admin already exists")
    else:
        create_admin(db, email, "Administrator")
    for name in ("Roads", "Sanitation", "Water and Drainage", "Electrical"):
        if not db.scalar(select(Department).where(Department.name == name)):
            db.add(Department(name=name))
    db.commit()


def seed_demo(db):
    if get_settings().app_env == "production":
        sys.exit("Refusing to seed demo accounts in production")
    if db.scalar(select(User).where(User.is_demo.is_(True))):
        print("Demo data already present")
        return
    depts = {}
    for name in ("Roads", "Sanitation", "Water and Drainage", "Electrical"):
        depts[name] = db.scalar(select(Department).where(Department.name == name)) or Department(name=name, description="Demo department")
        db.add(depts[name])
    db.flush()

    def user(email, name, role, dept=None):
        u = User(email=email, name=name, role=role, department_id=dept.id if dept else None,
                 password_hash=hash_password(DEMO_PASSWORD), is_demo=True)
        db.add(u)
        db.flush()
        return u

    admin = user("admin@demo.civiclens.app", "Demo Admin", "admin")
    officer = user("officer@demo.civiclens.app", "Demo Roads Officer", "officer", depts["Roads"])
    citizen = user("citizen@demo.civiclens.app", "Demo Citizen", "citizen")
    other = user("neighbour@demo.civiclens.app", "Demo Neighbour", "citizen")
    db.commit()

    made = []
    for i, (title, text, lat, lon) in enumerate(DEMO_REPORTS):
        r = service.create_report(db, other if i == 1 else citizen, title=title, description=text, latitude=lat,
                                  longitude=lon, address="Demo location, Coimbatore", category=None,
                                  images=[demo_photo(0 if i < 2 else i)], is_demo=True)
        made.append(r)
    # Backdate so charts have history, then drive some reports through the real workflow.
    for i, r in enumerate(made):
        r.created_at = utcnow() - timedelta(days=(len(made) - i) * 2)
        r.history[0].created_at = r.created_at
    db.commit()
    service.assign(db, admin, made[2], depts["Sanitation"].id, None)
    for status, note in (("in_progress", "Crew dispatched"), ("resolved", "Bin emptied and area cleaned (demo)")):
        service.change_status(db, admin, made[2], status, note, False)
    service.assign(db, admin, made[0], depts["Roads"].id, officer.id)
    service.assign(db, admin, made[3], depts["Water and Drainage"].id, None)
    print(f"Demo data created. All demo accounts use password {DEMO_PASSWORD}")


def reprioritize(db):
    rows = db.scalars(select(Report).where(Report.status.in_(service.OPEN))).all()
    for r in rows:
        service.refresh_priority(db, r)
    db.commit()
    print(f"Updated {len(rows)} reports")


if __name__ == "__main__":
    commands = {"create-admin": create_admin, "bootstrap": bootstrap, "seed-demo": seed_demo, "reprioritize": reprioritize}
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    with new_session() as session:
        commands[sys.argv[1]](session, *sys.argv[2:])
