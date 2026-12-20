-- GoodFood Hearth — PostgreSQL 16 + pgvector Schema
-- Idempotent DDL: safe to run repeatedly during setup/seeding.

CREATE EXTENSION IF NOT EXISTS vector;

-- =====================================================================
-- 1. CATALOG: Venues, Table Inventory, Menu Chunks, Menu Items, Promos
-- =====================================================================

CREATE TABLE IF NOT EXISTS venues (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    venue_code              TEXT NOT NULL UNIQUE,
    slug                    TEXT NOT NULL UNIQUE,
    name                    TEXT NOT NULL,
    city                    TEXT NOT NULL,
    area                    TEXT NOT NULL,
    address                 TEXT NOT NULL,
    pincode                 TEXT,
    phone                   TEXT,
    format                  TEXT NOT NULL DEFAULT 'neighborhood',
    open_hours              TEXT NOT NULL DEFAULT '11:00-23:00',
    avg_cost_for_two_inr    INTEGER NOT NULL DEFAULT 1200,
    rating                  NUMERIC(3, 2) NOT NULL DEFAULT 4.4,
    outdoor                 BOOLEAN NOT NULL DEFAULT FALSE,
    parking                 BOOLEAN NOT NULL DEFAULT FALSE,
    wheelchair_accessible   BOOLEAN NOT NULL DEFAULT FALSE,
    unlimited_pizza         BOOLEAN NOT NULL DEFAULT FALSE,
    programs                JSONB NOT NULL DEFAULT '[]'::jsonb,
    tags                    JSONB NOT NULL DEFAULT '[]'::jsonb,
    capacity                INTEGER NOT NULL DEFAULT 0,
    max_single_table        INTEGER NOT NULL DEFAULT 0,
    zones                   JSONB NOT NULL DEFAULT '[]'::jsonb,
    google_place_id         TEXT NOT NULL,
    is_virtual              BOOLEAN NOT NULL DEFAULT FALSE,
    source_template_slug    TEXT,
    notes                   TEXT,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_venues_city_area ON venues (LOWER(city), LOWER(area));

CREATE TABLE IF NOT EXISTS venue_tables (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    venue_id    UUID NOT NULL REFERENCES venues(id) ON DELETE CASCADE,
    table_code  TEXT NOT NULL,
    seats       INTEGER NOT NULL CHECK (seats > 0),
    zone        TEXT NOT NULL DEFAULT 'indoor',
    combinable  BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (venue_id, table_code)
);

CREATE INDEX IF NOT EXISTS idx_venue_tables_venue ON venue_tables (venue_id, seats);

-- Category-level semantic chunks (30 rows).
-- Intentionally NO HNSW index: exact cosine scan over 30 x 768 floats takes
-- < 0.1 ms with 100% recall. Revisit HNSW only past ~10,000 unscoped vectors.
CREATE TABLE IF NOT EXISTS menu_chunks (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    chunk_key       TEXT NOT NULL UNIQUE,
    category        TEXT NOT NULL,
    menu_section    TEXT NOT NULL,
    title           TEXT NOT NULL,
    chunk_text      TEXT NOT NULL,
    item_ids        JSONB NOT NULL DEFAULT '[]'::jsonb,
    item_count      INTEGER NOT NULL DEFAULT 0,
    embedding       vector(768),
    embedding_model TEXT,
    tsv             TSVECTOR GENERATED ALWAYS AS (
        to_tsvector('english', COALESCE(title, '') || ' ' || COALESCE(category, '') || ' ' || COALESCE(chunk_text, ''))
    ) STORED,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_menu_chunks_tsv ON menu_chunks USING GIN (tsv);

-- Cleaned item-level catalog (197 items).
-- metadata_allergens is strictly non-authoritative metadata; the model-driven
-- dietary guardrail always evaluates full_description + prep_and_kitchen_notes.
CREATE TABLE IF NOT EXISTS menu_items (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    item_code               TEXT NOT NULL UNIQUE,
    chunk_id                UUID NOT NULL REFERENCES menu_chunks(id) ON DELETE CASCADE,
    name                    TEXT NOT NULL,
    category                TEXT NOT NULL,
    subcategory             TEXT,
    menu_section            TEXT NOT NULL,
    full_description        TEXT NOT NULL,
    prep_and_kitchen_notes  TEXT NOT NULL DEFAULT '',
    price_inr               INTEGER,
    prices                  JSONB,
    dietary                 TEXT NOT NULL DEFAULT 'veg',
    metadata_allergens      JSONB NOT NULL DEFAULT '[]'::jsonb,
    tags                    JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommended_add_on      TEXT,
    nutrition               JSONB,
    outlets_scope           JSONB NOT NULL DEFAULT '"all"'::jsonb,
    tax_note                TEXT NOT NULL DEFAULT 'exclusive_of_taxes',
    image_url               TEXT,
    category_image_url      TEXT,
    is_new_launch           BOOLEAN NOT NULL DEFAULT FALSE,
    tsv                     TSVECTOR GENERATED ALWAYS AS (
        setweight(to_tsvector('english', COALESCE(name, '')), 'A') ||
        setweight(to_tsvector('english', COALESCE(category, '')), 'B') ||
        setweight(to_tsvector('english', COALESCE(full_description, '') || ' ' || COALESCE(prep_and_kitchen_notes, '')), 'C')
    ) STORED,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_menu_items_chunk ON menu_items (chunk_id);
CREATE INDEX IF NOT EXISTS idx_menu_items_tsv ON menu_items USING GIN (tsv);

CREATE TABLE IF NOT EXISTS promotions (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    promo_code            TEXT NOT NULL UNIQUE,
    kind                  TEXT NOT NULL CHECK (kind IN ('offer', 'program')),
    title                 TEXT NOT NULL,
    tagline               TEXT,
    price_inr             INTEGER,
    price_note            TEXT,
    schedule              TEXT,
    terms                 JSONB NOT NULL DEFAULT '[]'::jsonb,
    details               JSONB NOT NULL DEFAULT '{}'::jsonb,
    eligible_outlet_slugs JSONB NOT NULL DEFAULT '"all"'::jsonb,
    active                BOOLEAN NOT NULL DEFAULT TRUE
);

-- =====================================================================
-- 2. GUESTS, MEMORY, CONVERSATIONS & REACTIONS
-- =====================================================================

CREATE TABLE IF NOT EXISTS users (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone_or_handle     TEXT NOT NULL UNIQUE,
    channel             TEXT NOT NULL DEFAULT 'web',
    name                TEXT NOT NULL,
    embers_points       INTEGER NOT NULL DEFAULT 0,
    promo_opt_in        BOOLEAN NOT NULL DEFAULT TRUE,
    preferred_language  TEXT NOT NULL DEFAULT 'en',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS peer_cards (
    user_id         UUID PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    home_city       TEXT NOT NULL DEFAULT 'Bengaluru',
    preferred_areas JSONB NOT NULL DEFAULT '[]'::jsonb,
    dietary_summary JSONB NOT NULL DEFAULT '[]'::jsonb,
    companions_diet JSONB NOT NULL DEFAULT '[]'::jsonb,
    favorite_dishes JSONB NOT NULL DEFAULT '[]'::jsonb,
    emoji_affinity  DOUBLE PRECISION NOT NULL DEFAULT 0.35 CHECK (emoji_affinity >= 0.0 AND emoji_affinity <= 1.0),
    rolling_summary TEXT NOT NULL DEFAULT '',
    last_dream_at   TIMESTAMPTZ,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- User-scoped memories; exact cosine scan filtered by user_id (no HNSW needed).
CREATE TABLE IF NOT EXISTS memories (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    subject         TEXT NOT NULL DEFAULT 'self',
    category        TEXT NOT NULL,
    content         TEXT NOT NULL,
    embedding       vector(768),
    embedding_model TEXT,
    confidence      DOUBLE PRECISION NOT NULL DEFAULT 0.9 CHECK (confidence >= 0.0 AND confidence <= 1.0),
    status          TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'superseded', 'expired')),
    source_msg_id   UUID,
    expires_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_memories_user_status ON memories (user_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS conversations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    thread_key      TEXT NOT NULL UNIQUE,
    title           TEXT NOT NULL,
    subtitle        TEXT NOT NULL DEFAULT '',
    scenario_key    TEXT NOT NULL DEFAULT 'general',
    mode            TEXT NOT NULL DEFAULT 'concierge' CHECK (mode IN ('concierge', 'support')),
    badge           TEXT,
    unread_count    INTEGER NOT NULL DEFAULT 0,
    last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations (user_id, last_updated_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender          TEXT NOT NULL CHECK (sender IN ('agent', 'user', 'system')),
    mode            TEXT NOT NULL DEFAULT 'concierge' CHECK (mode IN ('concierge', 'support')),
    text            TEXT,
    card_payload    JSONB,
    thought_trace   JSONB,
    receipt_status  TEXT CHECK (receipt_status IN ('sent', 'delivered', 'read') OR receipt_status IS NULL),
    tapback         TEXT,
    sentiment       TEXT CHECK (sentiment IN ('positive', 'neutral', 'negative') OR sentiment IS NULL),
    tool_context    JSONB NOT NULL DEFAULT '[]'::jsonb,
    model_id        TEXT,
    provider        TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation ON messages (conversation_id, created_at ASC);

CREATE TABLE IF NOT EXISTS message_reactions (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    message_id        UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    actor             TEXT NOT NULL CHECK (actor IN ('agent', 'user')),
    reaction_key      TEXT NOT NULL,
    emoji             TEXT NOT NULL,
    channel           TEXT NOT NULL DEFAULT 'web',
    reason            TEXT NOT NULL DEFAULT '',
    blocked_by_policy BOOLEAN NOT NULL DEFAULT FALSE,
    policy_note       TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (message_id, actor)
);

-- =====================================================================
-- 3. BOOKINGS & BILLING (Table-Level Inventory)
-- =====================================================================

CREATE TABLE IF NOT EXISTS reservations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    booking_code    TEXT NOT NULL UNIQUE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    venue_id        UUID NOT NULL REFERENCES venues(id) ON DELETE RESTRICT,
    guest_name      TEXT NOT NULL,
    guest_phone     TEXT,
    booking_date    DATE NOT NULL,
    slot            TEXT NOT NULL,
    party_size      INTEGER NOT NULL CHECK (party_size > 0),
    status          TEXT NOT NULL CHECK (
        status IN ('HELD', 'CONFIRMED', 'MODIFIED', 'SEATED', 'COMPLETED', 'CANCELLED', 'EXPIRED', 'NO_SHOW')
    ),
    slot_version    INTEGER NOT NULL DEFAULT 1,
    hold_expires_at TIMESTAMPTZ,
    dietary_note    TEXT,
    occasion_note   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_reservations_venue_slot ON reservations (venue_id, booking_date, slot, status);
CREATE INDEX IF NOT EXISTS idx_reservations_user ON reservations (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS reservation_tables (
    reservation_id  UUID NOT NULL REFERENCES reservations(id) ON DELETE CASCADE,
    table_id        UUID NOT NULL REFERENCES venue_tables(id) ON DELETE RESTRICT,
    booking_date    DATE NOT NULL,
    slot            TEXT NOT NULL,
    active          BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (reservation_id, table_id)
);

CREATE INDEX IF NOT EXISTS idx_res_tables_lookup ON reservation_tables (table_id, booking_date, slot) WHERE active = TRUE;

CREATE TABLE IF NOT EXISTS receipts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    receipt_code    TEXT NOT NULL UNIQUE,
    reservation_id  UUID REFERENCES reservations(id) ON DELETE SET NULL,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    venue_id        UUID NOT NULL REFERENCES venues(id) ON DELETE RESTRICT,
    total_inr       INTEGER NOT NULL CHECK (total_inr >= 0),
    embers_earned   INTEGER NOT NULL DEFAULT 0,
    paid_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS receipt_items (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    receipt_id      UUID NOT NULL REFERENCES receipts(id) ON DELETE CASCADE,
    menu_item_id    UUID NOT NULL REFERENCES menu_items(id) ON DELETE RESTRICT,
    qty             INTEGER NOT NULL CHECK (qty > 0),
    unit_price_inr  INTEGER NOT NULL CHECK (unit_price_inr >= 0)
);

-- =====================================================================
-- 4. LIFECYCLE, SUPPORT & TELEMETRY
-- =====================================================================

CREATE TABLE IF NOT EXISTS scheduled_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reservation_id  UUID REFERENCES reservations(id) ON DELETE CASCADE,
    event_type      TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    run_at          TIMESTAMPTZ NOT NULL,
    status          TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'SENT', 'CANCELLED', 'SKIPPED')),
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_scheduled_pending ON scheduled_events (status, run_at) WHERE status = 'PENDING';

CREATE TABLE IF NOT EXISTS feedback (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reservation_id      UUID REFERENCES reservations(id) ON DELETE SET NULL,
    receipt_id          UUID REFERENCES receipts(id) ON DELETE SET NULL,
    venue_id            UUID NOT NULL REFERENCES venues(id) ON DELETE RESTRICT,
    rating              INTEGER NOT NULL CHECK (rating >= 1 AND rating <= 5),
    sentiment           TEXT NOT NULL CHECK (sentiment IN ('positive', 'neutral', 'negative')),
    comment             TEXT NOT NULL DEFAULT '',
    review_link_clicked BOOLEAN NOT NULL DEFAULT FALSE,
    draft_snippet       TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS offers (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code            TEXT NOT NULL UNIQUE,
    tag             TEXT NOT NULL DEFAULT 'EMBERS CIRCLE PERK',
    title           TEXT NOT NULL,
    perk_desc       TEXT NOT NULL,
    discount_meta   JSONB NOT NULL DEFAULT '{}'::jsonb,
    expires_at      TIMESTAMPTZ NOT NULL,
    redeemed_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS support_tickets (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ticket_code         TEXT NOT NULL UNIQUE,
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    venue_id            UUID NOT NULL REFERENCES venues(id) ON DELETE RESTRICT,
    reservation_id      UUID REFERENCES reservations(id) ON DELETE SET NULL,
    category            TEXT NOT NULL,
    severity            TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    status              TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ESCALATED', 'RESOLVED', 'CLOSED')),
    sla_minutes         INTEGER NOT NULL DEFAULT 30,
    preferred_followup  TEXT,
    summary             TEXT NOT NULL,
    assigned_to         TEXT NOT NULL DEFAULT 'host_stand',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tickets_user_status ON support_tickets (user_id, status);

CREATE TABLE IF NOT EXISTS staff_notes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    venue_id        UUID NOT NULL REFERENCES venues(id) ON DELETE RESTRICT,
    reservation_id  UUID REFERENCES reservations(id) ON DELETE SET NULL,
    user_id         UUID REFERENCES users(id) ON DELETE SET NULL,
    note_type       TEXT NOT NULL DEFAULT 'host_stand',
    note_text       TEXT NOT NULL,
    acknowledged    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS guardrail_logs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID REFERENCES users(id) ON DELETE SET NULL,
    menu_item_id        UUID REFERENCES menu_items(id) ON DELETE SET NULL,
    item_code           TEXT,
    subject_profiles    JSONB NOT NULL DEFAULT '[]'::jsonb,
    strictness_level    TEXT NOT NULL DEFAULT 'standard',
    verdict             TEXT NOT NULL CHECK (verdict IN ('SAFE', 'UNSAFE', 'NEEDS_STAFF_CHECK')),
    violates_constraint BOOLEAN NOT NULL,
    p_safe              DOUBLE PRECISION NOT NULL CHECK (p_safe >= 0.0 AND p_safe <= 1.0),
    risk_severity       INTEGER NOT NULL CHECK (risk_severity >= 1 AND risk_severity <= 5),
    matched_concern     TEXT,
    rationale           TEXT,
    model_id            TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS attribution_events (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reservation_id  UUID REFERENCES reservations(id) ON DELETE SET NULL,
    source_trigger  TEXT NOT NULL,
    stage           TEXT NOT NULL,
    revenue_inr     INTEGER NOT NULL DEFAULT 0,
    meta            JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ab_trajectories (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID REFERENCES conversations(id) ON DELETE SET NULL,
    model_id        TEXT NOT NULL,
    bucket          TEXT NOT NULL,
    sanitized_trace JSONB NOT NULL DEFAULT '{}'::jsonb,
    outcome_score   DOUBLE PRECISION,
    latency_ms      INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
