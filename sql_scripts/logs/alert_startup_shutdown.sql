-- Alert log: startup, shutdown, mount/open, and checkpoint timeline.
select
  to_char(originating_timestamp, 'YYYY-MM-DD HH24:MI:SS') as event_time,
  container_name,
  nvl(module_id, '-') as module_id,
  substr(message_text, 1, 240) as message_text
from v$diag_alert_ext
where regexp_like(
  message_text,
  'starting oracle instance|alter database open|completed: alter database open|shutdown|startup|mounted|opened|checkpoint not complete|advanced to log sequence',
  'i'
)
order by originating_timestamp desc
fetch first 120 rows only;
