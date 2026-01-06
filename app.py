import os
import time
import base64
import tempfile
from datetime import datetime
from typing import Dict, Any, List

import streamlit as st
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont
import google.generativeai as genai
from streamlit_lottie import st_lottie
import requests
import pandas as pd

from ui.style import inject_global_styles
from core.pdf_rag import extract_pages, chunk_pages, retrieve, build_context_snippet
from core.gemini_client import (
    build_analysis_prompt,
    run_gemini_analysis,
    run_gemini_verification,
)
from core.risk import compute_risk_index
from core.reporting import export_pdf_bytes, export_json_bytes
from core.privacy import blur_faces_pil


# ---------------------------
# Setup
# ---------------------------

# streamlit config first or it complains / behaves weird
st.set_page_config(page_title="VisionPath Pro", layout="wide")

# css injection = "make streamlit look like an actual product"
inject_global_styles()

# env load
# (VS Code runs fine but sometimes Streamlit Cloud forgets env vars, so we still guard)
load_dotenv()

API_KEY = os.getenv("GOOGLE_API_KEY")
if not API_KEY:
    # if this triggers during demo, it’s basically game over
    st.error("Missing GOOGLE_API_KEY in .env")
    st.stop()

# gemini setup
genai.configure(api_key=API_KEY)
model = genai.GenerativeModel("gemini-2.5-flash")

# yep this is a flag because i kept breaking stuff while experimenting
# leave it ON for the demo unless it’s crashing
DUAL_AGENT_VERIFICATION = True


# ---------------------------
# Helpers
# ---------------------------

def load_lottie(url: str):
    # lottie json fetch
    # (if it fails, we just skip animation, no drama)
    try:
        return requests.get(url, timeout=8).json()
    except Exception:
        return None


def speak_autoplay(text: str):
    # cheap audio brief
    # some environments don’t have gTTS so we fail silently
    try:
        from gtts import gTTS
    except Exception:
        return

    brief = (text or "").strip()[:280]  # hard cap so it’s not yapping for 30 seconds
    if not brief:
        return

    # temp file bc gtts writes to disk
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as fp:
        path = fp.name

    try:
        tts = gTTS(text=brief, lang="en")
        tts.save(path)

        # embed as base64 so streamlit can autoplay without hosting a file
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")

        st.markdown(
            f'<audio autoplay="true"><source src="data:audio/mp3;base64,{b64}"></audio>',
            unsafe_allow_html=True,
        )
    finally:
        # clean up temp file
        # (had a bug where tmp files stacked up… laptop fans went insane)
        try:
            os.remove(path)
        except Exception:
            pass


def init_state():
    # streamlit reruns the script top-to-bottom constantly,
    # so session_state is basically our "memory"
    if "manual_pages" not in st.session_state:
        st.session_state.manual_pages = []
        st.session_state.manual_chunks = []
        st.session_state.manual_loaded = False

    if "audit_log" not in st.session_state:
        st.session_state.audit_log = []  # list of dicts

    if "last_report" not in st.session_state:
        st.session_state.last_report = None


init_state()


def risk_level(r: int) -> str:
    # these thresholds are just nice buckets for UI
    # (and they match the gauge colors)
    if r >= 67:
        return "High"
    if r >= 34:
        return "Medium"
    return "Low"


def render_risk_gauge(risk: int):
    # gauge is CSS only, not a chart lib
    # simple = stable = less to break
    lvl = risk_level(int(risk))
    pct = max(0, min(100, int(risk)))

    st.markdown(
        f"""
<div class="vp-gauge">
  <div class="vp-gauge-top">
    <div class="vp-gauge-title">Risk level</div>
    <div class="vp-gauge-pill vp-gauge-pill-{lvl.lower()}">{lvl}</div>
  </div>
  <div class="vp-gauge-bar">
    <div class="vp-gauge-fill" style="width:{pct}%;"></div>
    <div class="vp-gauge-marker" style="left:{pct}%;"></div>
  </div>
  <div class="vp-gauge-foot">
    <span>0</span><span>50</span><span>100</span>
  </div>
</div>
        """,
        unsafe_allow_html=True,
    )


