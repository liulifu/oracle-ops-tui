-- Alert log: ORA/TNS/errors/failures/incidents from the last 7 days.
select
  to_char(originating_timestamp, 'YYYY-MM-DD HH24:MI:SS') as event_time,
  container_name,
  message_level,
  nvl(problem_key, '-') as problem_key,
  nvl(module_id, '-') as module_id,
  substr(message_text, 1, 240) as message_text
from v$diag_alert_ext
where originating_timestamp >= systimestamp - interval '7' day
  and (
    problem_key is not null
    or message_level <= 16
    or regexp_like(message_text, 'ORA-|TNS-|error|fail|deadlock|incident|checkpoint not complete', 'i')
  )
order by originating_timestamp desc
fetch first 120 rows only;
