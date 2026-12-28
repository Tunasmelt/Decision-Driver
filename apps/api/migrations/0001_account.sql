-- Account and access. Runs as the owner, after Neon has made its neon_auth tables and the role howsure_api exists.
--
-- Rules for every table that holds user data, here and in later migrations:
--   it has user_id uuid and created_at, because export and account deletion find their tables by user_id
--   it has row-level security, enabled and forced
--   nothing references neon_auth, which Neon manages
--   a reference to another user table includes user_id, so a row can't point at another user's row

grant usage on schema public to howsure_api;

create table profiles (
    user_id uuid primary key,
    created_at timestamptz not null default now(),
    name text not null,
    time_zone text,
    language text not null default 'en' check (language in ('en')),
    week_start_day text not null default 'monday' check (week_start_day in (
        'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'
    )),
    work_start time not null default '09:00',
    work_end time not null default '17:00',
    check (work_end > work_start)
);

create table tasks (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    title text not null
);
create index on tasks (user_id);

create table daily_plans (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    plan_date date not null
);
create index on daily_plans (user_id);

create table decisions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    objective text not null,
    unique (user_id, id)
);

create table options (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    decision_id uuid not null,
    name text not null,
    unique (user_id, id),
    foreign key (user_id, decision_id) references decisions (user_id, id) on delete cascade
);
create index on options (user_id, decision_id);

create table criteria (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    decision_id uuid not null,
    name text not null,
    weight smallint not null check (weight between 1 and 5),
    unique (user_id, id),
    foreign key (user_id, decision_id) references decisions (user_id, id) on delete cascade
);
create index on criteria (user_id, decision_id);

create table scores (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    option_id uuid not null,
    criterion_id uuid not null,
    score smallint not null check (score between 1 and 5),
    foreign key (user_id, option_id) references options (user_id, id) on delete cascade,
    foreign key (user_id, criterion_id) references criteria (user_id, id) on delete cascade
);
create index on scores (user_id, option_id);
create index on scores (user_id, criterion_id);

create table check_ins (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    created_at timestamptz not null default now(),
    decision_id uuid not null,
    due_on date not null,
    foreign key (user_id, decision_id) references decisions (user_id, id) on delete cascade
);
create index on check_ins (user_id, decision_id);

create table google_connections (
    user_id uuid primary key,
    created_at timestamptz not null default now(),
    refresh_token_encrypted bytea not null
);

do $$
declare
    user_table text;
begin
    foreach user_table in array array[
        'profiles', 'tasks', 'daily_plans', 'decisions', 'options', 'criteria', 'scores', 'check_ins',
        'google_connections'
    ] loop
        execute format('alter table %I enable row level security', user_table);
        execute format('alter table %I force row level security', user_table);
        execute format(
            'create policy owner_only on %I for all'
            ' using (user_id = nullif(current_setting(''app.user_id'', true), '''')::uuid)'
            ' with check (user_id = nullif(current_setting(''app.user_id'', true), '''')::uuid)',
            user_table
        );
    end loop;
end $$;

grant select, insert, update, delete
    on profiles, tasks, daily_plans, decisions, options, criteria, scores, check_ins to howsure_api;
grant select, delete on google_connections to howsure_api;

-- Tokens of deleted accounts, still to be revoked at Google. No user_id, so a row can outlive the account.
create table google_revocations (
    id uuid primary key default gen_random_uuid(),
    created_at timestamptz not null default now(),
    refresh_token_encrypted bytea not null
);
-- "for update skip locked" needs the update right on some column. Nothing changes a queued token.
grant select, insert, delete, update (created_at) on google_revocations to howsure_api;

-- Append-only for the API. user_ref is a keyed hash, so the log keeps no user id after an account is deleted.
create table audit_log (
    id uuid primary key default gen_random_uuid(),
    at timestamptz not null default now(),
    event text not null check (event in ('sign_in', 'export', 'deletion_requested')),
    user_ref text not null
);
grant insert on audit_log to howsure_api;

-- The API's only way into neon_auth. Each function acts on the user in app.user_id and on nobody else.

create function is_active_sign_in_session(wanted uuid) returns boolean
language sql stable security definer set search_path = ''
as $$
    select exists (
        select from neon_auth."session" s
        where s.id = wanted
            and s."userId" = nullif(current_setting('app.user_id', true), '')::uuid
            and s."expiresAt" > now()
    )
$$;

create function list_sign_in_sessions() returns table (id uuid, device text, signed_in_at timestamptz)
language sql stable security definer set search_path = ''
as $$
    select s.id, s."userAgent", s."createdAt"
    from neon_auth."session" s
    where s."userId" = nullif(current_setting('app.user_id', true), '')::uuid
        and s."expiresAt" > now()
    order by s."createdAt" desc
$$;

create function delete_sign_in_sessions() returns void
language sql security definer set search_path = ''
as $$
    delete from neon_auth."session" s
    where s."userId" = nullif(current_setting('app.user_id', true), '')::uuid
$$;

-- Locks the account against deletion until the transaction ends. Signing in elsewhere is not held up.
create function lock_sign_in_account() returns table (name text, email text)
language sql security definer set search_path = ''
as $$
    select u.name, u.email
    from neon_auth."user" u
    where u.id = nullif(current_setting('app.user_id', true), '')::uuid
    for no key update
$$;

create function delete_sign_in_account() returns void
language sql security definer set search_path = ''
as $$
    -- Password-reset rows and the like name the user only in their value.
    delete from neon_auth.verification v
    where v.value = (nullif(current_setting('app.user_id', true), '')::uuid)::text;
    delete from neon_auth."session" s
    where s."userId" = nullif(current_setting('app.user_id', true), '')::uuid;
    delete from neon_auth.account a
    where a."userId" = nullif(current_setting('app.user_id', true), '')::uuid;
    delete from neon_auth."user" u
    where u.id = nullif(current_setting('app.user_id', true), '')::uuid;
$$;

revoke execute on function
    is_active_sign_in_session(uuid), list_sign_in_sessions(), delete_sign_in_sessions(),
    lock_sign_in_account(), delete_sign_in_account()
    from public;
grant execute on function
    is_active_sign_in_session(uuid), list_sign_in_sessions(), delete_sign_in_sessions(),
    lock_sign_in_account(), delete_sign_in_account()
    to howsure_api;