def draw_hazard_boxes(img: Image.Image, hazards: List[Dict[str, Any]]) -> Image.Image:
    # this is the “hazard radar” overlay
    # totally optional, but it sells the “spatial mapping” idea hard

    if not hazards:
        return img  # nothing to draw

    out = img.copy()
    draw = ImageDraw.Draw(out)

    W, H = out.size  # pixel dims

    # font loading is always annoying
    # (arial.ttf exists on some systems, not all, so we fall back)
    try:
        font = ImageFont.truetype("arial.ttf", 16)
    except Exception:
        font = ImageFont.load_default()

    for i, h in enumerate(hazards):
        bbox = h.get("bbox") or {}

        # normalized floats
        # sometimes model returns strings, so float(...) is safer
        x = float(bbox.get("x", 0.0))
        y = float(bbox.get("y", 0.0))
        w = float(bbox.get("w", 0.0))
        hh = float(bbox.get("h", 0.0))

        # “can’t localize it” case = zero bbox
        if x == 0.0 and y == 0.0 and w == 0.0 and hh == 0.0:
            continue

        # convert normalized bbox -> pixel bbox
        x1 = int(x * W)
        y1 = int(y * H)
        x2 = int((x + w) * W)
        y2 = int((y + hh) * H)

        # labels
        title = (h.get("title") or f"Hazard {i+1}").strip()
        sev = int(h.get("severity", 5))
        label = f"{title} ({sev}/10)"

        # box outline color
        # (kept consistent with UI accents)
        draw.rectangle([x1, y1, x2, y2], outline=(0, 120, 255), width=4)

        # label background
        # textbbox returns (x0,y0,x1,y1) so we grab width/height from [2:]
        tw, th = draw.textbbox((0, 0), label, font=font)[2:]
        pad = 6

        # background rectangle behind label text
        # if y1 is too close to top, clamp it so it doesn't go negative
        draw.rectangle(
            [x1, max(0, y1 - th - pad * 2), x1 + tw + pad * 2, y1],
            fill=(0, 120, 255),
        )

        draw.text(
            (x1 + pad, max(0, y1 - th - pad)),
            label,
            fill=(255, 255, 255),
            font=font,
        )

    return out


# ---------------------------
# Sidebar
# ---------------------------

# lottie animation - nice but not required
lottie = load_lottie("https://lottie.host/62539097-f052-474c-8f15-776269229606/G7K0mHjX5i.json")

with st.sidebar:
    # sidebar is basically the “control panel”
    if lottie:
        st_lottie(lottie, height=140)

    # branding
    st.markdown('<div class="vp-brand">VisionPath</div>', unsafe_allow_html=True)
    st.markdown('<div class="vp-sub">v3.0 — Safety + Compliance Copilot</div>', unsafe_allow_html=True)
    st.markdown('<div class="vp-pill"><span class="vp-dot"></span> SYSTEM ONLINE</div>', unsafe_allow_html=True)

    st.divider()

    # navigation
    # i tried tabs first, but sidebar radio is more reliable on mobile
    page = st.radio(
        "Navigation",
        ["Live Scan", "Monitor Mode", "Manual Q&A", "Audit Log", "Export Center"],
        index=0,
    )

    st.divider()

    # model protocol mode
    # (just changes prompt intent basically)
    mode = st.selectbox(
        "AI Protocol",
        ["Contextual Awareness", "Hazard Detection", "Accessibility Assistant", "Workplace Compliance"],
        index=1,
    )

    # toggles
    privacy = st.toggle("Privacy Mode (Blur Faces)", value=True)   # keep ON for demo honestly
    audio = st.toggle("Audio Brief (Auto-play)", value=True)      # autoplay can be annoying but judges like it

    st.divider()

    # manual / PDF upload
    st.subheader("Knowledge Base")
    pdf = st.file_uploader("Upload Safety Manual (PDF)", type="pdf")

    if pdf:
        # NOTE: file_uploader is a stream, so read() once and store bytes
        pdf_bytes = pdf.read()

        # parse pages + create chunks for simple RAG
        pages = extract_pages(pdf_bytes)
        chunks = chunk_pages(pages)

        # stash in session state
        st.session_state.manual_pages = pages
        st.session_state.manual_chunks = chunks
        st.session_state.manual_loaded = True

        # no emojis
        st.success(f"Manual injected ({len(pages)} pages, {len(chunks)} chunks)")
    else:
        # leaving this empty felt confusing
        st.caption("Optional — manual improves compliance checks.")


