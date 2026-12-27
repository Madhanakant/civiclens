import io
from datetime import timedelta

import pytest
from PIL import Image

from app.ai import analysis, priority, providers
from app.core import get_settings, utcnow


def test_registration_cannot_choose_role(client):
    res = client.post("/api/auth/register", json={"name": "Eve", "email": "e@x.com", "password": "Passw0rd1", "role": "admin"})
    assert res.status_code == 201 and res.json()["user"]["role"] == "citizen"
    assert "password" not in str(res.json()["user"])


def test_weak_password_and_duplicate_email(world):
    res = world.client.post("/api/auth/register", json={"name": "Eve", "email": "e@x.com", "password": "abcdefgh"})
    assert res.status_code == 422
    world.citizen("dup@x.com")
    res = world.client.post("/api/auth/register", json={"name": "Eve", "email": "DUP@x.com", "password": "Passw0rd1"})
    assert res.status_code == 409


def test_logout_revokes_token(world):
    headers = world.citizen()
    assert world.client.post("/api/auth/logout", headers=headers).status_code == 204
    assert world.client.get("/api/auth/me", headers=headers).status_code == 401


def test_report_analysis_is_labelled_demo(world):
    body = world.report(world.citizen()).json()
    assert body["category"] == "pothole" and body["priority_level"] in {"high", "critical"}
    assert body["analysis"]["is_demo"] is True
    assert any("not analysed" in w for w in body["analysis"]["details"]["warnings"])
    assert sum(b["points"] for b in body["priority_breakdown"]) == pytest.approx(body["priority_score"])


def test_unknown_text_is_uncertain(world):
    body = world.report(world.citizen(), title="Something odd here", description="please look").json()
    assert body["category"] == "other" and body["analysis"]["confidence"] == 0 and body["analysis"]["is_uncertain"]


def test_uploads_are_validated_and_exif_removed(world):
    headers = world.citizen()
    data = {"title": "Pothole here", "latitude": 11, "longitude": 76}
    bad = world.client.post("/api/reports", data=data, headers=headers,
                            files=[("images", ("x.jpg", b"<script>alert(1)</script>", "image/jpeg"))])
    assert bad.status_code == 415
    img, exif, out = Image.new("RGB", (20, 20)), Image.Exif(), io.BytesIO()
    exif[0x010F] = "SecretCamera"
    img.save(out, "JPEG", exif=exif)
    res = world.client.post("/api/reports", data=data, headers=headers, files=[("images", ("x.jpg", out.getvalue(), "image/jpeg"))])
    stored = world.client.get(f"/api/reports/{res.json()['id']}/images/{res.json()['images'][0]}", headers=headers)
    assert stored.status_code == 200 and b"SecretCamera" not in stored.content


def test_privacy_between_citizens_and_public(world):
    owner, stranger = world.citizen("a@x.com"), world.citizen("b@x.com")
    report = world.report(owner).json()
    url = f"/api/reports/{report['id']}"
    assert world.client.get(url, headers=stranger).status_code == 404
    assert world.client.get(f"{url}/images/{report['images'][0]}", headers=stranger).status_code == 404
    assert world.client.get("/api/reports", headers=stranger).json()["total"] == 0
    assert "duplicates" not in world.client.get(url, headers=owner).json()
    point = world.client.get("/api/public/map").json()[0]
    assert set(point) == {"id", "category", "status", "priority_level", "latitude", "longitude", "created_at", "is_demo"}


def test_role_enforcement(world):
    citizen = world.citizen()
    rid = world.report(citizen).json()["id"]
    assert world.client.post(f"/api/reports/{rid}/status", json={"status": "verified"}, headers=citizen).status_code == 403
    for path in ("/api/analytics", "/api/admin/users"):
        assert world.client.get(path, headers=citizen).status_code == 403
    assert world.client.get("/api/admin/users", headers=world.login("roads@x.com")).status_code == 403


