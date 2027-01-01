"""How often does search put the right passage in front?

    uv run python -m app.evals.retrieval           # print
    uv run python -m app.evals.retrieval --save    # also keep for the Quality page
    uv run python -m app.evals.retrieval --check   # fail when it got worse, for CI

Compares the single methods with what the application uses. "Top 1" and "top 5" are the share of
questions whose passage is in first place or among the first five. MRR is the mean of one divided
by its place.
"""

import sys

from app.evals.corpus import place, questions, reads_everything, sample_company, save
from app.retrieval_models import get_models
from app.search import RERANKED, by_meaning, by_words, merge, rerank

STYLES = {"plain": "Same words", "reworded": "Other words", "code": "Codes and names"}
MINIMUM = {"top_1": 0.85, "top_5": 0.95, "silent": 0.75}


def measure(rankings: list[tuple[dict, list[str]]]) -> dict:
    places = [
        ranking.index(q["find"]) + 1 if q["find"] in ranking else 0 for q, ranking in rankings
    ]
    total = len(places)
    return {
        "top_1": round(sum(p == 1 for p in places) / total, 3),
        "top_5": round(sum(0 < p <= 5 for p in places) / total, 3),
        "mrr": round(sum(1 / p for p in places if p) / total, 3),
    }


def main() -> None:
    asked = questions()
    answerable = [q for q in asked if q["find"]]
    unanswerable = [q for q in asked if not q["find"]]
    user, threshold = reads_everything(), get_models().threshold
    with sample_company() as db:
        found: dict[str, list] = {"words": [], "meaning": [], "merged": [], "reranked": []}
        scores = []
        for q in answerable:
            words, meaning = by_words(db, user, q["ask"]), by_meaning(db, user, q["ask"])
            merged = merge(words, meaning)
            hits = rerank(q["ask"], merged[:RERANKED])
            scores.append(next((h.score for h in hits if place(h.passage) == q["find"]), 0.0))
            for name, passages in (
                ("words", words),
                ("meaning", meaning),
                ("merged", merged),
                ("reranked", [hit.passage for hit in hits]),
            ):
                found[name].append((q, [place(passage) for passage in passages]))
        noise = []
        for q in unanswerable:
            merged = merge(by_words(db, user, q["ask"]), by_meaning(db, user, q["ask"]))
            noise.append(max(hit.score for hit in rerank(q["ask"], merged[:RERANKED])))

    names = {
        "words": "Matching words (BM25)",
        "meaning": "Similar meaning (vectors)",
        "merged": "Both, merged by rank",
        "reranked": "Both, then the reranker",
    }
    result = {
        "questions": len(answerable),
        "methods": [
            {"key": key, "name": names[key], **measure(rankings)} for key, rankings in found.items()
        ],
        "styles": [
            {
                "name": name,
                "questions": sum(q["style"] == style for q in answerable),
                **{
                    key: measure([r for r in rankings if r[0]["style"] == style])["top_1"]
                    for key, rankings in found.items()
                },
            }
            for style, name in STYLES.items()
        ],
        "answered": round(sum(score >= threshold for score in scores) / len(scores), 3),
        "unanswerable": len(unanswerable),
        "silent": round(sum(score < threshold for score in noise) / len(noise), 3),
    }
    print(f"{'':28}{'top 1':>8}{'top 5':>8}{'MRR':>8}")
    for m in result["methods"]:
        print(f"{m['name']:28}{m['top_1']:>8.0%}{m['top_5']:>8.0%}{m['mrr']:>8.2f}")
    print(f"Right passage above the threshold: {result['answered']:.0%}")
    print(f"Silent when nothing answers: {result['silent']:.0%} of {len(noise)}")
    if "-v" in sys.argv:
        for q, ranking in found["reranked"]:
            if ranking[:1] != [q["find"]]:
                print("  wrong first:", q["ask"], "->", ranking[:2])
        print("  lowest right:", sorted(round(score, 3) for score in scores)[:12])
        print("  noise:", sorted((round(s, 3) for s in noise), reverse=True))
    if "--save" in sys.argv:
        save("retrieval", result)
    if "--check" in sys.argv:
        final = result["methods"][-1] | {"silent": result["silent"]}
        worse = [name for name, least in MINIMUM.items() if final[name] < least]
        if worse:
            sys.exit(f"Below the minimum: {', '.join(worse)}")


if __name__ == "__main__":
    main()