# ---------------------------
# Header
# ---------------------------

# vp-page wrapper triggers the fade animation
# (this is why style.py has .vp-page)
st.markdown('<div class="vp-page">', unsafe_allow_html=True)

topL, topR = st.columns([1.4, 1])
with topL:
    # main title
    st.markdown('<div class="vp-title">Intelligence Console</div>', unsafe_allow_html=True)
    st.markdown('<div class="vp-sub">Scan → Detect → Verify → Track risk over time</div>', unsafe_allow_html=True)

with topR:
    # little “impact” pitch panel
    # (keeps the story obvious even if someone just opens the app cold)
    st.markdown(
        """
<div class="vp-card vp-impact">
  <div class="vp-impact-title">Impact</div>
  <div class="vp-impact-body">
    VisionPath detects hazards, maps them spatially, and verifies findings against your manual.
  </div>
</div>
        """,
        unsafe_allow_html=True,
    )

st.write("")

# metadata inputs
# these go into the report JSON so exports look real
meta1, meta2, meta3 = st.columns([1.2, 1.0, 0.8])
meta1.text_input(
    "Facility",
    placeholder="Facility / Location (e.g., Tower A, Level 12)",
    label_visibility="collapsed",
    key="facility",
)
meta2.text_input(
    "Inspection",
    placeholder="Inspection label (e.g., Evening sweep)",
    label_visibility="collapsed",
    key="inspection",
)
meta3.text_input(
    "Auditor",
    placeholder="Auditor / Team",
    label_visibility="collapsed",
    key="auditor",
)


# ---------------------------
# Core analysis pipeline
# ---------------------------

def analyze_image(pil_img: Image.Image, protocol: str) -> Dict[str, Any]:
    # build a generic “RAG query” based on mode
    rag_query = f"{protocol} safety hazards compliance checklist rules"
    manual_context = ""  # default empty

    # if we have a manual, retrieve top chunks
    if st.session_state.manual_loaded and st.session_state.manual_chunks:
        # super simple keyword overlap retrieval (fast + offline)
        top_chunks = retrieve(st.session_state.manual_chunks, rag_query, k=4)
        manual_context = build_context_snippet(top_chunks, max_chars=3200)  # token-ish budget

    # build prompt (forces JSON schema etc)
    prompt = build_analysis_prompt(protocol, manual_context)

    # ----------------
    # Agent 1
    # ----------------
    # multimodal inference: prompt + image
    report = run_gemini_analysis(model, prompt, pil_img)

    # computed fields
    hazards = report.get("hazards", []) or []
    report["risk_index"] = compute_risk_index(hazards)  # 0..100
    report["timestamp"] = datetime.now().isoformat(timespec="seconds")
    report["protocol"] = protocol
    report["manual_loaded"] = bool(st.session_state.manual_loaded)

    # ----------------
    # Agent 2 (verifier)
    # ----------------
    # this is the “AI safety” layer
    # also: if it breaks, the app still works bc it's behind try/except
    if DUAL_AGENT_VERIFICATION:
        try:
            audit = run_gemini_verification(model, manual_context, report, pil_img)
            report["verification"] = audit

            # if flagged + corrected report exists, we swap it in
            if audit.get("verdict") == "flag" and isinstance(audit.get("corrected_report"), dict):
                corrected = audit["corrected_report"]

                # keep metadata + computed fields consistent
                # (otherwise exports lose facility/inspection info which looks dumb)
                corrected["facility"] = report.get("facility", "")
                corrected["inspection"] = report.get("inspection", "")
                corrected["auditor"] = report.get("auditor", "")
                corrected["timestamp"] = report.get("timestamp")
                corrected["protocol"] = report.get("protocol")
                corrected["manual_loaded"] = report.get("manual_loaded")

                hazards2 = corrected.get("hazards", []) or []
                corrected["risk_index"] = compute_risk_index(hazards2)

                corrected["verification"] = audit
                report = corrected

        except Exception as e:
            # do NOT kill demo bc verifier API did something weird
            report["verification"] = {
                "verdict": "flag",
                "confidence": 0.2,
                "issues": [
                    {
                        "type": "other",
                        "message": f"Verifier error: {e}",
                        "hazard_index": 0,
                    }
                ],
            }

    return report


