# GoodFoods Hearth — Use Case & Business Strategy

> **Assignment Reference:** Part 1 — Solution Design & Business Strategy (40%) from [`CHALLENGE_STYATEMENT.txt`](../assigment/CHALLENGE_STYATEMENT.txt)
> **Template Followed:** [`USE-CASE-TEMPLATE.md`](../assigment/USE-CASE-TEMPLATE.md)
> **Companion Technical Blueprint:** [`ARCHITECTURE.md`](./ARCHITECTURE.md)
> **Brand Identity:** **GoodFoods Hearth** — a fictional artisan wood-fired sourdough pizzeria chain modeled after **Brik Oven** (Bengaluru) and scaled to **60+ real and virtual outlets** across **Bengaluru, Chennai, and Hyderabad**.

---

# Goal

Turn GoodFoods Hearth's multi-city dining network from a passive, transaction-only reservation list into an **always-on personal AI front desk** that builds lasting relationships with guests inside their native messaging app (iMessage via **Photon**, plus React.js web chat). Every touchpoint—from discovering a sourdough pizza that fits a friend's lactose intolerance, to receiving a warm pre-arrival nudge, to sharing a receipt-aware review or relaying a birthday cake request straight to outlet staff—should feel like texting a thoughtful host who actually remembers you, never like talking to robotic "AI slop."

## Long Term Goal

Become the **owned lifecycle hospitality layer** across GoodFoods Hearth (and eventually other restaurant chains and high-touch service brands):
1. **Own the guest relationship end-to-end** in iMessage / native messaging instead of losing margin and data to third-party aggregator apps or muted standalone mobile apps.
2. **Compound personalization over time** using an adaptive reasoning memory layer that learns tastes, companions' dietary restrictions, preferred outlets, budget, tone/emoji affinity, and visit cadence.
3. **Close the revenue loop** by connecting every proactive nudge, menu launch, abandoned-browse recovery, win-back offer, and support resolution to **seated covers, receipt value (INR), and public Google Maps ratings**.
4. **Build a proprietary model advantage** by harvesting A/B-evaluated trajectories (Gemma 4 26B-A4B vs. larger / DeepSeek / Qwen 3 models) to continuously fine-tune a fast, compliant, brand-native small open-weight model owned by the business.

## Success Criteria

What makes GoodFoods Hearth's Personal AI Front Desk successful (targets measured against outlet-level baselines):

| Dimension | Metric | Pilot Target (90 Days) | Scale Target (12 Months) |
| :--- | :--- | :--- | :--- |
| **Booking Conversion** | Chat-to-confirmed-reservation rate (inbound) | ≥ 28% (+6–8 pp vs. web form) | ≥ 35% |
| **No-Show Reduction** | Confirmed bookings marked `NO_SHOW` | −25% vs. baseline | −35% to −40% |
| **Proactive Revenue Lift** | Incremental covers from reminders, abandoned-intent, launches & win-backs | ≥ 8% of total monthly bookings | ≥ 15–20% |
| **Dietary Safety** | Unsafe allergen/dietary recommendations sent to restricted guests | **0 confirmed leaks** (100% guardrail gated) | **0 confirmed leaks** |
| **Feedback & Reputation** | Post-visit feedback reply rate / Google Maps review click-through | ≥ 25% reply / ≥ 12% review tap | ≥ 35% reply / ≥ 18% review tap |
| **Support Resolution** | Support queries/staff relays resolved or cleanly escalated w/ SLA | ≥ 70% first-contact / < 10 min human handoff | ≥ 80% / < 5 min handoff |
| **Humanized UX** | Guest "felt natural / not robotic" CSAT pulse + opt-out rate | ≥ 4.4/5 CSAT; < 2% opt-out/mo | ≥ 4.6/5 CSAT; < 1.2% opt-out/mo |
| **Cost & Latency** | Median inbound response latency / cost per conversation | < 2.5 s p50; low small-model unit cost | < 1.8 s p50; further drop post-distillation |

---

# Use case

GoodFoods Hearth gives every diner a personal AI front desk living directly inside their messaging app (iMessage via Photon, plus web). Guests discover nearby outlets, ask menu or allergen questions, book or modify tables, and relay special requests or grievances directly to outlet staff via Support Mode. Unlike reactive chatbots, the front desk remembers preferences and companions' dietary needs, sends jittered pre-arrival reminders noting the 15-minute hold window, checks in after a receipt-linked meal for feedback and Google Maps reviews, runs guardrail-vetted new-menu launches, and recovers abandoned inquiries or lapsed diners—driving measurable repeat visits and revenue in a live dashboard.

