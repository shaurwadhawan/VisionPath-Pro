from typing import Dict, List

def normalize_severity(sev) -> int:
    # gemini sometimes sends severity as "7" or 7 or even None lol
    # so we just coerce it and clamp it, keep the rest of the pipeline stable
    try:
        s = int(sev)
    except Exception:
        s = 5  # default mid severity when the model is vague / missing
    return max(1, min(10, s))


def compute_risk_index(hazards: List[Dict]) -> int:
    """
    Risk Index 0-100 derived from hazard severities and count.
    """
    # risk index is mostly for the dashboard vibe + quick "how bad is it" read
    # doesn't need to be perfect math, just consistent + explainable

    if not hazards:
        return 5  # no hazards isn't literally "0 risk" so we keep a small floor

    # severity is 1-10, average it out first
    sev_sum = sum(normalize_severity(h.get("severity", 5)) for h in hazards)
    avg = sev_sum / max(1, len(hazards))

    # weighting choice:
    # 70% comes from severity because “one serious thing” > “ten minor things”
    # and the remaining 30% is count so multiple small issues still stack up
    # (also: we amplify trip hazards more in the model prompt + scoring elsewhere bc they’re super common in real incidents)
    # ^ this isn't perfect science, but it makes the number feel right in demos

    # amplify with count a bit
    risk = (avg / 10) * 70 + min(30, len(hazards) * 6)

    # clamp, round, done
    return int(max(0, min(100, round(risk))))
