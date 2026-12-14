"""Summarize quality observations from a validated metrics event stream."""


def summarize(events):
    """Count unique task/key observations and average reported visual scores.

    Event validation belongs to the ingestion layer. An unobserved visual
    score stays unset; a recorded score of zero still contributes to the mean.
    """
    keys = {"regression": set(), "requirement_met": set(), "bug": set()}
    visual_sum = visual_count = 0
    for event in events:
        kind = event["kind"]
        if kind in keys:
            keys[kind].add((event["task"], event["key"]))
        elif kind == "visual":
            visual_sum += event["score_ppm"]
            visual_count += 1
    return {
        "regressions": len(keys["regression"]),
        "requirements_met": len(keys["requirement_met"]),
        "visual_consistency_ppm": visual_sum // visual_count if visual_count else None,
        "bugs_found": len(keys["bug"]),
    }
