# Oracle Ops TUI

English | [中文](#中文说明)

Oracle Ops TUI is a keyboard-driven terminal operations console for Oracle Database. It provides a React/Ink TUI, a Python SQL*Plus gateway, dashboard panels, common DBA actions, reusable SQL scripts, log investigation scripts, AWR checks, RMAN history, and command templates for backup/import/export workflows.

```text
React + Ink terminal UI
        |
        | stdio JSON-RPC
        v
Python gateway
        |
        +--> docker exec -i <container> sqlplus -s ...
        |
        +--> sqlplus -s user/password@//host:port/service
```

## Features

- Cross-platform terminal UI for Windows, Linux, and macOS.
- ASCII-only borders and operational hints to avoid terminal mojibake.
- Dashboard tabs: Overview, Sessions, Storage, RMAN, Logs.
- Connection picker and reusable SQL script picker.
- SQL editor for ad-hoc SQL and common SQL*Plus commands.
- User management: list, create, reset password, lock/unlock, drop.
- Grants: role grants, system privileges, object privileges, tablespace quota.
- Resource/performance probes: sessions, waits, tablespaces, parameters, Top SQL.
- Troubleshooting probes: blocking graph, locks, AWR snapshots, AWR Top SQL, AWR report SQL.
- Backup menu: RMAN history, RMAN command templates, Data Pump export/import templates, Data Pump jobs.
- Log scripts for alert log, trace files, ADR incidents/problems, diagnostic paths, and OS log checklists.

## Requirements

- Node.js 20+
- Python 3.11+
- Docker, if using the bundled local Oracle Free profile
- `sqlplus` on `PATH`, if using a remote Oracle profile
- A reachable Oracle Database account with privileges for the views/actions you use

## Quick Start

Install dependencies:

```powershell
npm install
```

Start a local Oracle Free container, using your own password:

```powershell
docker run -d --name oraops-oracle -p 1521:1521 -e ORACLE_PASSWORD="<your-password>" gvenzl/oracle-free:23-slim-faststart
$env:ORA_TUI_LOCAL_PASSWORD = "<your-password>"
```

Start the TUI:

```powershell
npm start
```

Run checks:

```powershell
npm run type-check
python -m unittest discover -s tests
npm run smoke
```

## Connection Profiles

Connection profiles live in [config/ora_connections.json](config/ora_connections.json). The bundled config is safe for publication and reads passwords from environment variables.

Local Docker profile:

```json
{
  "id": "local-oracle",
  "label": "Local Oracle Free",
  "mode": "docker",
  "container": "oraops-oracle",
  "host": "localhost",
  "port": 1521,
  "service": "FREEPDB1",
  "user": "system",
  "password_env": "ORA_TUI_LOCAL_PASSWORD"
}
```

Remote profile:

```json
{
  "id": "remote-example",
  "label": "Remote Oracle example",
  "mode": "oracle",
  "host": "127.0.0.1",
  "port": 1521,
  "service": "FREEPDB1",
  "user": "system",
  "password_env": "ORA_TUI_REMOTE_PASSWORD"
}
```

You can use a private config file:

```powershell
$env:ORA_TUI_CONFIG = "D:\private\ora_connections.json"
```

## Controls

- `1` users
- `2` grants
- `3` resource/performance
- `4` troubleshooting
- `5` backup
- `Tab` switch dashboard tabs
- `0` or `h` return to dashboard
- `o` connection picker
- `p` SQL script picker
- `i` SQL editor
- `r` refresh
- `z` language toggle
- `q` quit

## SQL Scripts

Custom scripts live in [sql_scripts](sql_scripts). Add `.sql` files there, then press `p` in the TUI to choose and execute a script.

Bundled log scripts live in [sql_scripts/logs](sql_scripts/logs):

- `alert_recent_24h.sql`: recent alert log messages.
- `alert_errors_7d.sql`: ORA/TNS/error/failure messages.
- `alert_startup_shutdown.sql`: startup, shutdown, open, checkpoint timeline.
- `diag_paths.sql`: ADR paths plus OS/container log pointers.
- `incidents_problems.sql`: ADR incident/problem summary.
- `trace_files_recent.sql`: recently modified trace files.
- `trace_errors_7d.sql`: error-looking lines from trace file contents.
- `os_log_checklist.sql`: Docker/Linux/macOS/Windows host log checklist.

## Safety Notes

- This project intentionally uses SQL*Plus instead of a Python Oracle driver for the first version.
- Destructive database actions are generated for review in a form/preview flow.
- RMAN, expdp, and impdp menu items generate command templates; they do not execute OS-level commands automatically.
- Production hostnames, passwords, and private SQL scripts should stay outside the repository.

## Planning Docs

Migration guidance and iteration planning live in [docs/oracle-migration-plan.md](docs/oracle-migration-plan.md).

## License

MIT

---

## 中文说明

Oracle Ops TUI 是一个面向 Oracle Database 日常运维的键盘驱动终端控制台。它使用 React/Ink 构建终端界面，通过 Python gateway 调用 SQL*Plus，提供仪表盘、常用 DBA 操作、SQL 脚本、日志排查、AWR 检查、RMAN 历史和备份/导入导出命令模板。

## 功能

- 支持 Windows、Linux、macOS 的终端界面。
- 使用 ASCII 边框和操作提示，尽量避免终端乱码。
- Dashboard 页签：Overview、Sessions、Storage、RMAN、Logs。
- 支持连接选择器和 SQL 脚本选择器。
- 内置 SQL 编辑器，可执行临时 SQL 和常见 SQL*Plus 命令。
- 用户管理：查看、创建、重置密码、锁定/解锁、删除。
- 授权管理：角色授权、系统权限、对象权限、表空间配额。
- 资源/性能：会话、等待事件、表空间、参数、Top SQL。
- 排障：阻塞链路、锁、AWR 快照、AWR Top SQL、AWR 报告 SQL。
- 备份菜单：RMAN 历史、RMAN 命令模板、Data Pump 导出/导入模板、Data Pump 作业。
- 日志脚本：alert log、trace 文件、ADR incident/problem、诊断路径、OS 日志排查清单。

## 环境要求

- Node.js 20+
- Python 3.11+
- 使用本地 Oracle Free 示例时需要 Docker
- 连接远程 Oracle 时需要本机 `sqlplus`
- Oracle 账号需要具备你要查看的视图或执行动作所需权限

## 快速开始

安装依赖：

```powershell
npm install
```

启动本地 Oracle Free 容器，请使用你自己的密码：

```powershell
docker run -d --name oraops-oracle -p 1521:1521 -e ORACLE_PASSWORD="<your-password>" gvenzl/oracle-free:23-slim-faststart
$env:ORA_TUI_LOCAL_PASSWORD = "<your-password>"
```

启动 TUI：

```powershell
npm start
```

运行检查：

```powershell
npm run type-check
python -m unittest discover -s tests
npm run smoke
```

## 连接配置

连接配置位于 [config/ora_connections.json](config/ora_connections.json)。仓库内配置不保存密码，密码通过环境变量读取。

你也可以使用私有配置文件：

```powershell
$env:ORA_TUI_CONFIG = "D:\private\ora_connections.json"
```

## 常用按键

- `1` 用户管理
- `2` 授权管理
- `3` 资源/性能
- `4` 排障
- `5` 备份
- `Tab` 切换 Dashboard 页签
- `0` 或 `h` 返回 Dashboard
- `o` 连接选择器
- `p` SQL 脚本选择器
- `i` SQL 编辑器
- `r` 刷新
- `z` 语言切换
- `q` 退出

## 安全说明

- 仓库中不应保存生产主机名、密码、私有 SQL 脚本。
- RMAN、expdp、impdp 菜单只生成命令模板，不自动执行系统级命令。
- 删除用户、kill session 等危险操作会先生成 SQL 供预览。

## 许可证

MIT
