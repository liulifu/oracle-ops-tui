-- Alert log: recent messages from the last 24 hours.
select
  to_char(originating_timestamp, 'YYYY-MM-DD HH24:MI:SS') as event_time,
  container_name,
  message_level,
  case
    when message_level <= 1 then 'CRITICAL'
    when message_level <= 2 then 'SEVERE'
    when message_level <= 8 then 'IMPORTANT'
    when message_level <= 16 then 'NORMAL'
    else 'TRACE'
  end as level_name,
  nvl(problem_key, '-') as problem_key,
  substr(message_text, 1, 220) as message_text
from v$diag_alert_ext
where originating_timestamp >= systimestamp - interval '24' hour
order by originating_timestamp desc
fetch first 100 rows only;
