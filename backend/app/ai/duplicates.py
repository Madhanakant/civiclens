"""Duplicate suggestions from distance, text and image similarity. This module never merges anything."""
import io
import math

from PIL import Image

from . import providers

RELATED = [{"pothole", "road_damage"}, {"water_leakage", "drainage"}]


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(a))


def fingerprint(data: bytes) -> dict:
    """Difference hash (structure) plus a coarse colour histogram."""
    img = Image.open(io.BytesIO(data)).convert("RGB")
    grey = img.convert("L").resize((9, 8))
    px = grey.tobytes()
    bits = "".join("1" if px[r * 9 + c] > px[r * 9 + c + 1] else "0" for r in range(8) for c in range(8))
    hist = [0] * 64
    small = img.resize((32, 32)).tobytes()
    for i in range(0, len(small), 3):
        hist[(small[i] // 64) * 16 + (small[i + 1] // 64) * 4 + small[i + 2] // 64] += 1
    return {"phash": f"{int(bits, 2):016x}", "hist": [round(h / 1024, 4) for h in hist]}


def image_similarity(a: list[dict], b: list[dict]) -> float | None:
    scores = []
    for x in a:
        for y in b:
            distance = bin(int(x["phash"], 16) ^ int(y["phash"], 16)).count("1")
            structure = max(0.0, 1 - distance / 32)  # unrelated images differ in about 32 of 64 bits
            colour = sum(min(p, q) for p, q in zip(x["hist"], y["hist"]))
            scores.append(0.7 * structure + 0.3 * colour)
    return max(scores) if scores else None


def categories_compatible(a: str, b: str) -> bool:
    return a == b or "other" in (a, b) or any({a, b} <= group for group in RELATED)


def compare(a, b, radius_m: float) -> dict | None:
    """Score two reports, or return None when they cannot be the same issue."""
    distance = haversine_m(a.latitude, a.longitude, b.latitude, b.longitude)
    if distance > radius_m or not categories_compatible(a.category, b.category):
        return None
    text = providers.similarity_model().similarity(f"{a.title} {a.description}", f"{b.title} {b.description}")
    image = image_similarity(a.images, b.images)
    parts = {"distance": (1 - distance / radius_m, 0.45), "text": (text, 0.35)}
    if image is not None:
        parts["image"] = (image, 0.20)
    total = sum(w for _, w in parts.values())
    return {
        "score": round(sum(v * w for v, w in parts.values()) / total, 3),
        "components": {
            "distance_m": round(distance, 1),
            "text": round(text, 2),
            "image": None if image is None else round(image, 2),
        },
    }
