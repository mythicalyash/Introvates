from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.services.affect_engine import EmotionalEngine, AffectState

app = FastAPI(
    title="MEMORA AI Platform API",
    description="Family memory preservation and emotionally adaptive AI engine",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = EmotionalEngine()

@app.get("/")
def root():
    return {
        "platform": "MEMORA",
        "status": "operational",
        "vision": "Preserving memories. Building meaningful interactions. Advancing emotional AI."
    }

@app.get("/api/v1/affect/state", response_model=AffectState)
def get_affect_state():
    """Retrieve current computational affect state."""
    return engine.state

@app.post("/api/v1/affect/update", response_model=AffectState)
def update_affect(sentiment: float = 0.0, familiarity: float = 0.5, ambiguity: float = 0.0):
    """Simulate affect transition from conversational cues."""
    return engine.update_from_interaction(sentiment, familiarity, ambiguity)
