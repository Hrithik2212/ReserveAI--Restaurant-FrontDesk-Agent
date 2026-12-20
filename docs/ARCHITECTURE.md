# GoodFoods Hearth — System Architecture Blueprint

> **Assignment Reference:** Part 2 — Technical Implementation (60%) from [`CHALLENGE_STYATEMENT.txt`](../assigment/CHALLENGE_STYATEMENT.txt)
> **Companion Business & Use Case Doc:** [`USE_CASE.md`](./USE_CASE.md)
> **Scope of This Document:** End-to-end technical architecture blueprint for **GoodFoods Hearth**.
> **Brand & Dataset:** **GoodFoods Hearth** — modeled on **Brik Oven** (Bengaluru; see scraped reference data in `data/brikoven/`) and scaled to **60+ real and virtual outlets** across **Bengaluru, Chennai, and Hyderabad**.

---

## Architecture Summary

This document defines the end-to-end architecture for **GoodFoods Hearth's** personal AI front-desk system:

| Layer | Architecture |
| :--- | :--- |
| **Positioning** | Personal AI Front Desk (discovery, booking, reminders, launches, feedback, win-back, **Support Mode & staff relay**) |
| **Channels** | **Photon iMessage** (native contact list) + **React.js** web chat & Chat-to-Revenue Admin Dashboard |
| **Backend & Agent** | **FastAPI** async backend + single from-scratch main agent loop (**no LangChain**) + **MCP** tool layer (+ A2A contract seam) |
| **Primary LLM** | **Gemma 4 26B-A4B** (~3.8B active MoE params) + **5–10% A/B shadow router** (larger models / DeepSeek / Qwen 3) + fine-tuning flywheel *(Llama 3.1/3.3 8B kept as drop-in config swap)* |
| **Memory** | **Honcho-style Waking + Dreaming** reasoning memory (Peer Cards, companion preferences, compressed summaries) — *Hindsight evaluated as alternative* |
| **Dietary Safety** | **Model-driven guardrail layer** — fine-tuned dietary/allergen classifier &/or **typed Decisions API / Jev-style** evaluator with calibrated probabilities (`SAFE` / `UNSAFE` / `NEEDS_STAFF_CHECK`) — *no brittle hard SQL/regex filtering* |
| **Proactive Engine** | Durable **PostgreSQL-backed Scheduler / Queue** supporting user-driven, system-scheduled (jittered), and LLM-driven triggers |
| **Data Store** | **PostgreSQL + `pgvector`** (60+ venues across BLR/CHN/HYD, menu items, reservations, receipts, memories, feedback, offers, support tickets, staff notes, attribution events, A/B trajectories) |

---

