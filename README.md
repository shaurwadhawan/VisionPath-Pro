# VisionPath Pro 
### *Empowering the Visually Impaired through Multi-modal AI Spatial Intelligence*

VisionPath is an **Accessibility Pilot** designed to bridge the gap between complex physical environments and meaningful, safety-first information. Unlike standard AI chatbots, VisionPath is grounded in expert knowledge through **Retrieval-Augmented Generation (RAG)**.

## Key Features
- **Neural Environmental Assessment:** Real time hazard detection using Gemini 2.5 Flash.
- **Expert-Grounded Compliance:** Ingests professional safety manuals to provide verified advice.
- **Privacy-First Design:** Automated face blurring to protect bystander identity in public spaces.
- **Accessibility Audio Briefs:** Instant voice feedback for eyes free navigation.

## Technical Architecture


Built using a modular Python architecture:
- **Core Engine:** JSON-enforced AI prompting for structured data handling.
- **RAG Pipeline:** Page-aware PDF indexing via PyMuPDF.
- **UI/UX:** High-fidelity Glassmorphism dashboard built on Streamlit.

## Installation
1. Clone the repo: `git clone https://github.com/YOUR_USERNAME/VisionPath-Pro.git`
2. Install dependencies: `pip install -r requirements.txt`
3. Setup `.env` with your `GOOGLE_API_KEY`.
4. Run: `python3 -m streamlit run app.py`