def diff_reports(prev: Dict[str, Any], cur: Dict[str, Any]) -> Dict[str, Any]:
    # compare hazard titles between scans
    # super rough but works for "new hazards" / "resolved hazards"
    if not prev:
        return {"changed": False, "notes": ["No previous scan to compare."]}

    prev_titles = set(h.get("title", "").strip().lower() for h in (prev.get("hazards", []) or []))
    cur_titles = set(h.get("title", "").strip().lower() for h in (cur.get("hazards", []) or []))

    added = sorted(list(cur_titles - prev_titles))
    removed = sorted(list(prev_titles - cur_titles))

    notes = []
    if added:
        notes.append("New hazards: " + ", ".join(added[:6]))  # cap to avoid giant chip wall
    if removed:
        notes.append("Resolved hazards: " + ", ".join(removed[:6]))

    pr = prev.get("risk_index")
    cr = cur.get("risk_index")
    if pr is not None and cr is not None and pr != cr:
        notes.append(f"Risk changed: {pr} → {cr}")

    return {
        "changed": bool(added or removed or (pr != cr)),
        "notes": notes or ["No significant changes detected."],
    }


# ---------------------------
# Page: Live Scan
# ---------------------------

if page == "Live Scan":
    # 2-column layout: capture (left) / run + preview (right)
    c1, c2 = st.columns([1.2, 1])

    with c1:
        # left card
        st.markdown('<div class="vp-card">', unsafe_allow_html=True)
        st.markdown('<div class="vp-h2">Environmental Scan</div>', unsafe_allow_html=True)
        st.caption("Capture an image and run a structured analysis.")

        # camera input = the simplest reliable option
        # (webrtc streaming is cool but adds dependencies)
        img_file = st.camera_input("Scanner Active")

        st.markdown("</div>", unsafe_allow_html=True)

    with c2:
        # right card
        st.markdown('<div class="vp-card">', unsafe_allow_html=True)
        st.markdown('<div class="vp-h2">Neural Assessment</div>', unsafe_allow_html=True)
        st.caption("Detects hazards, maps them spatially, and verifies findings.")

        img = None
        if img_file:
            # decode + optional privacy blur
            img = Image.open(img_file).convert("RGB")

            # blur faces for privacy
            # (strength=31 is the sweet spot — see privacy.py comment)
            if privacy:
                img = blur_faces_pil(img, strength=31)

            # preview
            st.image(img, use_container_width=True)

            # run
            run = st.button("Execute analysis", type="primary")

            if run:
                # stepper is pure UI sugar but it makes it feel “alive”
                step = st.empty()
                prog = st.progress(0)

                steps = [
                    "Calibrating scan…",            # whatever that means, but it looks cool
                    "Detecting hazards…",
                    "Mapping hazards (spatial)…",
                    "Dual-agent verification…",
                    "Generating report…",
                ]

                # timing tuned so it doesn’t feel fake-slow
                # (also avoids judges thinking it’s instant = suspicious)
                for i, msg in enumerate(steps):
                    step.info(msg)
                    prog.progress(int((i + 1) * 100 / len(steps)))
                    time.sleep(0.12)

                try:
                    report = analyze_image(img, mode)

                    # store
                    st.session_state.last_report = report
                    st.session_state.audit_log.insert(0, report)

                    step.success("Report generated.")
                except Exception as e:
                    # bad scan / API hiccup / JSON parse stuff
                    step.error(f"Engine error: {e}")

        else:
            # nothing uploaded yet
            st.info("System ready. Capture an image to begin.")

        st.markdown("</div>", unsafe_allow_html=True)

    # ---------------------------
    # Full-width report
    # ---------------------------

    report = st.session_state.last_report
    if report:
        # compare to previous scan (if any)
        prev = st.session_state.audit_log[1] if len(st.session_state.audit_log) > 1 else None
        delta = diff_reports(prev, report)

        # extract fields
        risk = int(report.get("risk_index", 0))
        hazards = report.get("hazards", []) or []
        compliance = report.get("compliance", []) or []
        verification = report.get("verification") or {}

        st.write("")
        st.markdown('<div class="vp-card vp-report">', unsafe_allow_html=True)
        st.markdown('<div class="vp-h2">Report</div>', unsafe_allow_html=True)

        # left = gauge, right = KPI tiles
        left, right = st.columns([1, 1.2])
        with left:
            render_risk_gauge(risk)
        with right:
            # custom KPI grid (css)
            st.markdown(
                f"""
<div class="vp-kpi-grid">
  <div class="vp-kpi"><div class="vp-kpi-l">Risk index</div><div class="vp-kpi-v">{risk}</div></div>
  <div class="vp-kpi"><div class="vp-kpi-l">Detected issues</div><div class="vp-kpi-v">{len(hazards)}</div></div>
  <div class="vp-kpi"><div class="vp-kpi-l">Policy checks</div><div class="vp-kpi-v">{len(compliance)}</div></div>
</div>
                """,
                unsafe_allow_html=True,
            )

        # verifier banner
        # if it flags, show issues
        if verification:
            verdict = verification.get("verdict", "pass")
            conf = verification.get("confidence", 0.0)

            if verdict == "pass":
                st.success(f"Dual-agent verification: PASS (confidence {conf:.2f})")
            else:
                st.warning(f"Dual-agent verification: FLAGGED (confidence {conf:.2f})")
                issues = verification.get("issues", []) or []
                for it in issues[:6]:
                    st.write("•", it.get("message", ""))

        # delta chips
        st.markdown("#### Change since last scan")
        for n in delta.get("notes", []):
            st.markdown(f"<div class='vp-chip'>{n}</div>", unsafe_allow_html=True)

        # summary
        st.markdown("#### Summary")
        st.write(report.get("summary", ""))

        # spatial overlay
        st.markdown("#### Hazard Radar (Spatial Map)")
        annotated = draw_hazard_boxes(img, hazards) if img is not None else None
        if annotated is not None:
            st.image(
                annotated,
                use_container_width=True,
                caption="Hazards mapped with normalized bounding boxes",
            )

        # hazards list
        st.markdown("#### Hazards")
        if not hazards:
            st.success("No hazards flagged.")
        else:
            for h in hazards:
                title = h.get("title", "Hazard")
                sev = int(h.get("severity", 5))
                cat = h.get("category", "other")

                with st.expander(f"{title} • {sev}/10 • {cat}"):
                    st.write("Evidence:", h.get("evidence", ""))
                    st.write("Immediate action:", h.get("immediate_action", ""))

                    bbox = h.get("bbox") or {}
                    st.caption(
                        f"bbox (normalized): x={bbox.get('x',0):.2f}, y={bbox.get('y',0):.2f}, w={bbox.get('w',0):.2f}, h={bbox.get('h',0):.2f}"
                    )

                    ref = (h.get("manual_reference", "") or "").strip()
                    if ref:
                        st.caption(ref)

        # compliance
        st.markdown("#### Compliance")
        if not compliance:
            st.info("Upload a manual to enable policy checks.")
        else:
            for r in compliance[:12]:
                rule = r.get("rule", "Rule")
                status = r.get("status", "unknown")
                reason = r.get("reason", "")
                st.write(f"- {rule} — {status}: {reason}")

                ref = (r.get("reference", "") or "").strip()
                if ref:
                    st.caption(ref)

        # checklist
        st.markdown("#### Recommended checklist")
        for item in (report.get("recommended_checklist", []) or [])[:10]:
            st.markdown(f"<div class='vp-check'>• {item}</div>", unsafe_allow_html=True)

        # audio
        if audio:
            speak_autoplay(report.get("audio_brief", report.get("summary", "")))

        st.markdown("</div>", unsafe_allow_html=True)


