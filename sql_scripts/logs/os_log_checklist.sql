-- OS and container log checklist for Oracle incident troubleshooting.
select 'Docker' as platform, 'container logs' as target, 'docker logs --tail 200 oraops-oracle' as command_or_path, 'first check when using local Docker' as note from dual
union all
select 'Docker', 'interactive shell', 'docker exec -it oraops-oracle bash', 'inspect alert/trace/listener files directly' from dual
union all
select 'Linux', 'system journal', 'journalctl -xe --since "1 hour ago"', 'kernel, service, storage, OOM, crash context' from dual
union all
select 'Linux', 'kernel ring buffer', 'dmesg -T, then inspect last 200 lines', 'OOM killer, IO reset, filesystem, hardware messages' from dual
union all
select 'Linux', 'syslog/messages', '/var/log/messages or /var/log/syslog', 'distribution-dependent system log path' from dual
union all
select 'Linux', 'audit log', '/var/log/audit/audit.log', 'permission, SELinux, user/session activity' from dual
union all
select 'macOS', 'unified log', 'log show --last 1h --predicate ''eventMessage contains "oracle"''', 'local dev host process messages' from dual
union all
select 'Windows', 'Event Viewer', 'Windows Logs -> System', 'disk, service, driver, crash, reboot events' from dual
union all
select 'Windows', 'Event Viewer', 'Windows Logs -> Application', 'application and Oracle client/service messages' from dual
union all
select 'Windows', 'PowerShell', 'Get-EventLog -LogName System -Newest 100', 'quick terminal check for recent system events' from dual
order by platform, target;
