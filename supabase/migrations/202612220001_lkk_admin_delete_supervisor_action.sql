create or replace function public.lkk_admin_delete_supervisor_action_atomic(
    p_report_id uuid
)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $function$
declare
    report_row public.lkk_validation_reports%rowtype;
    deleted_history integer := 0;
    deleted_reviews integer := 0;
    deleted_reports integer := 0;
    deleted_points integer := 0;
begin
    if p_report_id is null then
        raise exception 'Report id is required';
    end if;

    select *
    into report_row
    from public.lkk_validation_reports
    where id = p_report_id
    for update;

    if not found then
        return jsonb_build_object('deleted', false, 'already_deleted', true);
    end if;

    if exists (
        select 1
        from public.lkk_coordinate_history target
        join public.lkk_coordinate_history newer
          on newer.lkk_id = target.lkk_id
         and newer.application_status = 'APPLIED'
         and newer.report_id is distinct from report_row.id
         and (coalesce(newer.applied_at, newer.changed_at), newer.id)
             > (coalesce(target.applied_at, target.changed_at), target.id)
        where target.report_id = report_row.id
          and target.application_status = 'APPLIED'
    ) then
        raise exception 'A newer applied correction exists for this LKK';
    end if;

    delete from public.lkk_coordinate_history
    where report_id = report_row.id;
    get diagnostics deleted_history = row_count;

    delete from public.lkk_validation_reviews
    where report_id = report_row.id;
    get diagnostics deleted_reviews = row_count;

    delete from public.lkk_validation_reports
    where id = report_row.id;
    get diagnostics deleted_reports = row_count;

    if report_row.operational_point_id is not null then
        delete from public.lkk_operational_points point_row
        where point_row.id = report_row.operational_point_id
          and not exists (
              select 1
              from public.lkk_validation_reports remaining_report
              where remaining_report.operational_point_id = point_row.id
          );
        get diagnostics deleted_points = row_count;
    end if;

    return jsonb_build_object(
        'deleted', deleted_reports = 1,
        'report_id', report_row.id,
        'deleted_coordinate_history', deleted_history,
        'deleted_reviews', deleted_reviews,
        'deleted_operational_points', deleted_points
    );
end;
$function$;

revoke all on function public.lkk_admin_delete_supervisor_action_atomic(uuid)
    from public, anon, authenticated;
grant execute on function public.lkk_admin_delete_supervisor_action_atomic(uuid)
    to service_role;
