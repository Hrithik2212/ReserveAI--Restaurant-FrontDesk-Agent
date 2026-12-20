# ReserveAI — Restaurant Front-Desk Agent

**A personal AI front desk for GoodFoods** (modelled here as **GoodFood Hearth**, a wood-fired sourdough chain with 62 outlets across Bengaluru, Chennai and Hyderabad).

ReserveAI is not a booking form with a chatbot skin. It remembers the guest, recommends dishes safely, holds and books real tables, reminds before arrival, follows up after the meal, recovers abandoned intent, wins back lapsed guests — and switches into a completely different support posture when something goes wrong. Every factual claim (venue, price, slot, booking code) comes from a tool call; the model is never allowed to invent one.

Built for the Sarvam AI Forward Deployed Software Engineer assignment: Part 1 (business strategy, 40%) + Part 2 (technical implementation, 60%).

> **📁 Start here, reviewers:** the full supporting documents live in **[`docs/`](./docs/)** — this README summarises them and points to the detail rather than duplicating it:
>
> | Document | What it covers |
> |---|---|
> | [`docs/USE_CASE.md`](./docs/USE_CASE.md) | **Part 1** — goal, success criteria, bot flow, state diagram, bot features, business strategy, ROI model, rollout, challenges |
> | [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) | System blueprint, sequence diagrams, component specs, schema, assumptions/limitations |
> | [`docs/PROMPT_POLICY.md`](./docs/PROMPT_POLICY.md) | Prompt-engineering & policy design in depth |
>
> **Part 1 also published on Notion:** https://potent-bottom-bbe.notion.site/GoodFoods-Hearth-Use-Case-Business-Strategy-ReserveAI-Sarvam-43c3cbf9b7b6811d8090fe07c68b7027?source=copy_link
> *(If this link asks you to log in, use `docs/USE_CASE.md` in this repo — identical content.)*

---

## 🎬 Demo video

