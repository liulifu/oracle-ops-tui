-- Trace file contents: recent ORA/TNS/error/deadlock/incident lines.
select
  to_char(timestamp, 'YYYY-MM-DD HH24:MI:SS') as event_time,
  container_name,
  trace_filename,
  record_level,
  substr(payload, 1, 240) as payload
from v$diag_trace_file_contents
where timestamp >= systimestamp - interval '7' day
  and regexp_like(payload, 'ORA-|TNS-|error|fail|deadlock|incident|exception', 'i')
order by timestamp desc
fetch first 120 rows only;
