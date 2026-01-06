def inject_global_styles():
    import streamlit as st  # local import bc streamlit does weird stuff on some runners

    # dumping CSS straight into Streamlit. not elegant but it’s the only way to fully control the UI.
    # tried doing smaller snippets and it got impossible to reason about fast

    st.markdown(
        """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;800&display=swap');

/* Inter bc it’s basically the default “modern SaaS dashboard” font.
   also it looks decent at small sizes (Streamlit loves tiny text…) */
:root{
  --bg0:#f6fbff;
  --bg1:#eefdf7;
  --ink:#0b1220;
  --muted: rgba(11,18,32,0.62);
  --card: rgba(255,255,255,0.78);
  --stroke: rgba(7, 22, 40, 0.10);
  --accent1:#36d1dc;
  --accent2:#5b86e5;
  --accent3:#42e695;
  --shadow: 0 20px 60px rgba(9, 30, 66, 0.10);
}

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

/* kill streamlit chrome
   (the header + toolbar makes it feel like a prototype, so… gone) */
header[data-testid="stHeader"]{ background: transparent !important; }
div[data-testid="stToolbar"]{ visibility: hidden !important; height: 0 !important; }
#MainMenu { visibility: hidden !important; }
footer { visibility: hidden !important; }

/* background
   bright, clean, not the “dark hacker terminal” thing.
   soft gradients so it looks like an actual product and not a notebook. */
[data-testid="stAppViewContainer"], .stApp{
  background:
    radial-gradient(900px 700px at 12% 12%, rgba(54,209,220,0.28), transparent 58%),
    radial-gradient(900px 700px at 88% 16%, rgba(91,134,229,0.22), transparent 58%),
    radial-gradient(1000px 800px at 50% 105%, rgba(66,230,149,0.18), transparent 60%),
    linear-gradient(180deg, var(--bg0) 0%, var(--bg1) 100%) !important;
  color: var(--ink) !important;
}

.block-container{
  padding-top: 1.2rem;
  padding-bottom: 2.2rem;
  max-width: 1220px;
  /* if this looks weird on smaller screens, blame streamlit’s layout math */
}

/* page fade
   little animation so page changes don’t feel “dead”.
   (had a janky flicker earlier, this is the least-bad version) */
.vp-page{ animation: vpFade 380ms ease both; }
@keyframes vpFade{
  from{ opacity:0; transform: translateY(6px); filter: blur(2px); }
  to{ opacity:1; transform: translateY(0); filter: blur(0); }
}

/* sidebar
   keep it slightly frosted so it’s separate from the main canvas.
   glassy sidebar makes navigation feel like an app. */
section[data-testid="stSidebar"]{
  background: rgba(255,255,255,0.70) !important;
  border-right: 1px solid var(--stroke);
  backdrop-filter: blur(16px);
}
section[data-testid="stSidebar"] *{ color: var(--ink); }

/* typography
   consistent sizing so it doesn’t look like random Streamlit defaults */
.vp-brand{ font-size: 34px; font-weight: 800; letter-spacing: -0.03em; margin: 4px 0 2px 0; }
.vp-title{ font-size: 40px; font-weight: 800; letter-spacing: -0.03em; margin: 0 0 2px 0; }
.vp-h2{ font-size: 26px; font-weight: 800; letter-spacing: -0.02em; margin: 2px 0 10px 0; }
.vp-sub{ color: var(--muted); font-size: 13px; }

/* status pill
   tiny “system online” thing.
   mostly for vibes + quick “is it running?” indicator */
.vp-pill{
  display:inline-flex; align-items:center; gap:10px;
  padding:7px 12px; border:1px solid var(--stroke);
  border-radius: 999px; background: rgba(255,255,255,0.70);
  color: rgba(11,18,32,0.74); font-size: 12px;
  box-shadow: 0 10px 30px rgba(9,30,66,0.06);
}
.vp-dot{
  width:9px; height:9px; border-radius:50%;
  background: #1fd79a;
  box-shadow: 0 0 0 6px rgba(31,215,154,0.22);
  animation: pulse 1.2s ease-in-out infinite;
}
@keyframes pulse{
  0%,100% { transform: scale(1); opacity:0.9; }
  50% { transform: scale(1.18); opacity:1; }
}

/* cards
   main “product” look comes from these.
   glassmorphism helps separate different panels without hard borders */
.vp-card{
  background: var(--card);
  border: 1px solid var(--stroke);
  border-radius: 22px;
  padding: 18px 20px;
  box-shadow: var(--shadow);
  backdrop-filter: blur(12px);
  transition: transform 180ms ease, box-shadow 180ms ease;
}
.vp-card:hover{
  transform: translateY(-2px);
  box-shadow: 0 28px 70px rgba(9,30,66,0.14);
}
.vp-impact-title{ font-weight: 800; margin-bottom: 6px; }
.vp-impact-body{ color: rgba(11,18,32,0.70); font-size: 13px; }

/* buttons
   gradient button so it doesn’t look like default Streamlit.
   hover is subtle so it still feels “professional”, not game UI */
.stButton>button{
  background: linear-gradient(135deg, var(--accent1), var(--accent2));
  color: white;
  border: none;
  border-radius: 14px;
  padding: 0.72rem 1.12rem;
  font-weight: 800;
  box-shadow: 0 16px 38px rgba(91,134,229,0.22);
  transition: transform 150ms ease, box-shadow 150ms ease, filter 150ms ease;
}
.stButton>button:hover{
  transform: translateY(-1px);
  box-shadow: 0 20px 46px rgba(54,209,220,0.22);
  filter: saturate(1.1);
}

/* inputs
   default Streamlit inputs look kinda “webform” so we polish them */
.stTextInput input, .stSelectbox div[data-baseweb="select"]{
  background: rgba(255,255,255,0.88) !important;
  border: 1px solid rgba(7,22,40,0.12) !important;
  border-radius: 14px !important;
  color: var(--ink) !important;
}
.stTextInput input:focus{
  outline: none !important;
  box-shadow: 0 0 0 4px rgba(54,209,220,0.18) !important;
}

/* expander
   used for hazards/compliance, so make it feel like an accordion component */
details{
  background: rgba(255,255,255,0.72) !important;
  border: 1px solid rgba(7,22,40,0.12) !important;
  border-radius: 16px !important;
  padding: 6px 10px !important;
}

/* camera/image
   random bug earlier where the camera feed looked square + nasty on safari.
   rounding + border here makes it consistent. */
div[data-testid="stCameraInput"] img,
div[data-testid="stCameraInput"] video,
.stImage img{
  border-radius: 16px !important;
  border: 1px solid rgba(7,22,40,0.10) !important;
}

/* KPI tiles
   streamlit metrics are fine but i wanted a cleaner grid style too */
.vp-kpi-grid{
  display:grid;
  grid-template-columns: repeat(3, minmax(0,1fr));
  gap: 14px;
  margin: 8px 0 12px 0;
}
.vp-kpi{
  background: rgba(255,255,255,0.72);
  border: 1px solid rgba(7,22,40,0.10);
  border-radius: 18px;
  padding: 14px 14px;
}
.vp-kpi-l{ color: rgba(11,18,32,0.55); font-size: 12px; font-weight: 700; }
.vp-kpi-v{ color: rgba(11,18,32,0.92); font-size: 30px; font-weight: 800; margin-top: 6px; }

/* chips
   little tags / pills used around the UI */
.vp-chip{
  display:inline-flex;
  align-items:center;
  padding: 6px 10px;
  border-radius: 999px;
  border: 1px solid rgba(7,22,40,0.10);
  background: rgba(255,255,255,0.72);
  margin: 6px 8px 0 0;
  color: rgba(11,18,32,0.70);
  font-size: 12px;
  font-weight: 700;
}

/* checklist */
.vp-check{
  padding: 6px 0;
  color: rgba(11,18,32,0.78);
}

/* alerts
   streamlit alert boxes are super harsh by default */
div[data-testid="stAlert"]{
  border-radius: 16px !important;
  border: 1px solid rgba(7,22,40,0.10) !important;
  background: rgba(255,255,255,0.72) !important;
}

/* progress bar
   makes the stepper / loading feel more “product” */
div[data-testid="stProgressBar"] > div{
  height: 8px !important;
  border-radius: 999px !important;
}
div[data-testid="stProgressBar"]{
  border-radius: 999px !important;
  overflow: hidden !important;
}

/* ---------------------------
   Risk Gauge (NEW)
--------------------------- */
/* yeah this is pure CSS.
   could have used a chart lib but i didn’t want another dependency for one bar */
.vp-gauge{
  background: rgba(255,255,255,0.72);
  border: 1px solid rgba(7,22,40,0.10);
  border-radius: 18px;
  padding: 14px 14px;
}
.vp-gauge-top{
  display:flex;
  align-items:center;
  justify-content:space-between;
  margin-bottom: 10px;
}
.vp-gauge-title{
  font-size: 12px;
  font-weight: 800;
  color: rgba(11,18,32,0.62);
}
.vp-gauge-pill{
  font-size: 12px;
  font-weight: 900;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid rgba(7,22,40,0.10);
}
.vp-gauge-pill-low{
  background: rgba(54,209,220,0.14);
  color: rgba(0,90,140,0.95);
  border-color: rgba(54,209,220,0.35);
}
.vp-gauge-pill-medium{
  background: rgba(255,180,60,0.16);
  color: rgba(150,90,0,0.95);
  border-color: rgba(255,180,60,0.30);
}
.vp-gauge-pill-high{
  background: rgba(255,80,120,0.14);
  color: rgba(160,0,40,0.95);
  border-color: rgba(255,80,120,0.30);
}

.vp-gauge-bar{
  position: relative;
  height: 14px;
  border-radius: 999px;
  overflow: hidden;
  border: 1px solid rgba(7,22,40,0.10);
  background: linear-gradient(
    90deg,
    rgba(54,209,220,0.75),
    rgba(255,190,80,0.75),
    rgba(255,80,120,0.75)
  );
}
.vp-gauge-fill{
  position:absolute;
  left:0; top:0; bottom:0;
  background: rgba(255,255,255,0.30);
}
.vp-gauge-marker{
  position:absolute;
  top:-6px;
  width: 3px;
  height: 26px;
  background: rgba(11,18,32,0.80);
  border-radius: 999px;
  transform: translateX(-1px);
}
.vp-gauge-foot{
  display:flex;
  justify-content:space-between;
  font-size: 11px;
  color: rgba(11,18,32,0.55);
  margin-top: 8px;
}
</style>
        """,
        unsafe_allow_html=True,
    )