<!-- TODO (Hrithik): replace with the final demo video link before submitting -->
**▶️ [Watch the 5-minute demo](https://youtu.be/SZ-eORZu5bg)**

[![ReserveAI Demo](https://img.youtube.com/vi/SZ-eORZu5bg/maxresdefault.jpg)](https://youtu.be/SZ-eORZu5bg)

The demo shows, in order:

1. **Live chat** — recommendation + booking in one vague message: memory recall → menu search → menu card → 5-minute table hold → explicit confirmation → booked, with message reactions.
2. **System-triggered lifecycle** (past chat) — pre-arrival reminder, minutes-before heads-up, post-visit receipt-linked feedback, Google review follow-up.
3. **Abandoned intent + winback** — a gentle nudge on an idle thread; a single-use offer 26 days after a 5-star visit.
4. **Support mode** (past chat) — a complaint flips the agent's posture: ticket created, staff relayed, follow-up scheduled.

---

## What it does

| Journey | How it works |
|---|---|
| **Discover & book** | Guest asks vaguely ("table for 2 tomorrow 8pm in Indiranagar, what do you recommend?"). Agent recalls memory (dietary needs, favourites, spice preference), searches outlets + the 197-item menu (hybrid vector + BM25), runs a dietary guardrail check, shows real dish cards with real prices, places a **5-minute atomic hold**, reads back venue/date/time/party size, and books only on explicit confirmation. 15-minute grace past the slot. |
| **Pre-arrival reminders** | Queued in Postgres the moment a booking confirms: T−60m reminder (with dietary note passed to kitchen) + a jittered T−4–10m heads-up ("table ready, held till 1:15, reply if running late"). Cancelling the booking cascade-cancels its reminders. |
| **Post-visit feedback** | T+3–4h, receipt-linked: names what the guest actually ordered. Only on **positive** sentiment does it offer a one-tap Google review link + copyable draft from the guest's own words. Unhappy guests never see the review card. |
| **Abandoned intent** | A classifier decides whether an idle, unbooked thread deserves **one** gentle nudge (2–4h later, quiet hours 22:00–09:30 IST, once per thread). |
| **Winback** | 21–30 days after a ≥4★ visit, promo opt-in, no open ticket, no upcoming booking → single-use offer (e.g. complimentary tiramisu, valid a week), with `scheduler_guard` + `issue_offer` visible in the trace. |
| **Support mode** | Grievance / allergy / ops issue flips the agent out of concierge mode: emoji affinity forced to `0.0`, reactions blocked, feedback recorded (suppressing review prompts), high-severity ticket created, note relayed to the outlet floor manager, follow-up (call/message) scheduled on request. |
| **Reactions** | In concierge mode the agent may react to the guest's message (👍/❤️) as its first step — max 1/turn, never in support/safety contexts. Small thing; it's what makes it feel like texting a host. |

---

## Architecture

```
React web chat (frontend/, Vite + Tailwind)
        │  REST + trace pills ("Checked N steps", "Proactive · …")
        ▼
FastAPI backend (api/main.py)
        │
        ├── Agent core (agent/) — from-scratch tool-calling loop, NO LangChain
        │     ├── Router: per-turn mode classification (concierge vs support)
        │     ├── Policy/orchestrator: per-mode tool allowlists, reaction caps
        │     ├── Prompts: separate concierge.md / support.md, 5-tier precedence
        │     ├── Humanizer: deterministic cleanup + conditional rewrite
        │     └── Scheduler + proactive triggers (agent/scheduler.py,
        │         agent/proactive_triggers.py)
        │
        ├── Tool layer (tools/) — 22 MCP-style tools, Pydantic-validated,
        │     allowlist-dispatched (tools/registry.py)
        │
        ├── Retrieval (retrieval/) — hybrid pgvector + BM25 menu search
        │
        └── PostgreSQL + pgvector (db/, docker-compose.yml)
              venues, menu, reservations, memories, scheduled_events,
              feedback, offers, support_tickets, staff_notes, …
```

**Model:** small model via API, as the brief requires (llama-3.3-8b "or similar"). Primary: **Gemma 4 26B-A4B** (`google/gemma-4-26b-a4b-it`, ~4B active parameters) via Vaaya, with Gemini → OpenRouter fallback; OpenAI-compatible providers (Groq/Together/Ollama/vLLM, incl. Llama 3.1/3.3 8B) also supported — see `providers/` and `.env.example`. The LLM decides intent and which tools to call; nothing is hardcoded from user input. Tool loop is capped (`MAX_STEPS = 6`).

Full blueprint, sequence diagrams and schema: [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md).

### Tools (22, all Pydantic-validated, allowlist-only)

| Group | Tools |
|---|---|
| Discovery | `search_restaurants`, `get_restaurant_details`, `search_menu_items`, `get_offers_and_programs` |
| Safety | `dietary_guardrail_check` |
| Booking | `check_availability`, `hold_table`, `confirm_booking`, `modify_booking`, `cancel_booking`, `get_booking` |
| Memory | `recall_memory`, `save_memory` |
| Lifecycle | `record_feedback`, `generate_review_link`, `issue_offer`, `schedule_followup` |
| Reactions | `react_to_message` |
| Support | `check_support_tickets`, `create_support_ticket`, `relay_staff_note`, `escalate_to_human` |

Unknown/disallowed tools and invalid arguments are rejected in `tools/registry.py` before any handler runs. Mode allowlists further restrict which tools are even visible per turn (e.g. support mode cannot book tables or generate review links; concierge mode cannot create tickets — it must `switch_mode` first).

---

## Setup & run

### Prerequisites
- Python 3.11+ · Node 18+ · Docker (for Postgres + pgvector)
- An API key for one model provider (Vaaya / Gemini / OpenRouter / any OpenAI-compatible endpoint)

### 1. Configure environment
```bash
cp .env.example .env
# Edit .env: set ONE provider key (VAAYA_API_KEY / GEMINI_API_KEY /
# OPENROUTER_API_KEY / LLM_API_KEY+LLM_BASE_URL+LLM_MODEL)
# and DATABASE_URL / POSTGRES_* if you change the defaults.
```

### 2. Start the database
```bash
docker compose up -d        # pgvector/pgvector:pg16 on :5432
```

### 3. Backend
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/seed_db.py   # idempotent: venues, menu, embeddings, demo data
uvicorn api.main:app --reload --port 8000
# health check: http://localhost:8000/api/health
```

### 4. Frontend (the demo UI)
```bash
cd frontend
npm install
npm run dev                 # http://localhost:5173 (proxies /api → :8000)
```

### Alternative: Streamlit frontend
A simpler Streamlit UI (chat + venue explorer + bookings + tool trace) is included:
```bash
streamlit run app.py
```
The React UI above is the primary/demo frontend; Streamlit is kept as a lightweight fallback.

### Tests
```bash
pytest tests/
```
13 test modules covering booking tools, MCP tool validation, policy/mode system, proactive triggers, scheduler, reactions, dietary guardrail, retrieval, providers, DB seeding and end-to-end user flows.

---

## Prompt-engineering approach

Small models drift under long, vague prompts, so behaviour is enforced in **three reinforcing layers** (full detail: [`docs/PROMPT_POLICY.md`](./docs/PROMPT_POLICY.md)):

1. **Pre-routing classification** — each turn is classified (mode / grievance / allergy-safety) before the main model runs, with conservative thresholds: safety signals route to support early; low confidence always defaults to concierge.
2. **Code-enforced policy** — per-mode tool allowlists physically remove unauthorised tools; reactions capped (≤1/turn, first step, concierge only); mid-turn mode switches capped (≤1/turn); `emoji_affinity` forced to `0.0` in support and allergy contexts. The model *cannot* do the wrong thing with tools it doesn't have.
3. **Zero-conflict mode prompts** — completely separate `concierge.md` (warm host) and `support.md` (calm, accountable specialist) sharing an identical 5-tier precedence ladder: safety/truthfulness → mode boundaries → deterministic turn order → persona → brevity/humanisation.

Plus:
- **Truthfulness rule:** every venue, price, slot and booking code must come from a tool result. If a tool says unavailable, the agent says so and offers the nearest real alternative.
- **Hold-then-confirm:** never book without a hold + read-back + explicit guest confirmation — prevents double-bookings and wrong-slot bookings.
- **Cache-friendly context budget:** static mode prompt + small dynamic envelope + compact peer card (memory) + rolling summary + sliding window, instead of dumping full history every turn.
- **Two-stage humanisation:** deterministic cleanup (strip leaked JSON/tool names, cap emojis, block review links in support) and a conditional rewrite guarded by fact-preservation checks (booking codes, prices, dates must survive or the rewrite is rolled back).

---

## Example conversations

### 1. Live booking (guest-driven)
> **Guest:** Hey! Table for 2 tomorrow around 8pm in Indiranagar — somewhere chill. What would you recommend for me to eat?
>
> **Agent** *(trace: `recall_memory` → `search_restaurants` → `search_menu_items` → `dietary_guardrail_check`)*: Since you're vegetarian and prefer less spice, The Anna and the Vegan Marinara at GoodFood Hearth Indiranagar would be perfect… 8:00 PM for 2 is open — want me to hold it?
>
> **Guest:** Sounds perfect — hold that 8pm table for 2 under Hrithik please
>
> **Agent** *(trace: `hold_table`)*: Held for 5 minutes: Indiranagar, tomorrow 8:00 PM, party of 2. Confirm?
>
> **Guest:** Yep confirm it! 👍 *(agent reacts ❤️)*
>
> **Agent** *(trace: `confirm_booking`)*: Locked in — booking code on your confirmation card, table held 15 minutes past 8 if you're running late. I'll ping you before dinner.

### 2. Proactive lifecycle (system-triggered, no guest typing)
> **Agent** *(T−60m, `PRE_ARRIVAL_REMINDER`)*: Hey Hrithik, quick heads-up — your table for 2 at Yelahanka is set for 1:00 PM today. We'll hold it till 1:15, and the kitchen has your vegetarian, less-spice note!
>
> **Agent** *(T−7m, `PRE_ARRIVAL_HEADSUP`)*: Table T01 is ready for you whenever you arrive — held till 1:15. Just reply here if you're running a few mins late!
>
> **Agent** *(T+3.5h, `POST_VISIT_FEEDBACK`)*: Hope lunch hit the spot! How were The Anna, that roasted pepper & feta garlic bread, and the Classic Tiramisu?
>
> **Guest:** Honestly loved it! The Anna crust was super fresh and the Tiramisu was insane ❤️
>
> **Agent:** Noted as favourites! Here's a one-tap Google review link with a draft from your own words… *(review card with copyable snippet)*

### 3. Abandoned intent + winback
> **Agent** *(next morning, `ABANDONED_INTENT`)*: Morning Hrithik! That 8:00 PM table for 2 at Indiranagar is still open tonight — want me to put a quick 5-min hold on it? No rush if plans shifted 🍕
>
> **Agent** *(26 days after a 5★ visit, `WINBACK_OFFER`)*: It's been a while since your Church Street lunch — saved you a complimentary Classic Tiramisu on your next dine-in visit (single-use code, valid till 27 Dec). Want me to grab a table this week?

### 4. Support mode
> **Guest:** Honestly pretty disappointed. Staff were negligent — waited 20+ minutes just to get water and menus, had to wave three times for the bill.
>
> **Agent** *(trace: `switch_mode` → `record_feedback` → `create_support_ticket` → `relay_staff_note`; no emoji, no reaction)*: I'm really sorry — waiting 20+ minutes for water and menus and having to chase the bill isn't acceptable. I've logged this as a formal incident and sent it straight to the Hebbal floor manager. Would you prefer a quick call or a message here for follow-up?
>
> **Guest:** A call tomorrow morning works best, thanks.
>
> **Agent:** Noted — the floor manager will call you tomorrow morning. Sorry again for the rough evening.

---

## Business strategy summary

*(Full Part 1: [`docs/USE_CASE.md`](./docs/USE_CASE.md) / [Notion](https://potent-bottom-bbe.notion.site/GoodFoods-Hearth-Use-Case-Business-Strategy-ReserveAI-Sarvam-43c3cbf9b7b6811d8090fe07c68b7027?source=copy_link))*

**Problem:** reservation systems are passive lists. They don't reduce no-shows, don't remember dietary needs, don't recover abandoned intent, don't turn happy guests into Google reviews, and don't catch unhappy guests before they churn — while aggregators own the guest relationship and take margin.

**Positioning:** an owned, always-on personal front desk in the guest's messaging thread — booking is just the entry point; the value is the lifecycle around it.

**Success metrics (90-day pilot targets):** chat-to-booking conversion ≥28%, no-shows −25%, proactive channels ≥8% of monthly bookings, zero dietary-safety leaks, post-visit feedback reply ≥25%, support first-contact resolution ≥70%, median latency <2.5s at small-model unit cost. ROI model, vertical expansion (other chains → clinics, salons, hotels), stakeholders and rollout plan are in `docs/USE_CASE.md`.

**Competitive advantages:** (1) lifecycle, not just booking — reminders/feedback/winback/support in one agent; (2) memory + dietary safety as a first-class guardrail, incl. companions' restrictions; (3) small-model economics with code-enforced policy, so it can run per-guest at chain scale.

---

## Assumptions, limitations & future work

**Assumptions**
- GoodFood Hearth is a fictionalised chain (modelled on a real Bengaluru sourdough brand) scaled to 62 outlets; venue/menu data is seeded (`data/`, `scripts/seed_db.py`), not a live POS integration.
- Receipts, staff relay and Google review links are modelled flows (seeded/simulated data + deep-link generation), designed to plug into POS/CRM webhooks in production.
- Guests are identified demo users with seeded memory/peer cards; production would need real identity (phone/OTP) and consent management.

**Limitations (honest)**
- **Demo channel is React web chat** (+ Streamlit fallback). iMessage (Photon), a revenue dashboard, A2A agent seams and shadow-model routing are designed in `docs/ARCHITECTURE.md` but are **not live in this demo** — they're the production roadmap, not shipped features.
- Model quality depends on the configured provider; free-tier endpoints can be slow/rate-limited. Fallback chain mitigates, doesn't eliminate.
- Dietary guardrail is model-driven semantic checking, not a medical guarantee — severe-allergy cases route to staff (`NEEDS_STAFF_CHECK`) by design.
- Proactive triggers run from the app scheduler/Postgres queue; production needs a durable job runner, delivery receipts and opt-out compliance per channel.

**Future enhancements**
- Native messaging channels (iMessage/WhatsApp), voice notes, payments/deposits for large parties, POS + CRM integration, manager dashboard with nudge→seated-cover attribution, multilingual support (Hindi/Kannada/Tamil/Telugu), and fine-tuning a brand-native small model from evaluated trajectories.

---

## Repo map

```
agent/        agent core: loop, router, policy, prompts, scheduler, triggers
tools/        22 MCP-style tools + registry (allowlist + validation)
retrieval/    hybrid vector + BM25 menu search
providers/    model provider plugins (Vaaya/Gemini/OpenRouter/OpenAI-compat)
api/          FastAPI backend
frontend/     React demo UI (chat, cards, trace pills)
db/           Postgres + pgvector schema/connection
data/         seeded venues/menu/brand data
scripts/      dataset build + DB seeding
tests/        pytest suite (13 modules)
docs/         USE_CASE.md · ARCHITECTURE.md · PROMPT_POLICY.md  ← start here
assigment/    original challenge statement + use-case template
app.py        Streamlit fallback UI
```

---

*Built by Hrithik Reddy for the Sarvam AI assignment. Questions on any design choice: the reasoning is in [`docs/`](./docs/).*
