create extension if not exists "pgcrypto";

create table rooms (
  id uuid primary key default gen_random_uuid(),
  name text not null default 'Hyderabad Squad',
  marketplace jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table agents (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references rooms(id) on delete cascade,
  slug text not null,
  display_name text not null,
  language text not null default 'en-IN',
  ap2_mandate jsonb not null default '{
    "max_auto_paise": 250000,
    "daily_cap_paise": 500000,
    "blocked_categories": ["alcohol", "tobacco"],
    "frozen": false
  }'::jsonb,
  created_at timestamptz not null default now(),
  unique (room_id, slug)
);

create table vault_cards (
  id uuid primary key default gen_random_uuid(),
  agent_id uuid not null references agents(id) on delete cascade,
  bank_code text not null,
  card_code text not null,
  card_label text not null,
  encrypted_secret text not null,
  monthly_cap_paise integer not null default 500000,
  cap_used_paise integer not null default 0,
  is_shared_with_group boolean not null default true,
  is_frozen boolean not null default false,
  created_at timestamptz not null default now()
);

create table transactions (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references rooms(id) on delete cascade,
  merchant text not null default 'zomato',
  requested_by_agent_id uuid not null references agents(id),
  payer_agent_id uuid not null references agents(id),
  payer_card_id uuid references vault_cards(id),
  gross_paise integer not null check (gross_paise > 0),
  discount_paise integer not null default 0 check (discount_paise >= 0),
  net_paise integer not null check (net_paise >= 0),
  offer_applied text,
  purchase jsonb,
  receipt_ref text,
  idempotency_key text not null,
  status text not null default 'PAID' check (status in ('PENDING', 'PAID', 'FAILED')),
  created_at timestamptz not null default now(),
  unique (room_id, idempotency_key)
);

create table splits (
  id uuid primary key default gen_random_uuid(),
  transaction_id uuid not null references transactions(id) on delete cascade,
  room_id uuid not null references rooms(id) on delete cascade,
  agent_id uuid not null references agents(id),
  share_paise integer not null check (share_paise >= 0),
  is_payer boolean not null default false,
  prism_verdict text not null default 'AUTO_APPROVED'
    check (prism_verdict in ('AUTO_APPROVED', 'FLAGGED', 'DISPUTED')),
  prism_confidence numeric(4,3),
  prism_reason text,
  status text not null default 'PENDING'
    check (status in ('PENDING', 'CONFIRMED', 'SETTLED')),
  created_at timestamptz not null default now(),
  unique (transaction_id, agent_id)
);

create table agent_events (
  id uuid primary key default gen_random_uuid(),
  room_id uuid not null references rooms(id) on delete cascade,
  transaction_id uuid references transactions(id) on delete cascade,
  step_order integer not null,
  actor text not null,
  event_type text not null,
  latency_ms integer,
  payload jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
