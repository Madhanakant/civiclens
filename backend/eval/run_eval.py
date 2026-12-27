"""Evaluate whichever providers are configured.

  python -m eval.run_eval text
  python -m eval.run_eval image path/to/folder   (folder/<category>/*.jpg, supplied by you)
"""
import json
import sys
from pathlib import Path

from app.ai import providers


def report(results: list[tuple[str, str | None, float]]):
    total = len(results)
    print(f"cases: {total}")
    print(f"accuracy (no answer counts as wrong): {sum(t == p for t, p, _ in results) / total:.2f}\n")
    print(f"{'category':15}{'precision':>10}{'recall':>8}{'support':>9}")
    for c in providers.CATEGORIES:
        tp = sum(t == c == p for t, p, _ in results)
        predicted = sum(p == c for _, p, _ in results)
        support = sum(t == c for t, _, _ in results)
        precision = f"{tp / predicted:.2f}" if predicted else "-"
        recall = f"{tp / support:.2f}" if support else "-"
        print(f"{c:15}{precision:>10}{recall:>8}{support:>9}")
    print(f"\n{'threshold':>9}{'answered':>10}{'accuracy of answered':>23}")
    for threshold in (0.0, 0.4, 0.55, 0.7, 0.85):
        kept = [(t, p) for t, p, c in results if p and c >= threshold]
        acc = f"{sum(t == p for t, p in kept) / len(kept):.2f}" if kept else "-"
        print(f"{threshold:>9.2f}{len(kept) / total:>10.2f}{acc:>23}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "text"
    results = []
    if mode == "text":
        model = providers.text_classifier()
        for line in (Path(__file__).parent / "text_cases.jsonl").read_text().splitlines():
            case = json.loads(line)
            pred = model.classify(case["text"])
            results.append((case["label"], pred and pred.category, pred.confidence if pred else 0))
    else:
        model = providers.image_classifier()
        if model.is_demo:
            sys.exit("IMAGE_PROVIDER=demo has no image model, so there is nothing to evaluate.")
        for label in providers.CATEGORIES:
            for path in sorted(Path(sys.argv[2], label).glob("*")):
                pred = model.classify(path.read_bytes())
                results.append((label, pred and pred.category, pred.confidence if pred else 0))
        if not results:
            sys.exit("No images found.")
    print(f"model: {model.name}")
    report(results)


if __name__ == "__main__":
    main()
