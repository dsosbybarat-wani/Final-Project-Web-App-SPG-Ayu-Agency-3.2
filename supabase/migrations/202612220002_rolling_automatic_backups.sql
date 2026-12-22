-- Automatic snapshots reuse one row; manual checkpoints keep their own rows.

create table if not exists public.app_backups (
    id bigint generated always as identity primary key,
    created_at timestamptz not null default now(),
    data jsonb not null
);

alter table public.app_backups
    add column if not exists backup_key text;

alter table public.app_backups enable row level security;

create unique index if not exists app_backups_backup_key_uidx
    on public.app_backups (backup_key);

create table if not exists public.app_event_backups (
    id bigint generated always as identity primary key,
    created_at timestamptz not null default now(),
    data jsonb not null
);

alter table public.app_event_backups
    add column if not exists backup_key text;

alter table public.app_event_backups enable row level security;

create unique index if not exists app_event_backups_backup_key_uidx
    on public.app_event_backups (backup_key);
