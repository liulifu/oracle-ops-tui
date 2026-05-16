-- Trace files changed most recently.
select
  substr(adr_home, 1, 70) as adr_home,
  trace_filename,
  to_char(change_time, 'YYYY-MM-DD HH24:MI:SS') as change_time,
  to_char(modify_time, 'YYYY-MM-DD HH24:MI:SS') as modify_time
from v$diag_trace_file
order by modify_time desc
fetch first 100 rows only;
