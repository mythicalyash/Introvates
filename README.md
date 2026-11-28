# MEMORA — AI-Powered Family Memory & Emotional Interaction Platform

> **"Preserving memories. Building meaningful interactions. Advancing emotional AI."**

MEMORA preserves personal stories, communication styles, and family heritage, making them interactively accessible across generations through grounded, emotionally adaptive AI.

---

## 🌟 Vision & Key Capabilities

- **Source-Grounded Memory RAG**: Extracts entities, life events, and verified facts from audio recordings, letters, and family videos. Never hallucinates fabricated personal statements.
- **Personality Reconstruction**: Captures speaking nuances, humor, vocabulary, and values without ungrounded deviations.
- **Emotionally Adaptive Affect Engine**: Maintains continuous internal affect states (Valence, Arousal, Curiosity, Frustration, Social Closeness, Confidence) for natural, empathetic interaction.
- **Multimodal Interface**: Designed for a 2D digital interactive avatar (screen-based) and future 3D AR spatial interaction.
- **Ethical & Compliant By Design**: Strict consent frameworks, family access control, and compliance with the India DPDP Act 2023 / DPDP Rules 2025.

---

## 🏗️ Repository Architecture

```text
├── backend/                  # FastAPI Core Backend
│   ├── app/
│   │   ├── api/              # REST & WebSocket Endpoints
│   │   ├── core/             # Configuration, Auth & Security
│   │   ├── models/           # DB Models & Pydantic Schemas
│   │   ├── services/         # Memory Ingestion, Affect Engine, RAG, Avatar
│   │   └── main.py           # Application Entrypoint
│   └── requirements.txt      # Python Dependencies
├── frontend/                 # Web / Interactive Avatar Interface (React/Next.js)
├── data/
│   ├── raw/                  # Authorized source recordings / transcripts
│   └── processed/            # Cleaned, chunked memory documents
├── docs/
│   └── BLUEPRINT.md          # 18-Month Product, Engineering & Business Roadmap
└── README.md
```

---

## 🚀 Quickstart (Backend Prototype)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open `http://localhost:8000/docs` to inspect the interactive Swagger API documentation.

---

## 🤝 Project Pitch & Team Recruitment

Want to join MEMORA as a contributor or co-founder? Check `docs/BLUEPRINT.md` or reach out to get involved in our core modules:
1. **AI/ML Lead & Researchers** (RAG, Whisper STT, Affective Computing)
2. **Full-Stack & Backend Engineers** (FastAPI, pgvector, React)
3. **Hardware / 3D Avatar Developers** (LivePortrait, WebRTC, Unity/AR)
