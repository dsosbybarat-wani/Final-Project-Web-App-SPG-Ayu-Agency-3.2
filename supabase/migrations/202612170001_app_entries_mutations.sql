-- Apply after creating public.app_entries using the README setup instructions.
alter table public.app_entries
    add column if not exists operation text not null default 'insert',
    add column if not exists record_id text,
    add column if not exists previous_data jsonb;

do $$
begin
    if not exists (
        select 1
        from pg_constraint
        where conname = 'app_entries_operation_check'
          and conrelid = 'public.app_entries'::regclass
    ) then
        alter table public.app_entries
            add constraint app_entries_operation_check
            check (operation in ('insert', 'update', 'delete'));
    end if;
end
$$;

create index if not exists app_entries_replay_order_idx
    on public.app_entries (created_at, id);

create index if not exists app_entries_record_lookup_idx
    on public.app_entries (entry_type, record_id);
