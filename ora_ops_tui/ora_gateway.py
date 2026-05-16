from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any


DEFAULT_CONTAINER = "oraops-oracle"
DEFAULT_SERVICE = "FREEPDB1"
CONFIG_PATH = Path(os.environ.get("ORA_TUI_CONFIG", "config/ora_connections.json"))
DEFAULT_SCRIPT_DIR = Path(os.environ.get("ORA_TUI_SQL_SCRIPTS", "sql_scripts"))
ACTIVE_CONNECTION_ID: str | None = None


@dataclass
class TablespaceStat:
    name: str
    used_mb: int
    free_mb: int
    used_pct: str
    status: str


@dataclass
class Activity:
    sid: int
    serial: int
    user: str
    program: str
    status: str
    wait: str
    sql: str


@dataclass
class LockStat:
    lock_type: str
    mode: str
    blocked: str
    count: int


@dataclass
class RmanJob:
    input_type: str
    status: str
    start_time: str
    end_time: str
    input_size: str
    output_size: str
    duration: str


@dataclass
class Metric:
    label: str
    value: int


@dataclass
class Snapshot:
    target: str
    server_version: str
    container_name: str
    instance_name: str
    collected_at: str
    tablespaces: list[TablespaceStat]
    activity: list[Activity]
    locks: list[LockStat]
    rman_jobs: list[RmanJob]
    metrics: list[Metric]
    logs: list[str]


@dataclass
class Probe:
    key: str
    title: str
    sql: str


@dataclass
class HealthItem:
    item: str
    current: str
    reference: str
    status: str
    meaning: str


def connection_profiles() -> list[dict[str, Any]]:
    active_id = _active_connection_id()
    return [
        {
            "value": str(profile.get("id", "")),
            "label": str(profile.get("label") or profile.get("id", "")),
            "description": _connection_description(profile),
            "active": str(profile.get("id", "")) == active_id,
        }
        for profile in _load_connection_profiles()
    ]


def set_connection(connection_id: str) -> dict[str, Any]:
    global ACTIVE_CONNECTION_ID
    profiles = _load_connection_profiles()
    matched = next((profile for profile in profiles if str(profile.get("id", "")) == connection_id), None)
    if matched is None:
        raise ValueError(f"unknown connection: {connection_id}")
    _scalar(matched, "select 1 from dual")
    ACTIVE_CONNECTION_ID = connection_id
    return {
        "value": str(matched.get("id", "")),
        "label": str(matched.get("label") or matched.get("id", "")),
        "description": _connection_description(matched),
    }


