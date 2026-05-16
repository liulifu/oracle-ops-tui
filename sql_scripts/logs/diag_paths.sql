-- Diagnostic and OS log locations/checklist for Oracle troubleshooting.
select name, value
from v$diag_info
union all
select 'Docker logs command', 'docker logs --tail 200 oraops-oracle' from dual
union all
select 'Docker shell', 'docker exec -it oraops-oracle bash' from dual
union all
select 'Linux system logs', '/var/log/messages, /var/log/syslog, journalctl -xe, dmesg -T' from dual
union all
select 'macOS system logs', 'log show --last 1h --predicate ''eventMessage contains "oracle"''' from dual
union all
select 'Windows system logs', 'Event Viewer: Windows Logs -> System/Application' from dual
order by name;