# ---------------------------
# Page: Monitor Mode
# ---------------------------

elif page == "Monitor Mode":
    # optional page, kept mostly unchanged
    st.markdown('<div class="vp-card">', unsafe_allow_html=True)
    st.markdown('<div class="vp-h2">Monitor Mode</div>', unsafe_allow_html=True)
    st.caption("Live webcam stream + periodic AI checks (optional).")
    st.markdown("</div>", unsafe_allow_html=True)

    # dependency warning
    st.warning("To enable live streaming: pip install streamlit-webrtc av (then restart Streamlit).")

    try:
        from streamlit_webrtc import webrtc_streamer, VideoTransformerBase
        import av

        class VideoProcessor(VideoTransformerBase):
            def __init__(self):
                self.last_frame = None  # keeps most recent frame

            def recv(self, frame):
                # convert to numpy array, store, return as video frame
                arr = frame.to_ndarray(format="rgb24")
                self.last_frame = arr
                return av.VideoFrame.from_ndarray(arr, format="rgb24")

        run_live = st.toggle("Enable live stream", value=False)

        if run_live:
            ctx = webrtc_streamer(
                key="vp",
                video_processor_factory=VideoProcessor,
                media_stream_constraints={"video": True, "audio": False},
            )

            if ctx.video_processor and st.button("Run check on current frame", type="primary"):
                arr = ctx.video_processor.last_frame

                if arr is None:
                    st.info("No frame yet — give it a second.")
                else:
                    img = Image.fromarray(arr)

                    if privacy:
                        img = blur_faces_pil(img, strength=31)

                    report = analyze_image(img, mode)

                    st.session_state.audit_log.insert(0, report)
                    st.session_state.last_report = report

                    st.success(f"Risk index: {report.get('risk_index')} — {report.get('summary','')}")

                    if audio:
                        speak_autoplay(report.get("audio_brief", ""))

    except Exception:
        # if dependency isn’t installed, we just show fallback info
        st.info("streamlit-webrtc not installed. Use Live Scan.")


