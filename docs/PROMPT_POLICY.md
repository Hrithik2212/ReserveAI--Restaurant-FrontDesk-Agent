# GoodFoods Hearth — Prompt Engineering, Policy & Context Design

> Companion to [`ARCHITECTURE.md`](./ARCHITECTURE.md) and [`USE_CASE.md`](./USE_CASE.md).
> Source prompts: [`agent/prompts/concierge.md`](../agent/prompts/concierge.md), [`agent/prompts/support.md`](../agent/prompts/support.md), [`agent/prompts/humanizer_rewrite.md`](../agent/prompts/humanizer_rewrite.md).

---

## 1. Design Principle: Prompts as Deterministic Policies

Small open-weight models (`Gemma 4 26B-A4B`, `Llama 3.1/3.3 8B`) drift when given long, vague, or contradictory instructions. GoodFoods Hearth enforces deterministic behavior through **three reinforcing layers**:

1. **External Decisions API Pre-Routing (`agent/prompts/router.py`):** Calls `gemini-decision-2` (`POST /v1beta/decisions`) once per turn with **3 isolated typed questions** (`mode`, `is_grievance_or_ops`, `is_allergy_or_safety`) — zero output tokens, calibrated probabilities, default always `concierge`.
2. **Code-Enforced Orchestrator & Allowlists (`agent/prompts/policy.py`, `agent/prompts/orchestrator.py`):** Physically removes unauthorized tools per mode, caps reactions (`<= 1/turn`, Step 1 only, Concierge only), caps mid-turn mode switches (`<= 1/turn`), and forces `emoji_affinity = 0.0` in Support and allergy/safety contexts.
3. **Zero-Conflict Mode Prompts (`agent/prompts/`):** Completely separate `concierge.md` and `support.md` policies sharing an identical **5-tier precedence ladder**.

---

## 2. Mode Routing Rules

| Signal | Threshold | Route | Notes |
| :--- | :--- | :--- | :--- |
| `is_allergy_or_safety` (`noul`) | `p >= 0.45` | `support` | Conservative safety bias; sets `allergy_or_safety=True` (forces `emoji_affinity=0.0` + mandatory `recall_memory`). |
| `is_grievance_or_ops` (`noul`) | `p >= 0.60` | `support` | Catches mixed turns (e.g., complaint + booking) so Support runs **first**, then switches back to Concierge. |
| `mode == "support"` (`choice`) | `p >= 0.65` | `support` | High-confidence Support classification (including ticket follow-ups via `previous_mode` + `has_open_ticket`). |
| Fallback / offline / low confidence | — | `concierge` | Always defaults to Concierge; LLM can still self-override via `switch_mode`. |

Decisions API is **re-run every turn** with `{previous_mode, has_open_ticket, last_assistant_message, guest_message}`. It does **not** decide emoji reactions — Concierge owns Step 1 reactions directly.

---

## 3. Tool Allowlist Separation

| Capability | `concierge` | `support` | Policy Rule |
| :--- | :---: | :---: | :--- |
| `react_with_emoji` | ✅ | ❌ | Step 1 only, max 1/turn, blocked on safety/negative/proactive turns |
| `generate_review_link` | ✅ | ❌ | Unhappy guests can never receive Google Maps review prompts |
| `search_restaurants`, `search_menu_items`, `check_availability`, `hold_table`, `confirm_booking`, `modify_booking`, `cancel_booking`, `schedule_followup`, `issue_offer` | ✅ | ❌ | Discovery, booking & lifecycle belong to Concierge |
| `relay_staff_note` | ✅ | ✅ | **Explicit boundary:** Concierge = occasion/seating/late arrival; Support = allergy/kitchen-safety/incident |
| `recall_memory`, `save_memory`, `get_restaurant_details`, `record_feedback` | ✅ | ✅ | Shared read/write helpers |
| `create_support_ticket`, `escalate_to_human` | ❌ | ✅ | Strictly Support-only |
| `switch_mode` | ✅ | ✅ | Self-override escape hatch (max 1 switch/turn) |

---

## 4. Five-Tier Rule Precedence (Identical in Both Modes)

1. **Safety & Truthfulness** (never invent data, never guess allergen safety)
2. **Mode & Tool Boundaries** (never fake out-of-mode tools; call `switch_mode`)
3. **Deterministic Turn Order** (Reaction → Conditional Memory → Category Queue → Sequential Execution → Reply)
4. **Persona & Hospitality** (Concierge = warm manager-friend; Support = calm, accountable specialist)
5. **Brevity & Texting Humanization** (shapes surface text only — never drops required facts)

---

## 5. Cache-Friendly Context Budget (`agent/prompts/context.py`)

| Layer | Content | Mutability | Budget |
| :--- | :--- | :--- | :--- |
| **L1** | Static `concierge.md` or `support.md` | Static per mode (prompt-cache friendly!) | ~900–1,200 tok |
| **L2** | Dynamic turn envelope (IST time, channel, trigger, policy constants, `emoji_affinity`) | Per turn | ~80–120 tok |
| **L3** | Compact Peer Card + active reservations + open tickets + optional `HandoffEnvelope` | Per user/session | ~200–300 tok |
| **L4** | Rolling conversation summary | Updated async post-turn | ~250–350 tok |
| **L5** | Sliding window (last 12 msgs; older tool JSON compacted to ID/status stubs) | Rolling window | ~800–1,200 tok |

---

## 6. Two-Stage Output Humanization (`agent/prompts/humanizer.py`)

1. **Stage 1 (Always runs, deterministic):** Strips leaked code fences/JSON, flags banned AI/corporate slop phrases, flags internal term leaks (`switch_mode`, `Support mode`), strips markdown walls on `imessage`, enforces emoji cap (`0` in Support/safety), blocks review URLs in Support, splits into max 3 mobile bubbles.
2. **Stage 2 (Conditional rewrite):** Invoked only when Stage 1 flags slop/formatting violations and a rewrite client is configured. Protected by `verify_fact_preservation()`, which rolls back to the Stage 1 sanitized draft if any booking/ticket code, INR price, date, time, URL, or dietary caution marker is dropped.