def test_full_workflow(world):
    c, admin, roads, water = world.citizen(), world.login("admin@x.com"), world.login("roads@x.com"), world.login("water@x.com")
    rid = world.report(c).json()["id"]
    url = f"/api/reports/{rid}"
    post = lambda path, headers, **body: world.client.post(f"{url}/{path}", json=body, headers=headers)

    assert post("status", admin, status="resolved", note="x").status_code == 409
    assert post("assign", admin, department_id=world.roads).json()["status"] == "assigned"
    assert post("status", water, status="in_progress").status_code == 403
    assert post("status", roads, status="in_progress").status_code == 200
    assert post("status", roads, status="resolved").status_code == 422
    assert post("status", roads, status="resolved", note="Patched").json()["resolved_at"]
    proof = world.client.post(f"{url}/proof", headers=roads, files=[("images", ("p.png", Image_bytes(), "image/png"))])
    assert len(proof.json()["proof_images"]) == 1
    assert post("feedback", c, rating=5, comment="Thanks").status_code == 201
    assert post("feedback", c, rating=1).status_code == 409
    assert len(world.client.get("/api/notifications", headers=c).json()) == 4
    assert [h["to_status"] for h in world.client.get(url, headers=c).json()["history"]] == [
        "reported", "verified", "assigned", "in_progress", "resolved"]
    stats = world.client.get("/api/analytics", headers=admin).json()
    assert stats["resolved"] == 1 and stats["departments"][0]["name"] == "Roads"
    assert world.client.get("/api/admin/audit", headers=admin).json()["status_changes"]


def Image_bytes():
    from conftest import png

    return png((0, 200, 0))


def test_duplicates_need_review(world):
    a, b, admin = world.citizen("a@x.com"), world.citizen("b@x.com"), world.login("admin@x.com")
    first = world.report(a).json()
    second = world.report(b, latitude=11.0184).json()
    far = world.report(b, latitude=11.2).json()
    assert second["cluster_id"] is None and far["cluster_id"] is None
    pending = world.client.get("/api/duplicates", headers=admin).json()
    assert len(pending) == 1
    before = world.client.get(f"/api/reports/{first['id']}", headers=admin).json()["priority_score"]
    res = world.client.post(f"/api/duplicates/{pending[0]['id']}/review", json={"confirm": True}, headers=admin)
    assert res.status_code == 200
    one = world.client.get(f"/api/reports/{first['id']}", headers=admin).json()
    two = world.client.get(f"/api/reports/{second['id']}", headers=admin).json()
    assert one["cluster_id"] == two["cluster_id"] is not None
    assert one["linked_count"] == 2 and one["priority_score"] > before


def test_category_correction_and_accuracy(world):
    c, admin = world.citizen(), world.login("admin@x.com")
    rid = world.report(c).json()["id"]
    res = world.client.patch(f"/api/reports/{rid}/category", json={"category": "road_damage"}, headers=c)
    assert res.json()["category"] == "road_damage" and res.json()["category_source"] == "citizen"
    accuracy = world.client.get("/api/admin/ai-accuracy", headers=admin).json()
    assert accuracy["reviewed"] == 1 and accuracy["accuracy"] == 0


def test_rate_limit(world, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    codes = [world.client.post("/api/auth/login", json={"email": "no@x.com", "password": "bad"}).status_code for _ in range(11)]
    assert codes[-1] == 429


def test_transcription_unavailable_is_explicit(world):
    res = world.client.post("/api/ai/transcribe", headers=world.citizen(), files={"audio": ("a.webm", b"x", "audio/webm")})
    assert res.status_code == 503


def test_priority_popularity_cannot_outrank_hazard():
    now = utcnow()
    popular, *_ = priority.score_priority(30, "garbage", 500, now, 0.8, now)
    hazard, level, _ = priority.score_priority(95, "drainage", 1, now, 0.8, now)
    assert hazard > popular and level in {"high", "critical"}
    older, *_ = priority.score_priority(30, "garbage", 1, now - timedelta(days=30), 0.8, now)
    assert older > priority.score_priority(30, "garbage", 1, now, 0.8, now)[0]


def test_severity_negation():
    assert analysis.severity_rules("pothole", "no one was injured")[0] == 50
    assert analysis.severity_rules("pothole", "a child was injured")[0] > 50


def test_llm_adapter_with_mocked_http(monkeypatch):
    """Exercises the request and parsing code. It does not contact a real model."""
    class Fake:
        def __init__(self, text): self.text = text
        def raise_for_status(self): pass
        def json(self): return {"content": [{"type": "text", "text": self.text}]}

    monkeypatch.setattr(get_settings(), "llm_api_key", "test")
    monkeypatch.setattr(providers.httpx, "post", lambda *a, **k: Fake('{"category":"garbage","confidence":0.9,"note":"bin"}'))
    assert providers.LLMTextClassifier().classify("x").category == "garbage"
    monkeypatch.setattr(providers.httpx, "post", lambda *a, **k: Fake("not json"))
    prediction, error = providers.safe_classify(providers.LLMTextClassifier(), "x")
    assert prediction is None and error
