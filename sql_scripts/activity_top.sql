-- Show active and waiting Oracle sessions, useful as a first troubleshooting script.
select
  s.sid,
  s.serial#,
  nvl(s.username, '-') as username,
  s.status,
  nvl(s.wait_class, '-') as wait_class,
  nvl(s.event, '-') as event,
  round(s.last_call_et / 60, 1) as last_call_min,
  substr(replace(replace(q.sql_text, chr(10), ' '), chr(13), ' '), 1, 180) as sql_text
from v$session s
left join v$sql q on q.sql_id = s.sql_id and q.child_number = s.sql_child_number
where s.type = 'USER'
  and (s.status = 'ACTIVE' or nvl(s.wait_class, 'Idle') <> 'Idle')
order by s.status, s.last_call_et desc
fetch first 50 rows only;
