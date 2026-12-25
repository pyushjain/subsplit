-- Apply once to an existing SubSplit project. No backfill is required.
alter table rooms add column if not exists marketplace jsonb not null default '{}'::jsonb;
alter table transactions add column if not exists purchase jsonb;