# ---------------------------
# Page: Manual Q&A
# ---------------------------

elif page == "Manual Q&A":
    st.markdown('<div class="vp-card">', unsafe_allow_html=True)
    st.markdown('<div class="vp-h2">Manual Q&A</div>', unsafe_allow_html=True)
    st.caption("Ask a question and get a page-aware answer. Upload a PDF manual first.")
    st.markdown("</div>", unsafe_allow_html=True)

    if not st.session_state.manual_loaded:
        st.info("Upload a PDF manual in the sidebar to enable Q&A.")
    else:
        q = st.text_input(
            "Ask a compliance / safety question",
            placeholder="e.g., What does the manual say about keeping exits clear?",
        )

        if st.button("Answer from manual", type="primary") and q.strip():
            # retrieve relevant chunks
            top_chunks = retrieve(st.session_state.manual_chunks, q, k=5)
            ctx = build_context_snippet(top_chunks, max_chars=3400)

            # prompt is strict-ish so it doesn’t hallucinate outside manual
            prompt = f"""
You are a policy assistant. Use only the manual context below.
If the answer is not in the context, say: Not found in provided manual excerpts.

Manual excerpts:
{ctx}

Question:
{q}

Return:
- A direct answer (2-6 sentences)
- Then a short 'Citations' list containing the page tags you used (like [Manual p.3]).
"""
            res = model.generate_content(prompt)
            st.markdown(res.text)