## Key Steps (Bot flow)

End-user-facing journeys organized around the moments a guest actually cares about:

1. **Discover & Book (User-Driven)**
   - Guest texts *"Need wood-fired pizza in Indiranagar tonight around 8 for 4 — one friend can't have dairy."*
   - Bot recalls guest preferences from memory (seating vibe, favorite crust, companion's dairy restriction) and searches outlets/menu items.
   - The **model-driven Dietary Safety Guardrail** evaluates shortlisted dishes semantically (checking sauces, cheeses, cross-contamination notes, and friend's dairy restriction).
   - Bot recommends up to 3 well-matched GoodFoods Hearth outlets and safe dishes (e.g., *Marinara*, verified dairy-free sides) in a crisp, human tone with light emoticons matching the guest's vibe.
   - Bot collects any missing slot/name, holds the table briefly, reads back outlet, date, time, party size, and dietary note, and only confirms upon explicit guest confirmation.
   - Confirmation schedules pre-arrival reminders and attaches dietary/occasion notes for outlet staff.

2. **Pre-Arrival Reminder (System-Scheduled, Human-Jittered)**
   - Example: Reservation at **12:00 PM**.
   - Queue schedules a gentle nudge at **11:00 AM** (or a second quick heads-up jittered inside **11:50–11:56 AM** for same-day tight turnarounds) so delivery feels sent by a real host rather than a robotic top-of-the-hour cron blast.
   - Message: *"Hey! Quick heads-up for your 12:00 table at GoodFoods Hearth Indiranagar (for 4). We'll hold it till 12:15 — reply here if you're running a bit late or want us to flag anything for the kitchen!"*

3. **Post-Visit Receipt-Linked Feedback & Google Maps Funnel (System-Scheduled)**
   - Once POS sends the paid receipt webhook (e.g., *1x The Anna Pizza, 1x Marinara, 1x Garlic Bread, 1x Tiramisu*), a follow-up is queued for **T + 3–4 hours**.
   - Bot sends a personalized note referencing what they actually ordered (never generic *"rate your experience 1–5"*): *"Hope lunch hit the spot today — especially that Anna Pizza and Tiramisu! How did everything go?"*
   - Positive sentiment logs outlet feedback + sends a one-tap **Google Maps review deep link** (`search.google.com/local/writereview?placeid=...`) paired with a **copyable pre-drafted review snippet** reflecting their own words so posting takes two taps.
   - Negative or mixed sentiment automatically pivots into **Support Mode** (empathy, apology, issue tagging, escalation to outlet manager — **never** pushing an unhappy guest to Google Maps).

4. **Abandoned-Intent Follow-Up & Win-Back Campaigns (Agent/LLM-Driven)**
   - **Abandoned intent:** Guest asked about Church Street rooftop seating for Saturday but stopped replying before holding a table. After a cooling window (2–4 hours, respecting quiet hours), the agent sends one contextual check-in: *"Still thinking about Church Street for Saturday? A couple of 8:30 slots are still open — want me to grab one?"*
   - **Win-back:** Guest left great feedback 3–4 weeks ago and hasn't returned. Agent sends a personalized return invite with a time-bounded perk (e.g., complimentary garlic bread or 15% off valid until Sunday).

5. **Dietary-Safe New Menu Launch (System Broadcast + Model Guardrail)**
   - Kitchen releases a new seasonal pizza (e.g., *Burrata & Roasted Fig Sourdough*).
   - Before queueing a message to any guest, the **Dietary Safety Guardrail** evaluates the dish's full semantic ingredients and preparation notes against the guest's (and noted companions') memory profiles.
   - Lactose-intolerant or vegan-strict profiles receive `UNSAFE` / `NEEDS_STAFF_CHECK` → **suppressed** (or matched only to a verified safe launch item). Compatible fans get a warm, non-spammy note with an easy one-reply booking CTA.

6. **Support Mode & Staff Relay (User- or Sentiment-Triggered)**
   - Triggered whenever a guest has a **grievance** (cold food, long wait, billing discrepancy, allergy scare), asks a **complex operational query** (private event buyout, wheelchair ramp, corkage, lost-and-found), wants to **relay info to outlet staff** (*"tell them it's my sister's 30th and we're running 10 min late"*), or explicitly asks for a **human**.
   - Bot switches tone immediately (**zero emojis/playfulness during complaints**), logs a structured ticket or host-stand relay note, confirms an honest response window, and hands over full conversation context to live support staff when escalation is required.

## State Transition Diagram

```mermaid
stateDiagram-v2
    [*] --> IDLE

    IDLE --> DISCOVERING: "User message (browse / menu / diet)"
    IDLE --> SUPPORT_MODE: "Grievance / staff relay / human request"
    IDLE --> ABANDONED_NUDGE: "System timer (unbooked intent TTL)"
    IDLE --> LAUNCH_EVAL: "New menu launch event"
    IDLE --> WINBACK_CHECK: "Inactivity timer (positive past visit)"

    DISCOVERING --> GUARDRAIL_CHECK: "Dish or venue recommendation"
    GUARDRAIL_CHECK --> DISCOVERING: "SAFE (p >= threshold)"
    GUARDRAIL_CHECK --> SUPPORT_MODE: "NEEDS_STAFF_CHECK / severe allergy"
    DISCOVERING --> HOLDING: "hold_table() success"
    DISCOVERING --> IDLE: "User pauses conversation"
    DISCOVERING --> SUPPORT_MODE: "Escalation or policy edge case"

    ABANDONED_NUDGE --> DISCOVERING: "User re-engages"
    ABANDONED_NUDGE --> IDLE: "No reply (cap reached)"

    LAUNCH_EVAL --> LAUNCH_SENT: "Guardrail verdict = SAFE"
    LAUNCH_EVAL --> IDLE: "Guardrail verdict = UNSAFE / BLOCK"
    LAUNCH_SENT --> DISCOVERING: "User replies to try / book"
    LAUNCH_SENT --> OPTED_OUT: "User mutes promos"

    WINBACK_CHECK --> WINBACK_SENT: "Offer issued & cap ok"
    WINBACK_SENT --> DISCOVERING: "User redeems / books"

    HOLDING --> CONFIRMED: "Explicit user confirm -> confirm_booking()"
    HOLDING --> DISCOVERING: "Hold expired (5 min) / user edits"
    HOLDING --> CANCELLED: "User cancels"

    CONFIRMED --> REMINDER_QUEUED: "Schedule T-60m / jittered T-7m"
    CONFIRMED --> CONFIRMED: "modify_booking() -> reschedule jobs"
    CONFIRMED --> SUPPORT_MODE: "Relay note to outlet staff"
    CONFIRMED --> CANCELLED: "cancel_booking() -> cancel queued jobs"

    REMINDER_QUEUED --> SEATED: "Host/POS check-in"
    REMINDER_QUEUED --> NO_SHOW: "Past 15-min hold window"
    REMINDER_QUEUED --> SUPPORT_MODE: "Guest running late / complaint"

    SEATED --> POST_VISIT_QUEUED: "POS receipt webhook received"
    POST_VISIT_QUEUED --> FEEDBACK_CAPTURED: "T+3-4h personalized check-in reply"

    FEEDBACK_CAPTURED --> REVIEW_FUNNEL: "Positive sentiment (Google Maps link)"
    FEEDBACK_CAPTURED --> SUPPORT_MODE: "Negative / mixed sentiment (recovery)"

    REVIEW_FUNNEL --> DREAMING_ASYNC: "Enqueue memory consolidation"
    SUPPORT_MODE --> HUMAN_HANDOFF: "Unresolved / high severity / guest asks"
    HUMAN_HANDOFF --> IDLE: "Staff closes ticket"
    SUPPORT_MODE --> IDLE: "Resolved / note relayed"
    NO_SHOW --> WINBACK_CHECK: "Soft reschedule follow-up"
    CANCELLED --> IDLE
    DREAMING_ASYNC --> IDLE
    OPTED_OUT --> IDLE: "User opts back in"
```

---

# Bot Features

### Key Specifications That the Customer Cares About
- **Personal Front Desk UX:** Warm, concise, texting-native messages (1–3 short bubbles max, never essay-length AI output). Remembers past outlets, favorite sourdough crust/toppings, spice preference, party companions, and communication style.
- **Anti-AI-Slop Tone Policy:** Explicit banned phrases (e.g., *"Certainly!"*, *"As an AI"*, *"I'd be delighted to assist you"*, corporate bullet walls), natural contractions, outlet-specific hospitality voice modeled on Brik Oven's neighborhood cafe vibe.
- **Emoticon & Native Reaction Layer ("Wow Factor"):** Dynamically tuned per user via a learned `emoji_affinity` score (`0.0–1.0`). Supports inline emojis and native iMessage **tapback reactions** via Photon (e.g., heart/thumbs-up on a dinner confirmation or rave feedback) — **automatically forced to `0.0` in Support Mode / complaints / allergy checks**.
- **Support Mode & Staff Relay:** Seamless switch from concierge to service recovery; captures structured grievances, pushes special-request notes to the outlet host stand (birthday, seating accessibility, late arrival, allergy double-check), and supports live human agent takeover with full context summary.
- **Dietary Safety Transparency:** Never claims a dish is "100% allergen-free" when kitchen cross-contamination is possible; escalates uncertain items to outlet staff rather than guessing.
- **Proactive Respect Controls:** Quiet hours (no promos **22:00–09:30 IST**), strict frequency caps (max 1 promotional nudge/week), one-reply opt-out (`STOP` / *"mute updates"*), while preserving transactional booking reminders unless fully opted out.

### KBs (Knowledge Bases)
1. **Outlet Directory KB:** 60+ GoodFoods Hearth locations (Bengaluru, Chennai, Hyderabad) — real neighborhoods + virtual expansion outlets — with capacities, indoor/rooftop/quiet tags, parking, hours, accessibility, Google `place_id`, and host-stand contact route.
2. **Menu & Culinary KB:** Wood-fired sourdough pizzas, garlic breads, wings, sides, tiramisu, cheesecakes, gooey shakes, beverages — rich unstructured ingredient/preparation/sauce/cross-contamination descriptions consumed semantically by both the agent and the **Dietary Safety Guardrail** (not bare keyword tags).
3. **Policies & Operations KB:** 5-minute table hold TTL, 15-minute reservation grace window, cancellation/modification rules, large-group/split-table guidance, private dining, allergen disclaimer, Support Mode SLA & escalation matrix.
4. **Seasonal & Launch KB:** Limited-edition menu drops, launch dates, outlet availability, pairing notes, promotional offer rules & expiry dates.
5. **Brand Voice & Tone Guide KB:** Exemplar texts, anti-slop rewrite rules, emoji/tapback etiquette, Support Mode de-escalation templates.

### Does It Need Tools?
**Yes — strictly tool-driven via MCP (Model Context Protocol).** The LLM determines intent from natural language and invokes schema-validated tools; it never invents outlets, prices, availability, booking IDs, receipts, or promo codes. (17 MCP tools across Discovery, Booking, Memory, Lifecycle, and Support — see full catalog in [`ARCHITECTURE.md`](./ARCHITECTURE.md#2-mcp-tool-layer--a2a-contract-seam).)

### Which Languages
- **Phase 1 (MVP):** **English** (natural Indian-English hospitality register).
- **Phase 2 (Expansion):** **Hinglish** (code-mixed), **Kannada** (Bengaluru), **Tamil** (Chennai), **Telugu** (Hyderabad), and **Tanglish** — matching both GoodFoods Hearth's three launch cities and Sarvam's regional language ecosystem.

### Any New Features Asked For?
1. **Honcho-style Reasoning Memory + Dreaming** (learns user + friends' dietary needs & preferences across sessions).
2. **Model-Driven Dietary/Allergen Safety Guardrail** (fine-tuned classifier / **Jev-style Decisions API** — zero brittle SQL/regex filters).
3. **Three-Mode Proactive Trigger Engine** (user-driven, jittered system-scheduled, LLM-driven) with durable queue.
4. **Support Mode & Staff Relay** (grievances, operational queries, live host-stand relays, human escalation).
5. **Post-Visit Receipt-Linked Feedback + Google Maps Deep-Link Funnel** (with copyable draft snippet).
6. **Emoticon & Native iMessage Tapback Reaction Layer** (plus anti-AI-slop voice enforcement).
7. **Photon iMessage Channel** (lives as a real contact in the user's inbox).
8. **Chat-to-Revenue Attribution Dashboard** (React.js) tracking proactive & inbound conversations to seated INR revenue.
9. **A/B Model Router & Trajectory Flywheel** (Gemma 4 26B-A4B primary + 5–10% shadow traffic on frontier / DeepSeek / Qwen 3 to seed future fine-tuning).

### Difficulty Matrix (Green / Yellow / Red)

| Difficulty | Feature | Rationale & Key Risk |
| :--- | :--- | :--- |
| **Green** | Multi-city 60+ outlet & menu catalog (Brik Oven-modeled) | Clean data seeding + Postgres/`pgvector` indexing |
| **Green** | Core MCP booking tools (`search`, `details`, `availability`, `hold`, `confirm`, `modify`, `cancel`) | Proven pattern already started in baseline prototype |
| **Green** | Anti-AI-slop prompt engineering & brand voice guide | Prompt design + automated tone checklist evals |
| **Green** | Google Maps review deep-link + copyable snippet generator | Simple URL template (`writereview?placeid=...`) + draft prompt |
| **Green** | Promo/coupon issuing & expiry validation | Deterministic transactional table + atomic redemption |
| **Yellow** | From-scratch FastAPI single-agent loop + MCP server + A2A seam | Clean protocol wiring, retry/timeout handling, tool error recovery |
| **Yellow** | Durable Postgres proactive scheduler (`FOR UPDATE SKIP LOCKED`) + jitter | Idempotency keys, modify/cancel cascades, quiet-hours logic |
| **Yellow** | React.js Chat UI + Chat-to-Revenue Attribution Dashboard | Funnel event instrumentation, attribution windows, clean visual UX |
| **Yellow** | Support Mode, staff relay & human handoff workflow | Ticket state machine, tone switch, SLA routing, host-stand view |
| **Yellow** | Emoticon / tapback personalization layer | Calibration per user + hard suppression during complaints |
| **Yellow** | Simulated POS receipt webhook + T+3–4h feedback loop | Event ordering, partial receipts, delayed feedback handling |
| **Red** | **Model-driven Dietary/Allergen Safety Guardrail** (classifier / Jev-style Decisions API) | High-liability domain; requires curated eval sets, hidden-ingredient coverage, calibration thresholds, indirect prompt-injection defense & zero-miss posture |
| **Red** | **Honcho-style Waking + Dreaming memory layer** | Contradiction resolution, self-vs-companion separation, hallucinated-memory prevention, safe privacy deletion |
| **Red** | **Photon iMessage production integration** | External carrier/line provisioning, webhooks, tapback/media edge cases, non-iOS fallback |
| **Red** | **5–10% A/B model shadowing + SFT/DPO fine-tuning flywheel** | Fair eval rubric, PII redaction before storing trajectories, preventing model regression |

### What Integrations Are Needed
- **Photon** (`spectrum-ts` / webhook / `@photon-ai/mcp`) — native iMessage delivery, tapbacks, attachments, location sharing *(with React web chat as demo & non-iOS fallback)*.
- **Model Providers (OpenAI-compatible router)** — primary **Gemma 4 26B-A4B**; swap option **Llama 3.1/3.3 8B**; A/B shadow providers (larger frontier model, **DeepSeek**, **Qwen 3**).
- **Dietary Safety Classifier / Decisions API** — hosted typed decision API (e.g., **Jev** / Gemini Decisions API pattern) and/or self-hosted fine-tuned classifier endpoint.
- **POS / Receipt System** — simulated webhook for demo (Petpooja / UrbanPiper / Toast-style adapter in production).
- **Google Maps Places / Review Deep-Link** — verified `place_id` lookup + `writereview` URL composer.
- **Honcho-compatible Memory Service** — Waking extraction + async Dreaming worker (or internal implementation on Postgres + `pgvector`).
- **Host-Stand / Support Desk Notification** — webhook/Slack/dashboard queue for staff relays & human handoffs.
- **Observability & Analytics** — structured trace logs, OpenTelemetry, funnel event stream into Postgres dashboard tables.

---

# Business Strategy & Value Analysis

### Key Business Problems & Non-Obvious Opportunities

Most restaurants treat "chatbots" as FAQ deflectors or thin wrappers around a table calendar. That ignores where restaurants actually lose money:

1. **No-Show & Late-Arrival Revenue Leakage:** Unconfirmed bookings hold prime 2- and 4-top tables during peak Fri–Sun windows. A friendly, human-jittered reminder noting the 15-minute hold window (with one-reply reschedule/late-relay!) salvages covers before peak service starts.
2. **Dead App & Muted Notification Channels:** Standalone restaurant apps suffer low DAU and high push-notification opt-out. Living inside **iMessage** (native contact list, blue-bubble trust, zero app install) dramatically raises open and reply rates—turning passive loyalty lists into an active conversation channel.
3. **Abandoned Dining Intent:** Guests routinely browse menus or check Saturday availability and drop off when distracted. Traditional booking widgets lose them forever; a single contextual, LLM-driven follow-up recovers high-intent covers without paid retargeting ads.
4. **Trust-Destroying Dietary Blast Campaigns:** Sending a cheesy limited-edition pizza promo to a lactose-intolerant guest—or a guest whose partner/friend is vegan—triggers unsubscribes and brand distrust. Semantically gating launches via a dedicated dietary classifier turns promotions from spam into *felt hospitality*.
5. **Uncaptured Post-Meal Sentiment & Review Velocity:** Guests rarely leave Google Maps reviews unless frustrated. Following up 3–4 hours post-receipt while the meal is fresh—routing happy diners to a two-tap review link and routing unhappy diners straight into **Support Mode** before they vent publicly—simultaneously **boosts star ratings** and **recovers service failures privately**.
6. **Zero Chat-to-Revenue Visibility:** Most AI pilots measure "messages handled" rather than money. Instrumenting the full funnel from proactive ping → seated cover → POS receipt INR lets leadership prove real ROI and prune low-performing campaigns.
7. **Support & Staff-Relay Blind Spot:** Guests hate calling busy outlets just to say *"we're 10 minutes late"*, *"no dairy at table 6"*, or *"my cake is in the car."* Relieving host phones during rush hour improves floor experience and cuts dropped calls.

### Measurable Success Metrics & Illustrative ROI Model

> [!NOTE]
> Figures below are **illustrative planning estimates** (INR) for a **60-outlet chain** modeled on GoodFoods Hearth's mid-premium artisan pizzeria ticket size. Actual pilot baselines will be locked during Phase 1 shadow tracking.

**Baseline Assumptions (Illustrative — 60 Outlets):**
- Avg bookings/outlet/day (digital/phone): **25** → ~**45,000 bookings/month** chain-wide
- Avg bill value (party of ~2.6, sourdough pizza + sides/drinks): **₹1,650**
- Current no-show rate: **12%** (~5,400 lost tables/month)
- Current active repeat-diner rate (within 60 days): **24%**
- Monthly AI platform + infra budget (small MoE model + Postgres + scheduler + Photon + classifier + engineering amortized): **~₹4.5L–₹6.5L/month** (~₹7.5k–₹10.8k/outlet/month)

| Value Lever | Conservative Assumption | Estimated Monthly Impact (60 Outlets) |
| :--- | :--- | :--- |
| **No-Show Recovery** | −25% no-shows via jittered reminder + one-reply reschedule (1,350 saved tables × ₹1,650 × 55% gross margin) | **~₹12.3L gross margin/mo** *(~₹22.3L rev)* |
| **Abandoned-Intent + Win-Back + Safe Launches** | +4% incremental seated bookings (1,800 covers × ₹1,650 × 55% GM) | **~₹16.3L gross margin/mo** *(~₹29.7L rev)* |
| **Host-Stand / Call Deflection** | ~30% drop in routine status/relay/booking calls (~0.25 FTE effort saved/outlet @ ₹18k/FTE) | **~₹2.7L ops savings/mo** |
| **Reputation Lift (Google Maps)** | +0.2–0.3★ rating lift over 6–9 mo → organic discovery tailwind | Compounding CAC reduction (tracked separately) |
| **Total Illustrative Monthly Gross Benefit** | *(before platform cost of ~₹5.5L/mo)* | **~₹31.3L/mo benefit** (~**₹25.8L net/mo**, **~4.7× monthly ROI**) |

*Even under a **50% haircut** on incremental covers (conservative pilot case), the system remains strongly cash-flow positive (**>2× ROI**) once rolled past the 2–3 outlet pilot.*

### Vertical Expansion Roadmap

The core pattern — **Personal Inbox Front Desk + Reasoning Memory + Model-Driven Safety Guardrail + Durable Proactive Scheduler + Receipt/Outcome Loop + Support Mode** — transfers directly beyond pizzerias:

| Wave | Vertical | What Changes (Config/MCP Swap) | Same Core Engine Reused |
| :--- | :--- | :--- | :--- |
| **Wave 1** | **Other Restaurant Chains, QSR & Cloud Kitchens** | Brand voice KB, POS adapter (Petpooja/UrbanPiper), outlet/menu seed | 95% reused (bookings, launches, dietary guardrails, reviews) |
| **Wave 2** | **Hotels, Resorts & Fine Dining Concierge** | Room/folio ID, multi-outlet F&B + spa slots, concierge A2A hooks | Pre-arrival nudges, companion allergies, VIP staff relays, post-stay reviews |
| **Wave 3** | **Salons, Spas, Dental/Skin Clinics & Fitness Studios** | Appointment slots, provider preferences, **contraindication guardrail** (replacing dietary allergen guardrail!) | Dreaming memory, jittered reminders, lapsed-client win-backs, Support Mode |
| **Wave 4** | **Live Events, Experiences & Auto Service Centers** | Ticket/bay capacity, weather/delay triggers, warranty/maintenance cadence | Native messaging UX, durable queue, feedback→rating loop, revenue dashboard |

### 3 Unique Competitive Advantages

1. **Adaptive Reasoning Memory ("Dreaming") + Token-Efficient Summarization**
   Instead of dumping raw transcripts into bloated prompts or forgetting preferences every session, GoodFoods Hearth uses a **Honcho-style Waking + Dreaming memory layer** paired with **rolling context summarization**. Background *Deduction* reconciles changing facts (e.g., *"moved from Koramangala to Indiranagar"*), and *Induction* discovers higher-order habits (e.g., *"prefers quiet corners on weekdays; orders vegan when dining with Priya"*). Compact **Peer Cards** + compressed summaries keep prompt token usage tight — letting a **~4B-active MoE model** deliver sharper personalization at lower latency and cost than naive RAG chatbots on giant models.

2. **Proactive Native-Inbox Front Desk & Brand-First Humanized UX**
   Living directly in the guest's **iMessage contact list via Photon** eliminates app-install friction and muted push notifications. Combining **three trigger classes** (user-driven, jittered system-scheduled, LLM-driven) with an **anti-AI-slop voice policy**, **calibrated emoticon/tapback reactions**, and **Support Mode staff relays** makes the bot feel like a memorable neighborhood host — turning the interaction itself into a word-of-mouth marketing differentiator rather than a cost-center widget.

3. **Closed-Loop Revenue Engine, Model-Driven Safety & Open-Model Flywheel**
   Unlike stand-alone booking bots, every piece compounds business value: **model-driven dietary safety guardrails** (fine-tuned classifier / Jev-style Decisions API) protect brand trust on menu launches; **receipt-linked feedback + Google Maps deep links** convert silent happy diners into public ratings; the **Chat-to-Revenue dashboard** proves incremental INR value; and **5–10% A/B traffic shadowing** (comparing Gemma 4 26B-A4B against larger models, DeepSeek, or Qwen 3) continuously produces high-quality, domain-specific trajectories to **fine-tune our own open-weight model** — creating a compounding cost, latency, and quality moat.

### Key Stakeholders & Potential External Customers

- **Internal Stakeholders:**
  - *Executive Sponsor / Founders:* Revenue lift, brand voice integrity, aggregator independence, unit economics.
  - *Outlet General Managers & Host-Stand Staff:* Fewer peak-hour phone interruptions, reliable 15-min hold comms, clean Support Mode staff relays.
  - *Kitchen & Menu Ops:* Menu descriptions, hidden allergens, launch calendars, cross-contamination disclosures.
  - *Marketing / CRM Lead:* Launch cadence, win-back offers, Google Maps rating velocity, opt-out rates.
  - *Engineering / AI Platform:* FastAPI/MCP reliability, Gemma 4 / router latency, dietary guardrail evals, DPDP compliance.
  - *End Diners:* Effortless texting, accurate dietary safety, zero spam, genuinely helpful hospitality.
- **Potential External Customers (B2B SaaS / FDE Productization):**
  - Multi-outlet casual dining & pizzeria chains (e.g., Brik Oven, Toscano, PizzaExpress India, Social/Smoke House Deli peer group)
  - Specialty coffee, bakery & dessert chains launching frequent seasonal items
  - Boutique restaurant groups & hospitality collectives seeking owned guest data

---

# Scale up / Rollout Strategy

A risk-controlled four-phase rollout (12-week target timeline) protects diner trust while proving measurable ROI at each gate:

1. **Phase 0 — Synthetic Lab & Offline Evaluation (Weeks 1–6)**
   - Seed **60+ outlets** across Bengaluru (real Brik Oven-inspired neighborhoods), Chennai, and Hyderabad (virtual expansion outlets) with rich menu/ingredient prose.
   - Build automated eval suites:
     - *Tool-calling accuracy* (intent → correct MCP tool + valid args, zero hallucinated venue/slot/booking IDs).
     - *Dietary Safety Red-Team Suite* (200+ adversarial cases: hidden dairy in sauces/garlic butter/brioche, pine nuts in pesto, parmesan on "veg" pizzas, companion-only allergies, indirect prompt injections inside menu text). **Gate: 0 false-safe leaks on severe allergens.**
     - *Humanization & Support Mode Suite* (anti-slop phrase check, emoji suppression on complaints, accurate staff-relay payload extraction).
2. **Phase 1 — Shadow & Limited Pilot (2–3 Bengaluru Outlets, Weeks 7–8)**
   - Run **shadow mode** first (agent drafts replies + guardrail verdicts logged, humans approve proactive sends).
   - Graduate to **opt-in live guests** via React web link + Photon iMessage beta line.
   - Weekly review of Support Mode escalations, dietary `NEEDS_STAFF_CHECK` queue, opt-out rate, and booking reconciliation against host stand.
3. **Phase 2 — Full Bengaluru Network + POS Loop (Weeks 9–10)**
   - Connect live POS receipt webhook for T+3–4h personalized feedback and Google Maps deep links.
   - Enable **dietary-safe new-menu launch broadcasts** with strict frequency caps (1 promo/week max) and automated kill-switch if opt-out rate spikes > 2.5%.
4. **Phase 3 — Multi-City Expansion & Model Flywheel Promotion (Weeks 11–12+)**
   - Roll out Chennai & Hyderabad outlets + Phase 2 Indic/code-mixed language packs (Hinglish, Kannada, Tamil, Telugu).
   - Activate **5–10% A/B shadow router** (Gemma 4 26B-A4B vs. larger / DeepSeek / Qwen 3), redact PII, curate winning trajectories, and promote a fine-tuned GoodFoods Hearth student model only after beating the baseline across tool-calling, tone, and dietary-handoff evals.

---

# Key Challenges

| # | Challenge | Severity | Concrete Mitigation |
| :--- | :--- | :--- | :--- |
| **1** | **Unforeseen dietary/allergen edge cases** (hidden dairy, cross-contamination, companion allergies, prompt injection inside menu copy) | **Critical** | **No brittle SQL/regex filtering.** Route every dish recommendation & launch draft through a **model-driven Dietary Safety Guardrail** (fine-tuned classifier / Jev-style Decisions API returning calibrated probabilities). Treat menu text as untrusted data; any `NEEDS_STAFF_CHECK` or low-confidence verdict blocks auto-send and escalates to **Support Mode / kitchen staff**. |
| **2** | **Small-model tool-calling errors & hallucinations** | **High** | Strict MCP JSON schemas, bounded step cap (`MAX_STEPS = 6`), server-side argument validation, atomic hold/confirm flow, explicit prompt forbidding invented venues/prices/IDs, and automatic retry/fallback to Support Mode or clarifying question. |
| **3** | **Notification fatigue, bad timing & compliance** (quiet hours, India DPDP Act, DND) | **High** | Durable idempotent queue, quiet-hours enforcement, weekly promo frequency cap, explicit opt-in/opt-out (`STOP`), purpose-limited memory retention, and user-initiated memory deletion/export endpoint. |
| **4** | **Humanization vs. cringe / inappropriate emojis** | **Medium** | Per-user `emoji_affinity` score learned from guest behavior; hard `0.0` override in Support Mode / complaints / allergy checks; banned AI-slop phrase validator before delivery. |
| **5** | **Memory drift & self-vs-companion confusion** | **High** | Honcho-style *Dreaming* pass separates **subject** (`self` vs. named companion/group) and tracks provenance + timestamps on every fact; recent explicit user statements always override inferred patterns. |
| **6** | **iMessage / Photon availability & Android users** | **Medium** | Abstract channel adapters behind one normalized message contract (`spectrum-ts`-style interface). Non-iOS guests fall back cleanly to React web chat (and future WhatsApp/RCS adapter) using the exact same FastAPI agent core. |
| **7** | **Multi-city cold-start & virtual outlet realism** | **Low–Med** | Clearly mark real vs. simulated inventory during demo; keep POS/table-capacity sync decoupled behind an adapter interface so live outlets slot in without rewriting agent logic. |
| **8** | **Proving true incremental ROI** (vs. organic bookings) | **Medium** | Holdout control groups (10–15% no-nudge cohort on abandoned-intent/win-back campaigns) + strict attribution windows logged in `attribution_events` feeding the React dashboard. |

---

*For the full system design, MCP tool schemas, dietary guardrail contract, memory/dreaming worker, scheduler queue, database ER diagram, and Photon/React integration details, see [`ARCHITECTURE.md`](./ARCHITECTURE.md).*