## High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Channels["Channels & Surfaces"]
        IM["Photon iMessage Bridge (spectrum-ts / webhooks / tapbacks)"]
        WEB["React.js Web Chat (Demo & Android/Non-iOS Fallback)"]
        DASH["React.js Revenue & Support Dashboard"]
        STAFF["Host-Stand / Support Queue"]
    end

    subgraph API["FastAPI Backend Layer"]
        GW["Webhook & REST/SSE API Gateway"]
        AUTH["Identity Resolver (phone / Apple handle <-> user_id)"]
        TONE["Humanization, Anti-Slop & Reaction Layer"]
    end

    subgraph Core["Single Main Agent Core (From Scratch — No LangChain)"]
        AGENT["Agent Orchestrator (Bounded Tool-Calling Loop)"]
        PROMPT["Dynamic Prompt Composer (Persona + Peer Card + Summary + Trigger)"]
        MCP["MCP Tool Server (Validated Capability Registry)"]
        A2A["A2A Contract Seam (Future POS / Delivery / Concierge Agents)"]
    end

    subgraph Safety["Model-Driven Safety Guardrail Layer"]
        DIET["Dietary/Allergen Classifier & Jev / Decisions API (Calibrated p)"]
    end

    subgraph Models["Model Router & Fine-Tuning Flywheel"]
        PRIMARY["Primary: Gemma 4 26B-A4B (~3.8B active MoE) / Llama 8B Swap"]
        SHADOW["5-10% A/B Shadow: Frontier / DeepSeek / Qwen 3"]
        FLYWHEEL["PII-Redacted Trajectory Log -> SFT/DPO Distillation"]
    end

    subgraph Memory["Honcho-Style Reasoning Memory Layer"]
        WAKE["Waking Extractor (Real-Time Facts & Preferences)"]
        DREAM["Dreaming Worker (Async Deduction + Induction)"]
        SUM["Rolling Summarizer (Token-Budget Compression)"]
    end

    subgraph Proactive["Durable Scheduling & Trigger Engine"]
        SCHED["Postgres Job Queue (FOR UPDATE SKIP LOCKED + Jitter + Caps)"]
    end

    subgraph Data["PostgreSQL + pgvector"]
        DB[("Venues (60+), Menus, Reservations, Receipts, Users, Peer Cards, Memories, Tickets, Staff Notes, Offers, Attribution, A/B Logs")]
    end

    subgraph External["External Integrations (Adapters)"]
        POS["POS / Receipt Webhook (Simulated for Demo)"]
        GMAPS["Google Maps writereview?placeid= Link Builder"]
        PROMO["Promo / Coupon Engine"]
    end

    IM <--> GW
    WEB <--> GW
    DASH <--> GW
    GW <--> AUTH
    AUTH <--> AGENT
    AGENT <--> PROMPT
    AGENT <--> PRIMARY
    AGENT -. "5-10% shadow" .-> SHADOW
    PRIMARY --> FLYWHEEL
    SHADOW --> FLYWHEEL
    AGENT <--> MCP
    MCP -. "future partner calls" .-> A2A
    AGENT --> DIET
    DIET -->|"SAFE"| TONE
    DIET -. "NEEDS_STAFF_CHECK / BLOCK" .-> STAFF
    TONE --> GW
    MCP <--> DB
    MCP <--> PROMO
    MCP <--> GMAPS
    MCP --> SCHED
    MCP --> STAFF
    PROMPT <--> SUM
    PROMPT <--> DB
    AGENT --> WAKE
    WAKE --> DB
    DREAM <--> DB
    SCHED -->|"Scheduled / LLM-Driven Triggers"| AGENT
    SCHED -->|"Launch Eval"| DIET
    POS -->|"Receipt Webhook"| DB
    POS -->|"Enqueue T+3-4h Feedback"| SCHED
