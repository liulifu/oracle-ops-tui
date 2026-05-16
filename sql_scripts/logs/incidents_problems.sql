-- ADR incidents and problems summary.
select *
from (
  select
    'PROBLEM' as record_type,
    problem_id as record_id,
    problem_key as detail,
    '-' as status,
    to_char(firstinc_time, 'YYYY-MM-DD HH24:MI:SS') as first_time,
    to_char(lastinc_time, 'YYYY-MM-DD HH24:MI:SS') as last_time
  from v$diag_problem
  union all
  select
    'INCIDENT' as record_type,
    incident_id as record_id,
    'ORA-' || error_number || ' ' || nvl(signalling_component, '-') as detail,
    to_char(status) as status,
    to_char(create_time, 'YYYY-MM-DD HH24:MI:SS') as first_time,
    to_char(nvl(close_time, create_time), 'YYYY-MM-DD HH24:MI:SS') as last_time
  from v$diag_incident
)
order by last_time desc
fetch first 100 rows only;
