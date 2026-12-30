-- Decision workspace. The rules at the top of 0001_account.sql apply here too.

alter table decisions
    -- Empty in rows from before this migration. They show their objective as the title.
    add column title text,
    add column deadline date,
    add column category text check (category in ('work', 'money', 'personal', 'people', 'other')),
    add column importance text check (importance in ('low', 'medium', 'high')),
    add column reversibility text check (reversibility in ('easy', 'hard', 'one-way')),
    add column status text not null default 'open' check (status in (
        'open', 'decided', 'reviewed', 'quick', 'archived'
    )),
    -- Whether the Option "do nothing / wait" is on. The API turns it on for a new Decision and adds that Option.
    add column wait_option boolean not null default false;

alter table options
    add column description text,
    add column rough_cost text,
    add column rough_time text,
    add column is_wait boolean not null default false;
create unique index on options (user_id, decision_id) where is_wait;

alter table scores
    add column reason text,
    add column by text not null default 'user' check (by in ('user', 'ai')),
    add check (by = 'ai' or reason is null),
    add unique (user_id, option_id, criterion_id);

create table analysis_items (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    option_id uuid not null,
    -- The order within the items that were saved together.
    position smallint not null default 0,
    section text not null check (section in (
        'pro', 'con', 'risk', 'short_term', 'long_term', 'cost_benefit', 'question'
    )),
    text text not null,
    likelihood text check (likelihood in ('low', 'medium', 'high')),
    impact text check (impact in ('low', 'medium', 'high')),
    -- Whether the user has changed it.
    edited boolean not null default false,
    foreign key (user_id, option_id) references options (user_id, id) on delete cascade,
    check ((section = 'risk') = (likelihood is not null)),
    check ((section = 'risk') = (impact is not null))
);
create index on analysis_items (user_id, option_id);

alter table analysis_items enable row level security;
alter table analysis_items force row level security;
create policy owner_only on analysis_items for all
    using (user_id = nullif(current_setting('app.user_id', true), '')::uuid)
    with check (user_id = nullif(current_setting('app.user_id', true), '')::uuid);
grant select, insert, update, delete on analysis_items to howsure_api;
