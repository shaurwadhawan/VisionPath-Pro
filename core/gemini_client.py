import json
from typing import Any, Dict

import streamlit as st

# this file is basically: prompt text + "please just give me JSON" parsing
# gemini is great but it *will* randomly add fences / extra words sometimes


# ---------------------------
# Prompt builders
# ---------------------------
def build_analysis_prompt(mode: str, manual_context: str) -> str:
    # main prompt for the first pass
    # (kept as one big f-string so it's easy to edit without jumping around)
    return f"""
You are VisionPath, a safety + compliance copilot.

Protocol Mode: {mode}

Manual Context (may be empty):
{manual_context}

Return ONLY valid JSON with this schema (no markdown, no extra text):

{{
  "summary": "1-3 sentences, plain English, action-focused",
  "environment": {{
    "setting": "short label e.g. bedroom/office/kitchen/classroom",
    "people_present": true/false
  }},
  "hazards": [
    {{
      "title": "short hazard name",
      "severity": 1-10,
      "evidence": "what in the image suggests this",
      "immediate_action": "what to do now (1 sentence)",
      "manual_reference": "quote or paraphrase with page tag if found, else empty",
      "category": "fire|trip|electrical|access|ppe|chemical|other",

      "bbox": {{
        "x": 0.0,
        "y": 0.0,
        "w": 0.0,
        "h": 0.0
      }}
    }}
  ],
  "compliance": [
    {{
      "rule": "short manual rule / expectation",
      "status": "pass|fail|unknown",
      "reason": "1 sentence",
      "reference": "manual page tag if available, else empty"
    }}
  ],
  "recommended_checklist": [
    "3-8 bullet items, short"
  ],
  "audio_brief": "max 280 characters, designed to be spoken"
}}

Bounding box rules (Normalized Bounding Boxes):
- bbox is REQUIRED for each hazard.
- Coordinates are normalized to the image:
  - x,y is top-left corner
  - w,h is width/height
  - All are floats in [0,1]
- If you cannot localize the hazard visually, set bbox to:
  {{ "x": 0.0, "y": 0.0, "w": 0.0, "h": 0.0 }}

Manual rules:
- If the manual context is empty, set manual_reference/reference to "" and compliance status mostly "unknown" unless obvious from image.
- Be conservative: if unsure, mark unknown rather than inventing.
"""


def build_auditor_prompt(manual_context: str, draft_report: Dict[str, Any]) -> str:
    # second pass prompt
    # shove the first JSON back in, ask it to sanity check it
    draft_json = json.dumps(draft_report, ensure_ascii=False)

    return f"""
You are VisionPath Safety Auditor (Verifier Agent).
Your job is to validate the Draft Report produced by another AI.

You must be conservative and avoid hallucinations.
Use ONLY:
1) The image you will receive
2) The Manual Context provided below (may be empty)
3) The Draft Report JSON provided below

Manual Context:
{manual_context}

Draft Report JSON:
{draft_json}

Return ONLY valid JSON with this schema (no markdown, no extra text):

{{
  "verdict": "pass|flag",
  "confidence": 0.0,
  "issues": [
    {{
      "type": "unsupported_hazard|unsupported_compliance|overconfident_severity|missing_manual_citation|bbox_invalid|other",
      "message": "1 sentence explanation",
      "hazard_index": 0
    }}
  ],
  "corrected_report": {{
    "summary": "...",
    "environment": {{ "setting": "...", "people_present": true/false }},
    "hazards": [ ... same hazard schema ... ],
    "compliance": [ ... ],
    "recommended_checklist": [ ... ],
    "audio_brief": "..."
  }}
}}

Rules:
- If manual context is empty, you must NOT invent manual rules. Prefer "unknown".
- Validate bbox values: x,y,w,h must be floats in [0,1]. If invalid, fix them in corrected_report and add bbox_invalid issue.
- If you flag any issues, set verdict="flag" and provide corrected_report.
- If everything is reasonable, verdict="pass", and you may still return corrected_report identical to draft (optional).
- Do NOT add brand new hazards unless the Draft already contains them. You MAY remove hazards that are not supported.
- confidence is your confidence the corrected_report is accurate (0 to 1).
"""


# ---------------------------
# JSON parsing
# ---------------------------
def safe_parse_json(text: str) -> Dict[str, Any]:
    # gemini sometimes does:
    # ```json
    # {...}
    # ```
    # or "Sure! Here's the JSON:" then JSON
    text = (text or "").strip()

    # try #1: raw parse
    try:
        return json.loads(text)
    except Exception:
        pass

    # try #2: strip code fences (quick + dirty)
    text2 = text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(text2)
    except Exception:
        pass

    # try #3: just grab the first big {...} chunk
    start = text2.find("{")
    end = text2.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = text2[start : end + 1]
        return json.loads(candidate)

    # if we get here, it's not JSON, or it's mangled
    raise ValueError("Model did not return valid JSON.")


def _clamp01(v: Any) -> float:
    # bbox values should be 0..1
    # model will sometimes send strings / negatives / >1 so yeah
    try:
        x = float(v)
    except Exception:
        return 0.0

    if x < 0.0:
        return 0.0
    if x > 1.0:
        return 1.0
    return x


def _sanitize_bboxes(report: Dict[str, Any]) -> None:
    # make sure every hazard has bbox w/ x,y,w,h keys
    hazards = report.get("hazards", []) or []
    for h in hazards:
        bbox = h.get("bbox") or {}

        x = _clamp01(bbox.get("x", 0.0))
        y = _clamp01(bbox.get("y", 0.0))
        w = _clamp01(bbox.get("w", 0.0))
        hh = _clamp01(bbox.get("h", 0.0))  # "hh" bc "h" is used everywhere already

        h["bbox"] = {"x": x, "y": y, "w": w, "h": hh}


# ---------------------------
# Main inference functions
# ---------------------------
def run_gemini_analysis(model, prompt: str, pil_img) -> Dict[str, Any]:
    # first call: prompt + image -> JSON
    res = model.generate_content([prompt, pil_img])
    report = safe_parse_json(getattr(res, "text", "") or "")

    # bbox cleanup (don't trust output blindly)
    _sanitize_bboxes(report)

    # little metadata from the UI inputs (safe if empty)
    report["facility"] = st.session_state.get("facility", "").strip()
    report["inspection"] = st.session_state.get("inspection", "").strip()
    report["auditor"] = st.session_state.get("auditor", "").strip()

    return report


def run_gemini_verification(model, manual_context: str, draft_report: Dict[str, Any], pil_img) -> Dict[str, Any]:
    # second call: verifier agent
    auditor_prompt = build_auditor_prompt(manual_context, draft_report)
    res = model.generate_content([auditor_prompt, pil_img])
    audit = safe_parse_json(getattr(res, "text", "") or "")

    # defaults so we don't explode in the UI
    if "verdict" not in audit:
        audit["verdict"] = "flag"
    if "confidence" not in audit:
        audit["confidence"] = 0.4
    if "issues" not in audit or not isinstance(audit["issues"], list):
        audit["issues"] = []

    # if verifier returns corrected_report, sanitize that too
    if "corrected_report" in audit and isinstance(audit["corrected_report"], dict):
        _sanitize_bboxes(audit["corrected_report"])

    return audit