def script_choices() -> list[dict[str, str]]:
    root = _scripts_dir().resolve()
    if not root.exists():
        return []
    scripts = []
    for path in sorted(root.rglob("*.sql")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        scripts.append({
            "value": relative,
            "label": relative,
            "description": _script_description(path),
        })
    return scripts


def run_script(script_id: str) -> dict[str, str]:
    path = _safe_script_path(script_id)
    sql = path.read_text(encoding="utf-8").strip()
    if not sql:
        raise ValueError(f"empty script: {script_id}")
    result = run_sql(sql)
    result["title"] = f"Script: {path.name}"
    result["sql"] = script_id
    return result


def load_snapshot(container: str | None = None) -> Snapshot:
    target = _target(container)
    return Snapshot(
        target=_target_name(target),
        server_version=_scalar(target, "select banner from v$version where rownum = 1"),
        container_name=_scalar(target, "select sys_context('USERENV', 'CON_NAME') from dual"),
        instance_name=_scalar(target, "select instance_name from v$instance"),
        collected_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        tablespaces=_tablespaces(target),
        activity=_activity(target),
        locks=_locks(target),
        rman_jobs=_rman_jobs(target),
        metrics=_metrics(target),
        logs=_logs(target),
    )


def request_checkpoint(container: str | None = None) -> str:
    target = _target(container)
    _execute(target, "alter system checkpoint")
    return f"checkpoint requested on {_target_name(target)}"


PROBES: dict[str, Probe] = {
    "a": Probe(
        "a",
        "Active sessions",
        """
        select s.sid,
               s.serial#,
               nvl(s.username, '-') as username,
               s.status,
               nvl(s.wait_class, '-') as wait_class,
               nvl(s.event, '-') as event,
               round(s.last_call_et / 60, 1) as last_call_min,
               substr(replace(replace(q.sql_text, chr(10), ' '), chr(13), ' '), 1, 120) as sql_text
        from v$session s
        left join v$sql q on q.sql_id = s.sql_id and q.child_number = s.sql_child_number
        where s.type = 'USER'
          and (s.status = 'ACTIVE' or nvl(s.wait_class, 'Idle') <> 'Idle')
        order by s.status, s.last_call_et desc
        fetch first 30 rows only
        """,
    ),
    "b": Probe(
        "b",
        "Blocking sessions",
        """
        select blocked.sid as blocked_sid,
               blocked.serial# as blocked_serial,
               blocked.username as blocked_user,
               blocked.event as blocked_event,
               blocker.sid as blocker_sid,
               blocker.serial# as blocker_serial,
               blocker.username as blocker_user,
               blocker.status as blocker_status,
               substr(replace(replace(q.sql_text, chr(10), ' '), chr(13), ' '), 1, 100) as blocker_sql
        from v$session blocked
        join v$session blocker on blocker.sid = blocked.blocking_session
        left join v$sql q on q.sql_id = blocker.sql_id and q.child_number = blocker.sql_child_number
        where blocked.blocking_session is not null
        order by blocked.sid
        """,
    ),
    "w": Probe(
        "w",
        "Wait events",
        """
        select nvl(wait_class, '-') as wait_class,
               nvl(event, '-') as event,
               count(*) as sessions
        from v$session
        where type = 'USER'
        group by wait_class, event
        order by sessions desc, wait_class, event
        fetch first 30 rows only
        """,
    ),
    "l": Probe(
        "l",
        "Locks",
        """
        select type as lock_type,
               decode(lmode, 0, 'none', 1, 'null', 2, 'row-S', 3, 'row-X', 4, 'share', 5, 'S/Row-X', 6, 'exclusive', to_char(lmode)) as held_mode,
               decode(request, 0, 'none', 1, 'null', 2, 'row-S', 3, 'row-X', 4, 'share', 5, 'S/Row-X', 6, 'exclusive', to_char(request)) as requested_mode,
               count(*) as locks
        from v$lock
        group by type, lmode, request
        order by locks desc, type
        fetch first 30 rows only
        """,
    ),
    "s": Probe(
        "s",
        "Tablespace usage",
        """
        with df as (
          select tablespace_name, sum(bytes) bytes
          from dba_data_files
          group by tablespace_name
        ),
        fs as (
          select tablespace_name, sum(bytes) free_bytes
          from dba_free_space
          group by tablespace_name
        )
        select df.tablespace_name,
               round(df.bytes / 1024 / 1024) as total_mb,
               round((df.bytes - nvl(fs.free_bytes, 0)) / 1024 / 1024) as used_mb,
               round(nvl(fs.free_bytes, 0) / 1024 / 1024) as free_mb,
               round((df.bytes - nvl(fs.free_bytes, 0)) / greatest(df.bytes, 1) * 100, 1) as used_pct
        from df
        left join fs on fs.tablespace_name = df.tablespace_name
        order by used_pct desc, df.tablespace_name
        """,
    ),
    "u": Probe(
        "u",
        "User accounts",
        """
        select username,
               account_status,
               default_tablespace,
               temporary_tablespace,
               created,
               profile
        from dba_users
        where oracle_maintained = 'N'
        order by username
        """,
    ),
    "r": Probe(
        "r",
        "Role grants",
        """
        select grantee, granted_role, admin_option, default_role
        from dba_role_privs
        where grantee in (select username from dba_users where oracle_maintained = 'N')
        order by grantee, granted_role
        fetch first 80 rows only
        """,
    ),
    "p": Probe(
        "p",
        "Instance parameters",
        """
        select name, value, isdefault, issys_modifiable
        from v$parameter
        where name in ('processes', 'sessions', 'sga_target', 'pga_aggregate_target', 'open_cursors', 'undo_retention')
        order by name
        """,
    ),
    "q": Probe(
        "q",
        "Top SQL",
        """
        select sql_id,
               executions,
               round(elapsed_time / 1000000, 2) as elapsed_s,
               round(cpu_time / 1000000, 2) as cpu_s,
               buffer_gets,
               disk_reads,
               substr(replace(replace(sql_text, chr(10), ' '), chr(13), ' '), 1, 120) as sql_text
        from v$sql
        where sql_text is not null
        order by buffer_gets desc
        fetch first 20 rows only
        """,
    ),
}


def probe_menu() -> list[dict[str, str]]:
    return [{"key": probe.key, "title": probe.title} for probe in PROBES.values()]


def principal_choices(kind: str = "users", container: str | None = None) -> list[dict[str, str]]:
    target = _target(container)
    if kind == "roles":
        sql = """
            select role, 'role', authentication_type
            from dba_roles
            where oracle_maintained = 'N'
            order by role
        """
    else:
        sql = """
            select username, account_status, default_tablespace
            from dba_users
            where oracle_maintained = 'N'
            order by username
        """
    return [
        {"value": row[0], "label": row[0], "description": "  ".join(cell for cell in row[1:] if cell)}
        for row in _rows(target, sql)
        if row
    ]


def resource_health(container: str | None = None) -> dict[str, str]:
    target = _target(container)
    items: list[HealthItem] = []
    try:
        items.extend(_host_health(target))
    except Exception as exc:
        items.append(HealthItem("Host resources", "unavailable", "docker stats/df readable", "INFO", str(exc)))
    try:
        items.extend(_oracle_health(target))
    except Exception as exc:
        items.append(HealthItem("Oracle stats", "unavailable", "dynamic views readable", "INFO", str(exc)))
    return {
        "title": "Resource health",
        "sql": f"{_target_name(target)} + v$session + dba_data_files + dba_free_space",
        "output": _render_health_items(items),
    }


def run_probe(key: str, container: str | None = None) -> dict[str, str]:
    target = _target(container)
    probe = PROBES.get(key)
    if probe is None:
        raise ValueError(f"unknown probe: {key}")
    started = perf_counter()
    output = _query_table(target, probe.sql)
    return {"title": probe.title, "sql": " ".join(probe.sql.split()), "output": _with_elapsed(output, started)}


def run_sql(sql: str, container: str | None = None) -> dict[str, str]:
    target = _target(container)
    statement = sql.strip()
    if not statement:
        raise ValueError("empty SQL")
    started = perf_counter()
    if _is_sqlplus_command(statement):
        return {"title": "SQL*Plus", "sql": statement, "output": _with_elapsed(_execute(target, statement), started)}
    return {"title": "SQL", "sql": statement, "output": _with_elapsed(_query_table(target, statement), started)}


def _target(container: str | None = None) -> Any:
    if container:
        return _docker_profile(container)
    profiles = _load_connection_profiles()
    selected_id = _active_connection_id()
    selected = next((profile for profile in profiles if str(profile.get("id", "")) == selected_id), None)
    return selected or profiles[0]


def _active_connection_id() -> str:
    if ACTIVE_CONNECTION_ID:
        return ACTIVE_CONNECTION_ID
    configured = _config().get("default")
    profiles = _load_connection_profiles()
    if configured and any(str(profile.get("id", "")) == str(configured) for profile in profiles):
        return str(configured)
    return str(profiles[0].get("id", "local-oracle"))


def _load_connection_profiles() -> list[dict[str, Any]]:
    config = _config()
    profiles = config.get("connections")
    if isinstance(profiles, list) and profiles:
        return [_normalize_profile(profile) for profile in profiles if isinstance(profile, dict)]
    return [_docker_profile(os.environ.get("ORA_TUI_CONTAINER", DEFAULT_CONTAINER))]


def _config() -> dict[str, Any]:
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


def _normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(profile)
    normalized.setdefault("id", str(normalized.get("label") or "oracle"))
    normalized.setdefault("label", str(normalized["id"]))
    normalized.setdefault("mode", "docker" if normalized.get("container") else "oracle")
    normalized.setdefault("service", DEFAULT_SERVICE)
    normalized.setdefault("user", "system")
    normalized.setdefault("port", 1521)
    if normalized.get("mode") == "docker":
        normalized.setdefault("container", DEFAULT_CONTAINER)
        normalized.setdefault("host", "localhost")
    else:
        normalized.setdefault("host", "127.0.0.1")
    return normalized


def _docker_profile(container: str) -> dict[str, Any]:
    return {
        "id": "local-oracle",
        "label": "Local Oracle Free",
        "mode": "docker",
        "container": container,
        "host": "localhost",
        "port": 1521,
        "service": DEFAULT_SERVICE,
        "user": "system",
        "password_env": "ORA_TUI_PASSWORD",
    }


def _connection_description(profile: dict[str, Any]) -> str:
    service = profile.get("service", DEFAULT_SERVICE)
    user = profile.get("user", "system")
    if profile.get("mode") == "docker":
        return f"docker exec -i {profile.get('container')} sqlplus -s {user}@//localhost:1521/{service}"
    return f"{profile.get('host')}:{profile.get('port', 1521)}/{service} user={user}"


def _target_name(target: Any) -> str:
    label = str(target.get("label") or target.get("id") or "oracle")
    return f"{label} [{target.get('mode', 'oracle')}]"


def _docker_container(target: Any) -> str | None:
    if target.get("mode") == "docker":
        return str(target.get("container") or DEFAULT_CONTAINER)
    return None


def _logs(target: Any) -> list[str]:
    container = _docker_container(target)
    if container is None:
        return ["remote connection: Oracle alert logs are not available through SQL*Plus"]
    return _docker(["logs", "--tail", "10", container]).splitlines()[-10:]


def _scripts_dir() -> Path:
    configured = _config().get("scripts_dir")
    return Path(str(configured)) if configured else DEFAULT_SCRIPT_DIR


def _safe_script_path(script_id: str) -> Path:
    root = _scripts_dir().resolve()
    path = (root / script_id).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != ".sql":
        raise ValueError(f"invalid script path: {script_id}")
    if not path.exists() or not path.is_file():
        raise ValueError(f"script not found: {script_id}")
    return path


def _script_description(path: Path) -> str:
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("--"):
                return stripped.lstrip("-").strip()[:160]
            if stripped:
                return f"{path.stat().st_size} bytes"
    except UnicodeDecodeError:
        return "SQL script; not UTF-8 readable"
    return "empty SQL script"


def _tablespaces(target: Any) -> list[TablespaceStat]:
    sql = """
        with df as (
          select tablespace_name, sum(bytes) bytes
          from dba_data_files
          group by tablespace_name
        ),
        fs as (
          select tablespace_name, sum(bytes) free_bytes
          from dba_free_space
          group by tablespace_name
        )
        select df.tablespace_name,
               round((df.bytes - nvl(fs.free_bytes, 0)) / 1024 / 1024) as used_mb,
               round(nvl(fs.free_bytes, 0) / 1024 / 1024) as free_mb,
               round((df.bytes - nvl(fs.free_bytes, 0)) / greatest(df.bytes, 1) * 100, 1) as used_pct
        from df
        left join fs on fs.tablespace_name = df.tablespace_name
        order by used_pct desc, df.tablespace_name
    """
    rows = []
    for row in _rows(target, sql):
        if len(row) < 4:
            continue
        used_pct = _float(row[3])
        status = "OK"
        if used_pct >= 95:
            status = "CRIT"
        elif used_pct >= 85:
            status = "WARN"
        elif used_pct >= 70:
            status = "WATCH"
        rows.append(TablespaceStat(row[0], _int(row[1]), _int(row[2]), f"{used_pct:.1f}%", status))
    return rows


def _activity(target: Any) -> list[Activity]:
    sql = """
        select s.sid,
               s.serial#,
               nvl(s.username, '-'),
               substr(nvl(s.program, '-'), 1, 34),
               s.status,
               nvl(s.event, '-'),
               substr(replace(replace(q.sql_text, chr(10), ' '), chr(13), ' '), 1, 90)
        from v$session s
        left join v$sql q on q.sql_id = s.sql_id and q.child_number = s.sql_child_number
        where s.type = 'USER'
        order by case when s.status = 'ACTIVE' then 0 else 1 end, s.sid
        fetch first 12 rows only
    """
    rows = []
    for row in _rows(target, sql):
        if len(row) < 7:
            continue
        rows.append(Activity(_int(row[0]), _int(row[1]), row[2], row[3], row[4], row[5], row[6]))
    return rows


def _locks(target: Any) -> list[LockStat]:
    sql = """
        select type,
               decode(lmode, 0, 'none', 1, 'null', 2, 'row-S', 3, 'row-X', 4, 'share', 5, 'S/Row-X', 6, 'exclusive', to_char(lmode)),
               case when request > 0 then 'YES' else 'NO' end,
               count(*)
        from v$lock
        group by type, lmode, case when request > 0 then 'YES' else 'NO' end
        order by count(*) desc, type
        fetch first 8 rows only
    """
    rows = []
    for row in _rows(target, sql):
        if len(row) < 4:
            continue
        rows.append(LockStat(row[0], row[1], row[2], _int(row[3])))
    return rows


def _rman_jobs(target: Any) -> list[RmanJob]:
    sql = """
        select input_type,
               status,
               to_char(start_time, 'YYYY-MM-DD HH24:MI:SS'),
               to_char(end_time, 'YYYY-MM-DD HH24:MI:SS'),
               nvl(input_bytes_display, '-'),
               nvl(output_bytes_display, '-'),
               nvl(time_taken_display, '-')
        from v$rman_backup_job_details
        order by start_time desc nulls last
        fetch first 8 rows only
    """
    rows = []
    for row in _rows(target, sql):
        if len(row) < 7:
            continue
        rows.append(RmanJob(row[0], row[1], row[2], row[3], row[4], row[5], row[6]))
    return rows


def _metrics(target: Any) -> list[Metric]:
    sql = """
        with tsp as (
          select max(round((df.bytes - nvl(fs.free_bytes, 0)) / greatest(df.bytes, 1) * 100)) max_pct,
                 round(sum(df.bytes) / 1024 / 1024) data_mb
          from (select tablespace_name, sum(bytes) bytes from dba_data_files group by tablespace_name) df
          left join (select tablespace_name, sum(bytes) free_bytes from dba_free_space group by tablespace_name) fs
            on fs.tablespace_name = df.tablespace_name
        )
        select 'sessions', count(*) from v$session where type = 'USER'
        union all
        select 'active', count(*) from v$session where type = 'USER' and status = 'ACTIVE'
        union all
        select 'waiting', count(*) from v$session where type = 'USER' and nvl(wait_class, 'Idle') <> 'Idle'
        union all
        select 'blocked', count(*) from v$session where blocking_session is not null
        union all
        select 'locks', count(*) from v$lock
        union all
        select 'tbs_pct', nvl(max_pct, 0) from tsp
        union all
        select 'data_mb', nvl(data_mb, 0) from tsp
        union all
        select 'rman_24h', count(*) from v$rman_backup_job_details where start_time >= sysdate - 1
        union all
        select 'rman_fail_7d', count(*) from v$rman_backup_job_details where start_time >= sysdate - 7 and status not like 'COMPLETED%'
    """
    rows = []
    for row in _rows(target, sql):
        if len(row) < 2:
            continue
        rows.append(Metric(row[0], _int(row[1])))
    return rows


def _host_health(target: Any) -> list[HealthItem]:
    items: list[HealthItem] = []
    docker_container = _docker_container(target)
    if docker_container is None:
        items.append(HealthItem(
            "Host resources",
            "remote connection",
            "server OS metrics require agent/ssh/exporter",
            "INFO",
            "generic remote SQL*Plus cannot read CPU, memory, or filesystem pressure directly",
        ))
        return items
    stats = _docker_output([
        "stats",
        "--no-stream",
        "--format",
        "{{.CPUPerc}}|{{.MemUsage}}|{{.MemPerc}}|{{.BlockIO}}",
        docker_container,
    ]).strip()
    if stats:
        row = stats.splitlines()[0].split("|")
        if len(row) >= 4:
            cpu_pct = _percent(row[0])
            mem_pct = _percent(row[2])
            items.append(_health("CPU", row[0], "<70 OK, 70-85 WATCH, >85 HOT", cpu_pct, [(85, "CRIT"), (70, "WARN")], "container CPU pressure"))
            items.append(_health("Memory", f"{row[1]} ({row[2]})", "<70 OK, 70-85 WATCH, >85 HOT", mem_pct, [(85, "CRIT"), (70, "WARN")], "memory headroom for SGA, PGA, and OS cache"))
            items.append(HealthItem("Block IO", row[3], "observe trend", "INFO", "large IO volume suggests scan, checkpoint, or log pressure"))
    return items


def _oracle_health(target: Any) -> list[HealthItem]:
    items: list[HealthItem] = []
    rows = _rows(target, """
        select
          (select count(*) from v$session where type = 'USER'),
          (select count(*) from v$session where type = 'USER' and status = 'ACTIVE'),
          (select count(*) from v$session where type = 'USER' and nvl(wait_class, 'Idle') <> 'Idle'),
          (select count(*) from v$session where blocking_session is not null),
          (select value from v$parameter where name = 'sessions')
        from dual
    """)
    if rows and len(rows[0]) >= 5:
        total = _int(rows[0][0])
        active = _int(rows[0][1])
        waiting = _int(rows[0][2])
        blocked = _int(rows[0][3])
        max_sessions = max(1, _int(rows[0][4]))
        session_pct = total / max_sessions * 100
        items.append(_health("Sessions", f"{total}/{max_sessions} ({session_pct:.1f}%), active={active}", "<70 OK, 70-85 WATCH, >85 RISK", session_pct, [(85, "CRIT"), (70, "WARN")], "Oracle session slots are finite"))
        items.append(_health("Waiting sessions", f"{waiting}/{total}, blocked={blocked}", "0 OK, >0 WATCH", waiting, [(1, "WATCH")], "non-idle waits or blocking sessions need investigation"))
    for tablespace in _tablespaces(target):
        value = _percent(tablespace.used_pct)
        items.append(_health(f"Tablespace {tablespace.name}", f"{tablespace.used_pct} used, {tablespace.free_mb} MB free", "<70 OK, 70-85 WATCH, 85-95 LOW, >95 FULL RISK", value, [(95, "CRIT"), (85, "WARN"), (70, "WATCH")], "tablespace pressure can stop object growth"))
    return items


def _scalar(target: Any, sql: str) -> str:
    rows = _rows(target, sql)
    return rows[0][0] if rows and rows[0] else ""


def _rows(target: Any, sql: str) -> list[list[str]]:
    output = _query_csv(target, sql)
    rows = list(csv.reader(io.StringIO(output)))
    cleaned = [[_clean_cell(cell) for cell in row] for row in rows if any(cell.strip() for cell in row)]
    if len(cleaned) <= 1:
        return []
    return cleaned[1:]


def _query_csv(target: Any, sql: str) -> str:
    script = "\n".join([
        "whenever sqlerror exit sql.sqlcode",
        "set markup csv on quote on",
        "set feedback off pagesize 50000 linesize 32767 trimspool on verify off echo off",
        _statement(sql),
        "exit",
        "",
    ])
    return _run_sqlplus(target, script)


def _query_table(target: Any, sql: str) -> str:
    output = _query_csv(target, sql)
    rendered = _render_csv_table(output)
    return rendered[-12000:] if rendered else output[-12000:]


def _execute(target: Any, sql: str) -> str:
    script = "\n".join([
        "whenever sqlerror exit sql.sqlcode",
        "set feedback on pagesize 50000 linesize 32767 trimspool on verify off echo off",
        _statement(sql),
        "exit",
        "",
    ])
    return _run_sqlplus(target, script)[-12000:]


def _run_sqlplus(target: Any, script: str) -> str:
    profile = _normalize_profile(target)
    command = ["sqlplus", "-s", _connect_string(profile)]
    if profile.get("mode") == "docker":
        command = ["docker", "exec", "-i", str(profile.get("container") or DEFAULT_CONTAINER), *command]
    completed = subprocess.run(
        command,
        input=script,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        env=os.environ.copy(),
    )
    if completed.returncode != 0:
        raise RuntimeError(_clean_sqlplus_output(completed.stdout) or f"sqlplus exited with code {completed.returncode}")
    return _clean_sqlplus_output(completed.stdout)


def _connect_string(profile: dict[str, Any]) -> str:
    user = str(profile.get("user", "system"))
    password = _password(profile)
    host = str(profile.get("host", "localhost"))
    port = str(profile.get("port", 1521))
    service = str(profile.get("service", DEFAULT_SERVICE))
    return f"{user}/{password}@//{host}:{port}/{service}"


def _password(profile: dict[str, Any]) -> str:
    password = str(profile.get("password") or "")
    password_env = str(profile.get("password_env") or "")
    if password_env:
        password = os.environ.get(password_env, password)
    if not password:
        password = os.environ.get("ORA_TUI_PASSWORD", "")
    return password


def _statement(sql: str) -> str:
    statement = sql.strip()
    if not statement:
        return ""
    if statement.endswith("/") or statement.endswith(";") or _is_sqlplus_command(statement):
        return statement
    return f"{statement};"


def _is_sqlplus_command(statement: str) -> bool:
    first = statement.strip().split(None, 1)[0].lower() if statement.strip() else ""
    return first in {"desc", "describe", "show", "set", "host", "spool", "prompt"}


def _with_elapsed(output: str, started: float) -> str:
    elapsed_ms = (perf_counter() - started) * 1000
    return f"{output.rstrip()}\n\nTime: {elapsed_ms:.1f} ms"


def _health(item: str, current: str, reference: str, value: float, thresholds: list[tuple[float, str]], meaning: str) -> HealthItem:
    status = "OK"
    for threshold, candidate in thresholds:
        if value >= threshold:
            status = candidate
            break
    return HealthItem(item, current, reference, status, meaning)


def _render_health_items(items: list[HealthItem]) -> str:
    rows = [["Item", "Current", "Reference", "Status", "Meaning"]]
    rows.extend([[item.item, item.current, item.reference, item.status, item.meaning] for item in items])
    return _render_text_table(rows)


def _render_text_table(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    column_count = max(len(row) for row in rows)
    for row in rows:
        row.extend([""] * (column_count - len(row)))
    widths = [
        min(52 if index == column_count - 1 else 34, max(len(row[index]) for row in rows))
        for index in range(column_count)
    ]
    rule = "+" + "+".join("-" * (width + 2) for width in widths) + "+"
    lines = [rule, _format_row(rows[0], widths), rule]
    for row in rows[1:]:
        lines.append(_format_row(row, widths))
    lines.append(rule)
    return "\n".join(lines)


def _render_csv_table(output: str) -> str:
    rows = list(csv.reader(io.StringIO(output)))
    rows = [row for row in rows if any(cell.strip() for cell in row)]
    if not rows:
        return ""
    if len(rows) == 1 and len(rows[0]) == 1:
        return rows[0][0]
    normalized = [[_clean_cell(cell) for cell in row] for row in rows]
    column_count = max(len(row) for row in normalized)
    for row in normalized:
        row.extend([""] * (column_count - len(row)))
    widths = [
        min(80, max(len(row[index]) for row in normalized))
        for index in range(column_count)
    ]
    rule = "+" + "+".join("-" * (width + 2) for width in widths) + "+"
    lines = [rule, _format_row(normalized[0], widths), rule]
    for row in normalized[1:]:
        lines.append(_format_row(row, widths))
    lines.append(rule)
    lines.append(f"{max(0, len(normalized) - 1)} row(s)")
    return "\n".join(lines)


def _format_row(row: list[str], widths: list[int]) -> str:
    return "|" + "|".join(f" {cell.ljust(width)} " for cell, width in zip(row, widths)) + "|"


def _clean_cell(value: str) -> str:
    return " ".join(value.split())


def _clean_sqlplus_output(value: str) -> str:
    lines = []
    for line in value.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.strip().startswith("SP2-0310"):
            continue
        lines.append(line.rstrip())
    return "\n".join(lines).strip()


def _docker(args: list[str]) -> str:
    return subprocess.check_output(["docker", *args], text=True, stderr=subprocess.STDOUT)


def _docker_output(args: list[str]) -> str:
    completed = subprocess.run(
        ["docker", *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return completed.stdout


def _int(value: str) -> int:
    try:
        return int(float(value))
    except ValueError:
        return 0


def _float(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return 0.0


def _percent(value: str) -> float:
    return _float(value.strip().replace("%", ""))


def _reply(request_id: Any, result: Any = None, error: str | None = None) -> None:
    payload = {"jsonrpc": "2.0", "id": request_id}
    if error is None:
        payload["result"] = result
    else:
        payload["error"] = {"message": error}
    print(json.dumps(payload, ensure_ascii=False), flush=True)


def serve() -> None:
    print(json.dumps({"jsonrpc": "2.0", "method": "gateway.ready", "params": {"container": DEFAULT_CONTAINER}}), flush=True)
    for line in sys.stdin:
        request_id = None
        try:
            request = json.loads(line)
            request_id = request.get("id")
            method = request.get("method")
            params = request.get("params", {})
            if method == "snapshot":
                _reply(request_id, asdict(load_snapshot(params.get("container"))))
            elif method == "connection_profiles":
                _reply(request_id, connection_profiles())
            elif method == "set_connection":
                _reply(request_id, set_connection(params.get("connection_id", "")))
            elif method == "script_choices":
                _reply(request_id, script_choices())
            elif method == "run_script":
                _reply(request_id, run_script(params.get("script_id", "")))
            elif method == "probe_menu":
                _reply(request_id, probe_menu())
            elif method == "principal_choices":
                _reply(request_id, principal_choices(params.get("kind", "users"), params.get("container")))
            elif method == "resource_health":
                _reply(request_id, resource_health(params.get("container")))
            elif method == "run_probe":
                _reply(request_id, run_probe(params.get("key", ""), params.get("container")))
            elif method == "run_sql":
                _reply(request_id, run_sql(params.get("sql", ""), params.get("container")))
            elif method == "checkpoint":
                _reply(request_id, {"message": request_checkpoint(params.get("container"))})
            else:
                _reply(request_id, error=f"unknown method: {method}")
        except Exception as exc:
            _reply(request_id, error=str(exc))


def main() -> None:
    if "--print" in sys.argv:
        print(json.dumps(asdict(load_snapshot()), ensure_ascii=False, indent=2))
        return
    serve()


if __name__ == "__main__":
    main()
