"""
MEMORA Emotional Intelligence Engine (Module C)
Computational Affect State Model based on:
- Valence: Positive/Negative affect dimension (-1.0 to 1.0)
- Arousal: Calm/Activated dimension (0.0 to 1.0)
- Curiosity: Computational interest in topic (0.0 to 1.0)
- Frustration: Task or interaction difficulty (0.0 to 1.0)
- Social Closeness: Modeled conversational familiarity (0.0 to 1.0)
- Confidence: Confidence in AI interpretation (0.0 to 1.0)
"""

from pydantic import BaseModel, Field

class AffectState(BaseModel):
    valence: float = Field(0.2, ge=-1.0, le=1.0, description="Affect dimension: -1.0 (unpleasant) to 1.0 (pleasant)")
    arousal: float = Field(0.4, ge=0.0, le=1.0, description="Energy/activation: 0.0 (calm) to 1.0 (excited)")
    curiosity: float = Field(0.5, ge=0.0, le=1.0, description="Interest in exploring details: 0.0 to 1.0")
    frustration: float = Field(0.0, ge=0.0, le=1.0, description="Interaction difficulty: 0.0 to 1.0")
    social_closeness: float = Field(0.6, ge=0.0, le=1.0, description="Familiarity/warmth with speaker: 0.0 to 1.0")
    confidence: float = Field(0.8, ge=0.0, le=1.0, description="Confidence in memory certainty: 0.0 to 1.0")

class EmotionalEngine:
    def __init__(self, initial_state: AffectState = None):
        self.state = initial_state or AffectState()

    def update_from_interaction(self, user_sentiment: float, topic_familiarity: float, ambiguity_score: float) -> AffectState:
        """
        Updates internal affect state based on conversational input cues.
        """
        # Smooth update with momentum (0.7 prior, 0.3 new signal)
        new_valence = 0.7 * self.state.valence + 0.3 * user_sentiment
        self.state.valence = max(-1.0, min(1.0, round(new_valence, 3)))

        # If user expresses ambiguity or confusion, reduce confidence and increase curiosity/frustration
        if ambiguity_score > 0.6:
            self.state.confidence = max(0.1, round(self.state.confidence - 0.2, 3))
            self.state.curiosity = min(1.0, round(self.state.curiosity + 0.2, 3))
        else:
            self.state.confidence = min(1.0, round(self.state.confidence + 0.05, 3))

        # Social closeness increases gradually over warm interaction
        if user_sentiment > 0.2:
            self.state.social_closeness = min(1.0, round(self.state.social_closeness + 0.02, 3))

        return self.state

    def get_prompt_modifier(self) -> str:
        """
        Generates system prompt guidance reflecting current affect state.
        """
        tone_cues = []
        if self.state.valence > 0.3:
            tone_cues.append("Warm and fond")
        elif self.state.valence < -0.2:
            tone_cues.append("Subdued, reflective, and empathetic")
            
        if self.state.arousal > 0.6:
            tone_cues.append("Engaged and animated")
        else:
            tone_cues.append("Gentle and measured")

        if self.state.confidence < 0.5:
            tone_cues.append("Humble, admitting memory gaps without inventing facts")

        return f"[Affect Guidance: Tone={', '.join(tone_cues)}; Social Warmth={self.state.social_closeness:.2f}]"