```

---

## Key Sequence Diagrams

### 1. Inbound Booking Flow (with Model-Driven Dietary Check & Staff Relay)

```mermaid
sequenceDiagram
    actor Guest
    participant Photon as "Photon iMessage / React"
    participant API as "FastAPI Gateway"
    participant Mem as "Memory (Peer Card + Summary)"
    participant Agent as "Single Agent (Gemma 4 26B-A4B)"
    participant MCP as "MCP Tool Server"
    participant Guard as "Dietary Guardrail (Classifier / Jev API)"
    participant DB as "Postgres + pgvector"
    participant Queue as "Scheduler Queue"

    Guest->>Photon: "Table for 4 Indiranagar tonight 8pm, friend is lactose-intolerant"
    Photon->>API: Webhook payload + user handle
    API->>Mem: Fetch Peer Card, companions, rolling summary
    API->>Agent: Compose prompt + trigger_type=USER_MESSAGE
    Agent->>MCP: search_restaurants(area="Indiranagar", party_size=4)
    MCP->>DB: Query venues & availability
    Agent->>MCP: search_menu_items(venue_id, vibe="wood-fired dairy-free")
    MCP->>DB: Vector + catalog fetch (full ingredient prose)
    Agent->>Guard: Evaluate (user+friend diet, dish descriptions, draft reply)
    Guard-->>Agent: {Marinara: SAFE p=0.97, Anna Pizza: UNSAFE p=0.99, Garlic Bread: NEEDS_STAFF_CHECK p=0.58}
    Note over Agent,Guard: Only SAFE items presented; NEEDS_STAFF_CHECK offers kitchen check via Support Mode
    Agent-->>Photon: Warm reply (max 3 venues + safe pick + offer to check Garlic Bread)
    Guest->>Photon: "Book Church Street instead, 12:00 tomorrow, name Aarav"
    Agent->>MCP: hold_table(...)
    MCP->>DB: Atomic 5-min hold
    Agent-->>Photon: Read-back summary & confirm prompt (+ tapback emoji if enabled)
    Guest->>Photon: "Yep confirm!"
    Agent->>MCP: confirm_booking(booking_id)
    MCP->>DB: Status -> CONFIRMED + attribution event
    MCP->>Queue: Enqueue T-60m reminder + jittered T-7m hold-window nudge
    Agent-->>Photon: "Locked in! We'll hold your table till 12:15."
    API->>Mem: Async Waking extraction (record friend's lactose note)
```

### 2. Post-Visit Receipt Feedback, Support Mode & Async Dreaming Loop

```mermaid
sequenceDiagram
    participant POS as "POS Receipt Webhook"
    participant DB as "Postgres + pgvector"
    participant Queue as "Scheduler Queue"
    participant Agent as "Single Agent"
    participant Guest as "Guest (iMessage / Web)"
    participant Staff as "Host-Stand / Support Staff"
    participant Dream as "Dreaming Worker"

    POS->>DB: Store receipt + ordered items (status=COMPLETED)
    POS->>Queue: Enqueue POST_VISIT_FEEDBACK (run_at = now + 3.5h ± jitter)
    Queue->>Agent: Fire trigger (receipt items + Peer Card)
    Agent->>Guest: "Hope lunch hit the spot — how was the Anna Pizza & Tiramisu?"
    alt Positive Sentiment
        Guest->>Agent: "Tiramisu was insane, great service!"
        Agent->>DB: record_feedback(rating=5, sentiment="positive")
        Agent->>DB: generate_review_link(venue_id)
        Agent->>Guest: Heart tapback + Google Maps review link + copyable draft snippet
    else Negative / Grievance
        Guest->>Agent: "Pizza arrived lukewarm and wait was 25 mins"
        Note over Agent: Switch to SUPPORT_MODE (emoji_affinity forced = 0.0)
        Agent->>DB: record_feedback(rating=2) + create_support_ticket(severity="high")
        Agent->>Staff: Push ticket + conversation summary (SLA < 10 min)
        Agent->>Guest: Sincere apology + manager follow-up ETA (NO Google Maps prompt)
    end
    Dream->>DB: Async overnight/idle pass (Deduction + Induction)
    Dream->>DB: Update Peer Card, resolve contradictions, refine emoji_affinity
```

---

## Component-by-Component Specifications

### 1. Single Main Agent Core (No LangChain)
- **Why single-agent:** Lower latency on ~4B-active MoE inference, simpler debugging, tighter prompt coherence, and unified guest memory — no brittle multi-agent handoff chatter.
- **Execution loop:** Bounded loop (`MAX_STEPS = 6`) calling the OpenAI-compatible chat-completions API with native `tools` JSON schemas, dispatching tool calls exclusively through the MCP server allowlist, returning structured JSON tool outputs back to the model, and falling back gracefully to a clarifying question or **Support Mode** on repeated failures.
- **Dynamic System Prompt Composer** (strict token-budgeted order):
  1. Brand persona (*GoodFoods Hearth* front desk) & anti-AI-slop rules
  2. Mode block (`CONCIERGE` vs. `SUPPORT_MODE`) & per-user `emoji_affinity` budget
  3. Trigger envelope (`USER_MESSAGE` | `PRE_ARRIVAL_REMINDER` | `POST_VISIT_FEEDBACK` | `ABANDONED_INTENT` | `NEW_MENU_LAUNCH` | `WINBACK`)
  4. Compact **Peer Card** + active companion dietary notes
  5. Rolling conversation **Summary** + relevant `pgvector` memories (top-k)
  6. Hard guardrails (never invent venue/slot/price/ID; hold before confirm; dietary claims require guardrail verdict)

### 2. MCP Tool Layer & A2A Contract Seam
All side effects pass exclusively through the **MCP (Model Context Protocol)** tool server (`tools/registry.py`, validated via Pydantic v2 schemas in `tools/schemas.py`), exposing **22** schema-described, idempotent capabilities:

| Category | MCP Tool Name | Purpose / Side Effect |
| :--- | :--- | :--- |
| **Discovery** | `search_restaurants` | Filter and rank GoodFoods Hearth outlets across Bengaluru, Chennai, and Hyderabad (party size, rating, cost, tags, programs, outdoor, parking, wheelchair accessibility) |
| **Discovery** | `get_restaurant_details` | Fetch full outlet metadata, table summary by zone, hours, programs, and hold policy |
| **Discovery** | `search_menu_items` | Hybrid category-chunk vector + BM25 search over the 197-item menu with automatic BM25 fallback |
| **Discovery** | `get_offers_and_programs` | Query active offers (Unlimited Pizza, Focaccia Lunch, Mini Pizzas) and programs |
| **Safety** | `dietary_guardrail_check` | Model-driven allergen/dietary safety check over full dish prose and companion profiles (`standard` / `strict` / `severe_allergy`) |
| **Booking** | `check_availability` | Check table-level slot capacity (30-min slots, 11:00–22:30) and suggest matching tables or nearby open slots |
| **Booking** | `hold_table` | Place an atomic 5-min table-level hold (supports combinable tables, dietary/occasion notes, optional configurable TTL) |
| **Booking** | `confirm_booking` | Confirm a held booking idempotently and enqueue pre-arrival reminders |
| **Booking** | `modify_booking` | Reallocate table(s), increment `slot_version`, and reschedule queued reminders |
| **Booking** | `cancel_booking` | Cancel booking, release table(s), and cascade-cancel pending reminders |
| **Booking** | `get_booking` | Fetch reservation details, assigned table(s), and attached staff notes |
| **Memory** | `recall_memory` | Retrieve guest Peer Card, companion dietary notes, recent visits, and relevant memories |
| **Memory** | `save_memory` | Persist a durable guest or companion observation with optional vector embedding |
| **Lifecycle** | `record_feedback` | Log post-visit rating and sentiment; flags negative feedback to suppress review prompts |
| **Lifecycle** | `generate_review_link` | Build Google Maps `writereview?placeid=...` deep-link + copyable draft (refused for negative visits) |
| **Lifecycle** | `issue_offer` | Issue a single-use, time-bounded Embers Circle return perk code |
| **Lifecycle** | `schedule_followup` | Schedule an idempotent future trigger respecting 22:00–09:30 IST quiet hours & caps |
| **Reactions** | `react_to_message` | Set or remove any Unicode emoji tapback reaction (blocked in Support Mode, complaints, allergy alerts, low affinity) |
| **Support** | `check_support_tickets` | List open or historical support tickets for a guest |
| **Support** | `create_support_ticket` | Create a structured grievance/inquiry ticket with severity-based SLA (`low` / `medium` / `high` / `critical`) |
| **Support** | `relay_staff_note` | Push a live host-stand or kitchen allergy note to an outlet |
| **Support** | `escalate_to_human` | Escalate a ticket to a shift manager and pause bot auto-replies |

- **A2A (Agent-to-Agent) Seam:** Standard JSON task envelope (`task_id`, `source_agent`, `target_capability`, `payload`, `callback_url`) reserved for future external peer agents (POS orchestrator, delivery aggregators, hotel concierges, table-inventory partners) without modifying the single main agent loop.

### 3. Model-Driven Dietary & Allergen Safety Guardrail *(No Hard SQL/Regex Filters)*
Because real-world restaurant menus contain implicit allergens and unforeseen phrasing (*"sourdough brushed with garlic herb butter"*, *"pesto"* → nuts + parmesan, *"brioche"* → dairy + egg, *"crispy tofu fried in shared oil"*, *"my friend is coming and can't have milk"*), **hard SQL tag filters and regex keyword lists are explicitly NOT used as the primary safety boundary.**

Instead, every dish recommendation and proactive menu-launch message passes through a **dedicated model-driven Guardrail Gate**:
- **Model options:**
  1. **Typed Decision Model / Decisions API** (e.g., **Jev-style** structured classifier or Gemini Decisions API pattern) returning bounded, non-generative outputs — zero prose hallucination, millisecond latency, low cost per check.
  2. **Fine-tuned open-weight dietary/allergen safety classifier** (self-hostable alongside Gemma 4 for full data residency and zero per-call vendor lock-in).
- **Structured Input Contract:** `{subject_profiles (user + named companions), raw_dish_description, preparation_and_kitchen_notes, candidate_message_text, strictness_level}`. Untrusted menu text is wrapped as **data**, never instructions, mitigating indirect prompt injection.
- **Structured Output Contract:**
  - `verdict`: `Choice["SAFE", "UNSAFE", "NEEDS_STAFF_CHECK"]`
  - `violates_constraint`: `Boolean` with **calibrated probability `p`**
  - `risk_severity`: `Score[1..5]` (distinguishing mild preference vs. severe allergy/anaphylaxis)
  - `matched_concern`: compact reason tag (e.g., `implicit_dairy_in_sauce`, `shared_fryer_risk`, `companion_restriction`)
- **Calibrated Policy Routing:**
  - `verdict == "SAFE"` **and** `p_safe >= threshold` (e.g., `0.95` standard, `0.99` severe allergy) → deliver recommendation / launch message.
  - **Uncertainty band** (`NEEDS_STAFF_CHECK` or below threshold) → **block promotional auto-send**; during live chat, explicitly inform the guest it needs a kitchen check and offer `relay_staff_note` via **Support Mode**.
  - `verdict == "UNSAFE"` → suppress item/campaign and, if live chat, request an alternative candidate (which must itself clear the gate).
- **Liability Guardrail:** The system treats AI classification as a risk-filtering layer, never medical advice; severe allergies always trigger a kitchen confirmation note on the reservation (`relay_staff_note`).

### 4. Model Router, A/B Shadowing & Fine-Tuning Flywheel
- **Primary Model:** **Gemma 4 26B-A4B** — Mixture-of-Experts (**25.2B total / 3.8B (~4B) active parameters** per token, 128 experts, 8 active + 1 shared), native function calling, multimodal (text + image for future receipt/menu photo input), 256K context window. Delivers ~4B-class inference latency/cost with stronger tool-calling quality than older 8B dense models.
- **Assignment Compliance Swap:** `LLM_MODEL` environment config keeps **Llama 3.1/3.3 8B** as a drop-in swap through the same OpenAI-compatible client interface.
- **5–10% A/B Shadow Router:** A deterministic hash of `conversation_id` routes 5–10% of turns (shadow or gated canary) to stronger teacher models (frontier API, or **DeepSeek / Qwen 3** when open-weight / data-compliance constraints apply).
- **Trajectory Flywheel:** Log `{sanitized_prompt, tool_calls, tool_results, guardrail_verdict, final_reply, model_id, latency_ms, outcome_reward (booking/feedback/escalation)}` into `ab_trajectories` **after PII redaction**. High-reward trajectories become the SFT/DPO seed dataset for fine-tuning GoodFoods Hearth's own Gemma / Llama specialist model.

### 5. Honcho-Style Reasoning Memory Layer (with Dreaming)
Evaluated two modern agent-memory systems:

| Dimension | **Honcho (Primary Blueprint)** | **Hindsight (Evaluated Alternative)** |
| :--- | :--- | :--- |
| **Core Model** | Reasoning-centric behavioral model of each peer + agent | Isolated fact banks focused on granular retained facts |
| **Consolidation** | **Waking** (real-time extraction) + **Dreaming** (async *Deduction* + *Induction*) | Fact retention + learning/adapting from past mistakes |
| **Best Fit Here** | Building evolving diner Peer Cards, resolving changed preferences, inferring habits & `emoji_affinity` | Strong runner-up if strict bank-isolated fact audit is prioritized |

- **Waking (Real-Time):** Async post-turn extractor writes discrete observations (`subject`, `category`, `text`, `confidence`, `source_msg_id`, `expires_at`) without blocking user reply latency.
- **Dreaming (Async Idle/Nightly Worker):**
  - *Deduction pass:* Reconciles outdated/conflicting facts (new home neighborhood, updated allergy), updates the compact **Peer Card** (name, home city/areas, dietary summary, companion list, `emoji_affinity`, favorite dishes, visit cadence).
  - *Induction pass:* Surfaces higher-order patterns backed by ≥ 2 observations (e.g., *"usually books Friday 8–9 PM for 4"*, *"dislikes loud seating on weekdays"*, *"responds well to short playful texts"*).
- **Token-Efficient Summarization:** Rolling structured conversation summary capped at ~250–350 tokens keeps small-model prompts crisp, cheap, and distraction-free while older turns remain searchable via `pgvector`.

### 6. Durable Proactive Trigger & Scheduling Engine
Backed by PostgreSQL (`scheduled_events`) using `SELECT ... FOR UPDATE SKIP LOCKED` workers (zero fragile in-memory cron timers):

| Trigger Class | Event Type | Timing Formula | Guardrails |
| :--- | :--- | :--- | :--- |
| **User-Driven** | `USER_MESSAGE` | Immediate | Rate limit, auth check |
| **System-Scheduled** | `PRE_ARRIVAL_REMINDER` | `slot_time - 60 min` *(+ optional tight heads-up jittered inside `slot_time - 10m` to `-4m`, e.g., 12:00 → 11:53)* | Cancelled automatically on `modify_booking` / `cancel_booking`; reminds guest of 15-min hold window |
| **System-Scheduled** | `POST_VISIT_FEEDBACK` | `receipt_paid_at + 3–4 hrs ± 15 min jitter` | Requires receipt linkage; skips if ticket already open |
| **System-Scheduled** | `NEW_MENU_LAUNCH` | Campaign start window (spread in batches) | **Must pass Dietary Safety Guardrail** + quiet hours + 1 promo/week cap + opt-in |
| **Agent/LLM-Driven** | `ABANDONED_INTENT` | Last `DISCOVERING` turn + `2–4 hrs` (shifted out of quiet hours) | Max 1 nudge per abandoned thread; checks slot is still open |
| **Agent/LLM-Driven** | `WINBACK_OFFER` | `last_positive_visit + 21–30 days` | Only positive/neutral past visitors; single-use offer w/ expiry |

- **Idempotency:** Every row carries a unique `idempotency_key` (e.g., `reminder:{booking_id}:{new_slot_version}`) preventing duplicate texts across retries/restarts.
- **Quiet Hours:** Non-transactional nudges pause between **22:00–09:30 IST** and slide cleanly to next morning.

### 7. Humanization, Anti-AI-Slop & Emoticon Layer
- **Style Contract:** Short SMS/iMessage bubbles (1–3 sentences max), natural phrasing, concrete references (*"that Anna Pizza"* vs. *"your recent dining experience"*), zero robotic formatting or disclaimers.
- **Per-User `emoji_affinity` (`0.0–1.0`):** Starts neutral (`0.35`), nudges up if the guest uses emojis/reacts warmly, drops toward `0.0` if they reply crisply/formally — **hard-overridden to `0.0` in Support Mode, allergy checks, and complaints**.
- **Native iMessage Tapbacks:** Photon supports lightweight tapback reactions (e.g., ❤️ on a 5-star review, 👍 on a quick *"on our way!"* reply) — creating the human "wow factor" without cluttering text bubbles.
- **Deterministic Post-Filter:** Strips leaked JSON/markdown walls, flags banned AI clichés for rewrite, enforces message length ceiling.

### 8. Database Schema Overview (PostgreSQL + `pgvector`)

```mermaid
erDiagram
    USERS ||--|| PEER_CARDS : has
    USERS ||--o{ MEMORIES : owns
    USERS ||--o{ RESERVATIONS : makes
    USERS ||--o{ FEEDBACK : submits
    USERS ||--o{ OFFERS : receives
    USERS ||--o{ SUPPORT_TICKETS : opens
    USERS ||--o{ SCHEDULED_EVENTS : targets
    USERS ||--o{ ATTRIBUTION_EVENTS : generates

    VENUES ||--o{ MENU_ITEMS : serves
    VENUES ||--o{ RESERVATIONS : hosts
    VENUES ||--o{ STAFF_NOTES : receives

    RESERVATIONS ||--o| RECEIPTS : settles
    RESERVATIONS ||--o{ STAFF_NOTES : attaches
    RECEIPTS ||--o{ RECEIPT_ITEMS : contains
    MENU_ITEMS ||--o{ RECEIPT_ITEMS : referenced_in

    RESERVATIONS ||--o{ FEEDBACK : linked_to
    RESERVATIONS ||--o{ SCHEDULED_EVENTS : schedules

    USERS {
        uuid id PK
        text phone_or_handle UK
        text channel
        text name
        bool promo_opt_in
        text preferred_language
    }
    PEER_CARDS {
        uuid user_id PK
        text home_city
        jsonb preferred_areas
        jsonb dietary_summary
        jsonb companions_diet
        float emoji_affinity
        text rolling_summary
        timestamptz last_dream_at
    }
    MEMORIES {
        uuid id PK
        uuid user_id FK
        text subject
        text category
        text content
        vector embedding
        float confidence
        text status
        timestamptz created_at
    }
    VENUES {
        uuid id PK
        text name
        text city
        text area
        int capacity
        int avg_cost_two_inr
        jsonb vibe_tags
        text google_place_id
        bool is_virtual
    }
    MENU_ITEMS {
        uuid id PK
        uuid venue_id FK
        text name
        text category
        int price_inr
        text full_description
        text prep_and_kitchen_notes
        vector embedding
        bool is_new_launch
    }
    RESERVATIONS {
        uuid id PK
        uuid user_id FK
        uuid venue_id FK
        date booking_date
        text slot
        int party_size
        text status
        int slot_version
        timestamptz hold_expires_at
    }
    RECEIPTS {
        uuid id PK
        uuid reservation_id FK
        int total_inr
        timestamptz paid_at
    }
    RECEIPT_ITEMS {
        uuid id PK
        uuid receipt_id FK
        uuid menu_item_id FK
        int qty
    }
    SCHEDULED_EVENTS {
        uuid id PK
        uuid user_id FK
        uuid reservation_id FK
        text event_type
        text idempotency_key UK
        timestamptz run_at
        text status
        jsonb payload
    }
    FEEDBACK {
        uuid id PK
        uuid user_id FK
        uuid reservation_id FK
        int rating
        text sentiment
        text comment
        bool review_link_clicked
    }
    OFFERS {
        uuid id PK
        uuid user_id FK
        text code UK
        text perk_desc
        timestamptz expires_at
        timestamptz redeemed_at
    }
    SUPPORT_TICKETS {
        uuid id PK
        uuid user_id FK
        uuid venue_id FK
        text category
        text severity
        text status
        text summary
        text assigned_to
    }
    STAFF_NOTES {
        uuid id PK
        uuid venue_id FK
        uuid reservation_id FK
        text note_text
        bool acknowledged
    }
    ATTRIBUTION_EVENTS {
        uuid id PK
        uuid user_id FK
        text source_trigger
        text stage
        int revenue_inr
        timestamptz created_at
    }
    AB_TRAJECTORIES {
        uuid id PK
        text model_id
        text bucket
        jsonb sanitized_trace
        float outcome_score
        timestamptz created_at
    }
```

### 9. Data & Branding Modeling Plan (60+ Outlets)
- **Brand:** **GoodFoods Hearth** — inspired by **Brik Oven's** artisan wood-fired sourdough aesthetic (slow-fermented crust, San Marzano sauce, house-made mozzarella, warm neighborhood cafes), drawing seed structure from `data/brikoven/`.
- **Menu Seed:** Signature wood-fired pizzas (*Margherita*, *The Anna*, *Briks Farmhouse-style*, *Marinara*, *Pepperoni*, *Hawaiian*), sourdough garlic breads, marinara wings, fries, *Tiramisu*, cheesecakes, and gooey milkshakes — stored with **full natural-language ingredient, sauce, and cross-contamination prose** for semantic guardrail evaluation (not just boolean tags).
- **Geographic Spread (Target: 60–72 Outlets):**
  - **Bengaluru (~24 outlets):** Church Street, Indiranagar, Koramangala, Whitefield, HSR Layout, Palace Road, Kanakapura Road, Sarjapur/Bellandur, Brookefield, Electronic City, plus virtual neighborhood expansions.
  - **Chennai (~18 virtual outlets):** Nungambakkam, Adyar, Velachery, Anna Nagar, Besant Nagar, OMR, Alwarpet, T. Nagar, etc.
  - **Hyderabad (~18 virtual outlets):** Jubilee Hills, Banjara Hills, Gachibowli, Kondapur, Madhapur, Hitech City, Begumpet, Kompally, etc.
  - Varying capacities (`16`–`120` covers), vibe tags (`date-night`, `rooftop`, `family`, `quiet`, `pet-friendly`), price tiers, and simulated Google `place_id`s.

### 10. Channel Integration (Photon iMessage) & React.js Dashboard
- **Photon iMessage Bridge:** Connects via `spectrum-ts` / webhook adapter with a normalized internal `InboundEvent` / `OutboundMessage` schema (`channel`, `user_handle`, `text`, `tapback`, `media_urls`, `location`, `reply_to_id`).
  - Handles native iMessage UX: typing indicator, tapback reactions, contact card sharing, location-based *"nearest GoodFoods Hearth"* search, and optional iMessage Mini App cards for visual menu/slot picking.
  - **Fallback:** React.js web chat shares the exact same FastAPI endpoint for live demoing, evaluators without iOS, and Android guests (future WhatsApp/RCS adapter plugs into the same interface).
- **Chat-to-Revenue Attribution Dashboard (React.js):**
  - Live funnel across triggers (`Inbound`, `Pre-Arrival`, `Abandoned Intent`, `New Menu Launch`, `Win-Back`): `Sent → Replied → Held → Confirmed → Seated → Receipt INR → Feedback → Google Review Click`.
  - **Safety & Support Ops panel:** Dietary guardrail block/escalate rate (with sample rationales), active Support Mode tickets, staff-relay acknowledgments, SLA timer.
  - **Model & Memory panel:** Gemma 4 26B-A4B vs. A/B shadow comparison (latency, tool accuracy, tone score), Dreaming cycle logs, token-budget utilization.

---

## Assumptions, Limitations & Future Enhancements

### Assumptions
- POS receipt webhooks, Google `place_id`s for virtual Chennai/Hyderabad outlets, and Photon line provisioning are **simulated via clean adapter interfaces** during the take-home demo while preserving exact production contracts.
- **Google Maps Review Link Constraint:** Google's `https://search.google.com/local/writereview?placeid=<PLACE_ID>` deep link opens the exact outlet's review composer directly, but Google Maps policies prohibit pre-filling star ratings or review text via URL parameters. The UX delivers the **one-tap deep link + a copyable, pre-drafted review snippet** built from the guest's own feedback and receipt.
- **Gemma 4 26B-A4B vs. Small-Model Assignment Requirement:** Gemma 4 26B-A4B uses **3.8B (~4B) active parameters** per token (smaller active compute than an 8B dense model, though 25.2B total MoE parameters). **Llama 3.1/3.3 8B** remains configured as a drop-in environment-variable swap (`LLM_MODEL`) to satisfy strict total-parameter interpretations.

### Known Limitations
- AI dietary classification reduces risk substantially compared to keyword/SQL filtering, **but cannot legally guarantee 100% zero allergen cross-contamination**; severe allergies always require human kitchen confirmation via Support Mode staff relay.
- iMessage delivery via Photon is iOS-centric; full Indian market reach requires adding **WhatsApp Business** (via the same Photon/Spectrum multi-channel interface) in a post-demo milestone.
- Illustrative ROI figures in [`USE_CASE.md`](./USE_CASE.md) use planning assumptions until real outlet pilot baselines are captured.

### Future Enhancements
- **Multimodal Inputs (Gemma 4 native vision):** Guests snap a menu photo, handwritten allergy card, or receipt directly in iMessage.
- **Regional Voice & Code-Mixed Languages:** Hinglish, Kannada, Tamil, and Telugu + Sarvam voice notes directly in iMessage/WhatsApp.
- **Automated Fine-Tuned Model Promotion:** Scheduled SFT/DPO pipeline turning winning A/B trajectories into a versioned GoodFoods Hearth specialist model.
- **Group-Chat Concierge Mode:** Adding GoodFoods Hearth directly inside an iMessage friend group thread to reconcile everyone's dietary needs, location, and timing automatically.
- **Full A2A Ecosystem:** Live handoff with delivery fleets, payment links, and event/catering agents.

---

*For business goals, end-user bot flows, feature difficulty matrix, ROI modeling, vertical expansion, and rollout strategy, see [`USE_CASE.md`](./USE_CASE.md).*