# ---------------------------
# Page: Audit Log
# ---------------------------

elif page == "Audit Log":
    st.markdown('<div class="vp-card">', unsafe_allow_html=True)
    st.markdown('<div class="vp-h2">Audit Log</div>', unsafe_allow_html=True)
    st.caption("Every scan becomes a time-series dataset for facility managers.")
    st.markdown("</div>", unsafe_allow_html=True)

    log = st.session_state.audit_log

    if not log:
        st.info("No scans yet. Run Live Scan to generate your first record.")
    else:
        # Risk over time chart
        # makes it feel like a platform, not a one-off scanner
        rows = []
        for r in log[:200]:
            ts = r.get("timestamp")
            risk = r.get("risk_index")
            if ts is not None and risk is not None:
                rows.append({"timestamp": ts, "risk_index": int(risk)})

        if rows:
            df = pd.DataFrame(rows)
            df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
            df = df.dropna(subset=["timestamp"]).sort_values("timestamp")

            st.markdown('<div class="vp-card">', unsafe_allow_html=True)
            st.markdown('<div class="vp-h2" style="margin-bottom:6px;">Risk over time</div>', unsafe_allow_html=True)

            # using streamlit line_chart because it’s stable + fast
            st.line_chart(df.set_index("timestamp")["risk_index"])

            st.markdown("</div>", unsafe_allow_html=True)

        # log entries
        for i, r in enumerate(log[:20]):
            ts = r.get("timestamp", "")
            risk = r.get("risk_index", "")
            summ = r.get("summary", "")

            with st.expander(f"#{i+1} — {ts} • Risk {risk}"):
                st.write(summ)
                st.json(r)


# ---------------------------
# Page: Export Center
# ---------------------------

elif page == "Export Center":
    st.markdown('<div class="vp-card">', unsafe_allow_html=True)
    st.markdown('<div class="vp-h2">Export Center</div>', unsafe_allow_html=True)
    st.caption("Download audit-ready artifacts.")
    st.markdown("</div>", unsafe_allow_html=True)

    r = st.session_state.last_report

    if not r:
        st.info("Run a scan first (Live Scan) to generate a report.")
    else:
        colA, colB = st.columns(2)

        with colA:
            st.markdown("### PDF report")
            pdf_bytes = export_pdf_bytes(r)
            st.download_button(
                "Download PDF",
                data=pdf_bytes,
                file_name="visionpath_report.pdf",
                mime="application/pdf",
            )

        with colB:
            st.markdown("### JSON artifact")
            js_bytes = export_json_bytes(r)
            st.download_button(
                "Download JSON",
                data=js_bytes,
                file_name="visionpath_report.json",
                mime="application/json",
            )

        st.markdown("### Export full audit log")
        if st.session_state.audit_log:
            full = {
                "exported_at": datetime.now().isoformat(timespec="seconds"),
                "records": st.session_state.audit_log[:200],
            }
            st.download_button(
                "Download audit log JSON",
                data=export_json_bytes(full),
                file_name="visionpath_audit_log.json",
                mime="application/json",
            )

# close vp-page wrapper div
st.markdown("</div>", unsafe_allow_html=True)
