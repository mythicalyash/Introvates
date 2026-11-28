# MEMORA — Product, AI Engineering & Commercialisation Blueprint

**Document purpose:** Team execution plan  
**Project vision:** Build an AI-powered family memory platform that preserves personal stories, communication styles and memories, and makes them interactively accessible through emotionally adaptive AI.

**Planning horizon:** 18 months  
**Initial market:** India  
**Long-term ambition:** International family memory and interaction platform

---

# 1. Our mission and product vision

## What are we building?

MEMORA is not simply an AI chatbot or a video-recording device.

It is a platform that allows families to preserve a person's memories, stories, voice and characteristic communication style, then interact with an AI representation grounded in that person's authorised information.

The platform will have:
1. A physical Memory Hub.
2. A 2D digital human for normal screen-based interaction.
3. An optional 3D spatial experience using AR glasses.
4. Remote family access.
5. Long-term memory storage.
6. An emotionally adaptive interaction engine.
7. A system for adding, correcting and managing memories.

**Core product principle:** The same AI brain should power the screen-based and spatial experiences. AR glasses are a presentation layer, not a separate AI system.

## Our long-term vision

Become a trusted platform for preserving and interacting with family memories across generations.

We will start with family memory preservation and progressively expand into personalised digital representations, family knowledge systems and emotionally adaptive AI.

---

# 2. Product architecture — what we must build

## Complete system diagram

```text
                   MEMORA PLATFORM
                         |
          +--------------+--------------+
          |                             |
     MEMORY HUB                    REMOTE ACCESS
          |                             |
          +--------------+--------------+
                         |
                  USER INTERFACE
                         |
          +--------------+--------------+
          |                             |
     2D DIGITAL HUMAN             3D AR HUMAN
          |                             |
          +--------------+--------------+
                         |
                    AI ENGINE
                         |
     +-------------------+-------------------+
     |                   |                   |
PERSONALITY MODEL   EMOTIONAL ENGINE    CONVERSATION MODEL
     |                   |                   |
     +-------------------+-------------------+
                         |
                  MEMORY ENGINE
                         |
          +--------------+--------------+
          |              |              |
       STORIES         VOICE        PREFERENCES
          |              |              |
          +--------------+--------------+
                         |
                 SECURE DATABASE
                         |
              CONSENT AND SECURITY
```

## The seven main modules

| Module | Responsibility | Deliverable |
|---|---|---|
| 1. Memory ingestion | Collect authorised recordings, stories and documents | Memory upload pipeline |
| 2. Memory intelligence | Extract facts, people, events and relationships | Searchable memory database |
| 3. Personality engine | Reconstruct communication style and preferences | Consistent digital personality |
| 4. Emotional engine | Interpret conversational context and maintain affect state | Emotional state engine |
| 5. Conversation engine | Generate grounded, context-aware responses | AI conversation system |
| 6. Digital human | Generate voice, face and gestures | 2D and optional 3D interface |
| 7. Security and control | Permissions, deletion, access and consent | Secure family platform |

---

# 3. Detailed technical development plan

## Module A — Memory ingestion and intelligence
- Convert a person's authorised information into structured, searchable memories.
- Ingestion pipeline: Consent verification -> Audio/Video/Doc processing -> STT/OCR -> Entity/Event Extraction -> Classification -> Human in the loop review -> Vector DB (pgvector) -> Retrieval.

## Module B — Personality reconstruction
- Speaking style, common vocabulary, communication tone, explicit preferences/values, narration style, authorised voice clone.
- Prompting + RAG first before fine-tuning.

## Module C — Emotional intelligence engine
- Persistent affect variables: Valence, Arousal, Curiosity, Frustration, Social closeness, Confidence.
- Internal affect state transitions logged per conversation turn.

## Module D — Conversation intelligence
- Grounded RAG with strict citation and confidence boundaries.
- Admitting uncertainty, safety validation against hallucination.

## Module E — Voice and digital human
- V1: 2D avatar (SadTalker/LivePortrait/HeyGen-like), voice clone (ElevenLabs/XTTS), lip sync.
- V2: AR spatial 3D human.

## Module F — Backend and security
- Auth, family accounts, role-based access, DPDP Act 2023 / DPDP Rules 2025 compliance, deletion workflows.
