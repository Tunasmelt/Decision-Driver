-- One row per request to the AI service, for the limits per user. The rules at the top of 0001_account.sql apply here too.

create table ai_calls (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    feature text not null check (feature in ('criteria-suggestion', 'decision-analysis')),
    model text not null,
    -- Empty while the call runs, and when the AI service didn't say.
    input_tokens integer check (input_tokens >= 0),
    output_tokens integer check (output_tokens >= 0),
    -- The highest cost the call can have, until the real one is known.
    cost_usd numeric not null check (cost_usd >= 0),
    -- Empty while the call runs.
    duration_ms integer check (duration_ms >= 0)
);
create index on ai_calls (user_id, created_at);

alter table ai_calls enable row level security;
alter table ai_calls force row level security;
create policy owner_only on ai_calls for all
    using (user_id = nullif(current_setting('app.user_id', true), '')::uuid)
    with check (user_id = nullif(current_setting('app.user_id', true), '')::uuid);
grant select, insert, update, delete on ai_calls to howsure_api;
