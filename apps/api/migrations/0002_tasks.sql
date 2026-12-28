-- Core tasks. The rules at the top of 0001_account.sql apply here too.

alter table tasks
    add column parent_id uuid,
    add column notes text,
    -- A due date alone is a plain date. With a time it is one moment, and due_date stays empty.
    add column due_date date,
    add column due_at timestamptz,
    add column estimate_minutes integer check (estimate_minutes > 0),
    add column priority smallint check (priority between 1 and 4),
    add column category text,
    add column status text not null default 'todo' check (status in ('todo', 'doing', 'done', 'dropped')),
    add column pinned boolean not null default false,
    -- When the Task last became done or dropped.
    add column finished_at timestamptz,
    add check (due_date is null or due_at is null),
    add check (parent_id <> id),
    add unique (user_id, id);
alter table tasks
    add foreign key (user_id, parent_id) references tasks (user_id, id) on delete cascade;
create index on tasks (user_id, parent_id);

-- The Task task_id is blocked by the Task blocker_id. The API keeps these links free of cycles.
create table task_blockers (
    user_id uuid not null,
    task_id uuid not null,
    blocker_id uuid not null,
    created_at timestamptz not null default now(),
    primary key (user_id, task_id, blocker_id),
    foreign key (user_id, task_id) references tasks (user_id, id) on delete cascade,
    foreign key (user_id, blocker_id) references tasks (user_id, id) on delete cascade,
    check (task_id <> blocker_id)
);
create index on task_blockers (user_id, blocker_id);

alter table task_blockers enable row level security;
alter table task_blockers force row level security;
create policy owner_only on task_blockers for all
    using (user_id = nullif(current_setting('app.user_id', true), '')::uuid)
    with check (user_id = nullif(current_setting('app.user_id', true), '')::uuid);
grant select, insert, delete on task_blockers to howsure_api;
