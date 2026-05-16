# Oracle Ops TUI Migration Guide

## Background

This project is derived from `liulifu/postgres-ops-tui`, which is a React/Ink terminal UI backed by a Python gateway. The PostgreSQL version has a useful product shape: keyboard-first operations, connection profiles, built-in SQL probes, script execution, and tabular output with scrolling.

The Oracle version should keep that shape, but replace the database-specific layer. Oracle differs from PostgreSQL in connection tooling, user and role semantics, privilege management, instance/container concepts, wait and lock views, and health metrics.

Local development uses this Oracle test container:

```text
container: oraops-oracle
image:     gvenzl/oracle-free:23-slim-faststart
port:      1521
service:   FREEPDB1
user:      system
password:  provided through ORA_TUI_PASSWORD, defaulting to local dev only
```

## What Can Be Reused

- React + Ink terminal layout and keyboard handling.
- JSON-RPC stdio bridge between TypeScript and Python.
- SQL editor modal, result panel, table rendering, vertical and horizontal scrolling.
- Connection picker, SQL script picker, and reusable script directory.
- Python table rendering approach, because Oracle `sqlplus` can emit CSV with `set markup csv on`.

## What Must Change

### Connection Layer

PostgreSQL uses `psql` and database names. Oracle should use `sqlplus` and service names:

```text
sqlplus -s user/password@//host:port/service
docker exec -i oraops-oracle sqlplus -s system/password@//localhost:1521/FREEPDB1
```

Connection profile fields should become:

- `mode`: `docker` or `oracle`
- `container`
- `host`
- `port`
- `service`
- `user`
- `password_env`

### User And Role Model

PostgreSQL roles can be users when they have `LOGIN`. Oracle has separate operational concepts:

- User accounts: `DBA_USERS`
- Roles: `DBA_ROLES`
- System privileges: `DBA_SYS_PRIVS`
- Role grants: `DBA_ROLE_PRIVS`
- Object privileges: `DBA_TAB_PRIVS`
- Tablespace quotas: `DBA_TS_QUOTAS`

The Oracle menu should use `CREATE USER`, `ALTER USER`, `DROP USER`, `GRANT CREATE SESSION`, role grants, object grants, and quota management.

### Operations And Diagnostic Views

PostgreSQL catalog views such as `pg_stat_activity`, `pg_locks`, `pg_database`, `pg_roles`, and `pg_stat_user_tables` must be replaced.

Oracle equivalents for the first version:

- Version: `V$VERSION`
- Current container: `SYS_CONTEXT('USERENV', 'CON_NAME')`
- Instance: `V$INSTANCE`
- Sessions: `V$SESSION`, optionally joined to `V$SQL`
- Blocking: `V$SESSION.BLOCKING_SESSION`
- Locks: `V$LOCK`
- Tablespaces: `DBA_DATA_FILES`, `DBA_FREE_SPACE`, `DBA_TEMP_FILES`
- Users: `DBA_USERS`
- Roles: `DBA_ROLES`
- Parameters: `V$PARAMETER`

### Removed Or Replaced PostgreSQL Features

- `checkpoint;` should be replaced by `alter system checkpoint`.
- `pg_terminate_backend(pid)` should become `alter system kill session 'sid,serial#' immediate`.
- `ALTER DEFAULT PRIVILEGES` has no direct Oracle equivalent. Use generated object-grant scripts or role-based grants instead.
- psql meta commands such as `\dv` should be replaced by common SQL*Plus commands such as `desc`, `show parameter`, and `show pdbs`.

## Recommended Architecture

Keep the thin two-layer design:

```text
React + Ink TUI
        |
        | stdio JSON-RPC
        v
Python gateway
        |
        +--> docker exec -i <container> sqlplus -s ...
        |
        +--> sqlplus -s user/password@//host:port/service
```

Avoid adding a Python Oracle driver in the first iteration. `sqlplus` is already available in the Docker image and keeps the runtime close to the original project.

## Iteration Plan

### Iteration 1: Oracle MVP

Goal: make the TUI usable against the local Oracle Free container.

Scope:

- Rename project/package/module from PostgreSQL to Oracle.
- Add Oracle connection config.
- Replace Python gateway command execution with `sqlplus`.
- Implement snapshot with version, container, session summary, tablespace summary, lock summary, and logs.
- Implement probes:
  - active sessions
  - blocking sessions
  - wait events
  - locks
  - tablespace usage
  - user accounts
  - role grants
  - parameters
- Implement basic user operations:
  - list users
  - create user
  - reset password
  - lock/unlock user
  - drop user
- Implement basic grants:
  - grant role to user
  - revoke role from user
  - grant system privileges
  - grant object privileges
  - set tablespace quota
- Keep SQL editor and script runner.

Exit criteria:

- `npm run type-check` passes.
- `python -m unittest discover -s tests` passes.
- `npm run smoke` can connect to `oraops-oracle` and print non-empty snapshot counts.
- Manual `select * from v$version where rownum = 1;` works in the TUI SQL path.

### Iteration 2: Operational Hardening

Goal: make daily DBA tasks safer and clearer.

Scope:

- Add confirm prompts for destructive actions.
- Add pickers for users, roles, tablespaces, schemas, and active sessions.
- Improve SQL*Plus command handling.
- Add session kill workflow based on `sid,serial#`.
- Add CDB/PDB awareness and display current container prominently.
- Add safer SQL identifier handling for Oracle case rules.

### Iteration 3: Health Report

Goal: replace PostgreSQL health heuristics with Oracle-specific checks.

Scope:

- Tablespace pressure and autoextend risk.
- Temporary tablespace usage.
- Session usage vs `sessions` and `processes` parameters.
- Blocking sessions and long transactions.
- Top wait classes.
- Invalid objects.
- FRA/recovery area status where available.
- Alert log visibility for Docker mode.

### Iteration 4: Advanced Diagnostics

Goal: add deeper performance and troubleshooting views.

Scope:

- Top SQL by elapsed time, CPU time, buffer gets, disk reads.
- ASH/AWR-aware probes when licensed/available, with clear labels.
- Segment size and growth reports.
- Index health and unusable indexes.
- Object privilege matrix.
- Exportable incident report.

## First-Version Implementation Notes

- Prefer `sqlplus` CSV output for query results:

```sql
set markup csv on quote off
set feedback off pagesize 50000 linesize 32767 trimspool on
```

- Use pipe-delimited output for internal gateway row parsing:

```sql
set heading off feedback off pages 0 colsep |
```

- Keep local defaults developer-friendly, but document that production passwords must use environment variables.

