"""Combines model predictions and applies explainable severity rules."""
import re

from ..core import get_settings
from . import providers

LABELS = {
    "pothole": "Pothole",
    "road_damage": "Road damage",
    "garbage": "Garbage overflow",
    "water_leakage": "Water leakage",
    "drainage": "Drainage problem",
    "streetlight": "Streetlight failure",
    "other": "Other infrastructure issue",
}

BASE_SEVERITY = {"pothole": 50, "road_damage": 45, "garbage": 35, "water_leakage": 50, "drainage": 50, "streetlight": 40, "other": 30}

MODIFIERS = [
    (r"accident|injur|fell|hurt", 25, "Mentions an accident or injury"),
    (r"live wire|exposed wire|electric|spark|shock", 30, "Possible electrical hazard"),
    (r"open manhole|missing (manhole )?cover|collapse|caved", 30, "Open or collapsing structure"),
    (r"flood|overflow|gushing|burst", 15, "Flooding or heavy overflow"),
    (r"school|hospital|clinic|children", 10, "Near a school, hospital or children"),
    (r"large|huge|deep|big|massive", 10, "Described as large or deep"),
    (r"week|month|long time|many days", 5, "Reported as long-standing"),
    (r"small|minor|slight|tiny", -10, "Described as minor"),
]


def severity_rules(category: str, text: str) -> tuple[int, list[dict]]:
    low = text.lower()
    base = BASE_SEVERITY[category]
    reasons = [{"reason": f"Base value for {LABELS[category].lower()}", "points": base}]
    for pattern, points, reason in MODIFIERS:
        match = re.search(rf"\b(?:{pattern})", low)
        # Simple negation check, e.g. "no one was injured".
        if match and not re.search(r"\b(no|not|nobody|no one|without)\b[\w\s]{0,15}$", low[: match.start()]):
            reasons.append({"reason": reason, "points": points})
    return max(5, min(100, sum(r["points"] for r in reasons))), reasons


def extract_details(text: str) -> dict:
    low = text.lower()
    duration = re.search(r"\b(?:for|since)\s+((?:the\s+)?(?:last\s+|past\s+)?(?:\d+\s+|a\s+|two\s+|three\s+)?(?:day|week|month|yesterday|monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?)", low)
    landmark = re.search(r"\b(?:near|opposite|behind|next to|in front of|beside)\s+([\w' ]{3,50}?)(?=[.,;!?]|\s+(?:and|for|since|which|is|has)\b|$)", low)
    return {"duration": duration.group(1) if duration else None, "landmark": landmark.group(1).strip() if landmark else None}


def analyze(text: str, images: list[bytes]) -> dict:
    threshold = get_settings().confidence_threshold
    image_model, text_model = providers.image_classifier(), providers.text_classifier()
    warnings = []

    text_pred, err = providers.safe_classify(text_model, text)
    if err:
        warnings.append(err)
    image_pred = None
    for data in images:
        pred, err = providers.safe_classify(image_model, data)
        if err:
            warnings.append(err)
            break
        if pred and (image_pred is None or pred.confidence > image_pred.confidence):
            image_pred = pred

    if image_pred and text_pred:
        if image_pred.category == text_pred.category:
            category = image_pred.category
            confidence = max(image_pred.confidence, text_pred.confidence)
        else:
            best = max(image_pred, text_pred, key=lambda p: p.confidence)
            category, confidence = best.category, best.confidence * 0.6
            warnings.append(f"Photo suggests {LABELS[image_pred.category]} but text suggests {LABELS[text_pred.category]}")
    elif image_pred or text_pred:
        pred = image_pred or text_pred
        category, confidence = pred.category, pred.confidence
    else:
        category, confidence = "other", 0.0

    confidence = round(confidence, 2)
    uncertain = confidence < threshold
    severity, reasons = severity_rules(category, text)

    if image_pred is None and images:
        warnings.append("The photo was not analysed" + (" (demo mode has no image model)" if image_model.is_demo else ""))
    sources = [n for n, p in (("photo", image_pred), ("description", text_pred)) if p]
    notes = "; ".join(p.note for p in (image_pred, text_pred) if p and p.note)
    if not sources:
        explanation = "The category could not be determined automatically. Please choose it yourself."
    else:
        lead = "Possibly" if uncertain else "Likely"
        explanation = f"{lead} {LABELS[category].lower()}, based on the {' and '.join(sources)}" + (f" ({notes})." if notes else ".")

    return {
        "predicted_category": category,
        "confidence": confidence,
        "is_uncertain": uncertain,
        "is_demo": image_model.is_demo and text_model.is_demo,
        "explanation": explanation,
        "severity": severity,
        "severity_reasons": reasons,
        "details": {**extract_details(text), "warnings": warnings},
        "providers": {"image": image_model.name, "text": text_model.name},
    }
