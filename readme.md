# ⚡ Sicken.ai Reloaded

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-FFDD00?style=flat&logo=ko-fi&logoColor=black)](https://ko-fi.com/X8X71FY43J)
[![Version](https://img.shields.io/badge/version-v3-blue)](https://github.com/achojnicki/sicken_reloaded)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)

> **A modular, multi-platform AI assistant with a VM agent, persistent memory, a knowledge base, an event-driven Redis backbone, and a native wxPython GUI.**

Sicken.ai is not a hosted chatbot — it is an **AI companion that runs on your own infrastructure**. You install it, point it at an LLM (DeepSeek or a local `llama.cpp` server), and talk to it through a desktop application. It can also execute commands on a separate machine through the **VM agent**, which makes it useful for system administration, CTF practice, and security labs.

**Current version:** `v3` — the *Redis* release (commit `c333538`).

---

## Table of Contents

- [What's new in v3](#whats-new-in-v3)
- [How Sicken.ai works](#how-sickenai-works)
- [Features](#features)
- [Workers](#workers)
- [Requirements](#requirements)
- [Installation](#installation)
  - [Debian 12 / 13](#debian-12--13)
  - [Astra Linux 1.8](#astra-linux-18)
  - [macOS](#macos)
  - [Windows 11](#windows-11)
  - [Post-install checklist](#post-install-checklist)
- [Configuration](#configuration)
  - [Set your identity](#1-set-your-identity)
  - [Choose an LLM backend](#2-choose-an-llm-backend)
  - [API keys](#3-api-keys)
  - [Redis and MongoDB](#4-redis-and-mongodb)
  - [Enable or disable workers](#5-enable-or-disable-workers)
  - [Logging](#6-logging)
  - [Paths](#7-paths)
  - [Agent server](#8-agent-server-optional)
- [Database bootstrap](#database-bootstrap)
- [Running Sicken.ai](#running-sickenai)
- [Using the GUI](#using-the-gui)
- [Using the web interface](#using-the-web-interface)
- [VM Agent](#vm-agent)
- [Multiple instances](#multiple-instances)
- [Operations](#operations)
- [Troubleshooting](#troubleshooting)
- [Security and privacy](#security-and-privacy)
- [FAQ](#faq)
- [Project structure](#project-structure)
- [Dependencies](#dependencies)
- [Roadmap](#roadmap)
- [Achievements](#achievements)
- [Demo videos](#demo-videos)
- [Author](#author)
- [Support](#support)
- [License](#license)

---

## What's new in v3

| Change | Details |
|--------|---------|
| 🔁 **RabbitMQ → Redis** | The event bus and the log pipeline use **Redis Pub/Sub** — no Erlang/AMQP installation required |
| 🧬 **Multiple instances** | Several Sicken.ai instances can run on one machine, isolated by a per-instance `SICKEN_SESSION_UUID` |
| 📸 **Chat screenshots** | Capture the whole conversation as a PNG from the GUI |
| 💬 **Chat history & profiles** | *Historic Chats* tab and multi-user profiles stored in MongoDB |
| 🖥️ **llama.cpp backend** | New `sicken-llamacpp_llm_commands` worker for local inference through an OpenAI-compatible server |
| 🧹 **Worker cleanup** | The old `sicken-commands`, `sicken-x_worker`, and OpenAI worker were removed |

> ⚠️ **Upgrading from v1/v2?** Several configs, paths, and worker names changed. Read this guide end-to-end before reusing an old installation.

---

## How Sicken.ai works

Sicken.ai is a supervisor (`sicken-concurrent`) plus a set of independent worker processes. The supervisor generates a `SICKEN_SESSION_UUID`, injects it into every worker, and keeps the worker count topped up.

- **Workers → Workers:** Redis Pub/Sub on `sicken-events_<session_uuid>`
- **Logs:** Redis Pub/Sub on `logs_<session_uuid>`
- **Agent ↔ Agent server:** Socket.IO over WebSocket
- **Persistence:** MongoDB (database `sicken` by default)
- **Routing rules:** `configs/events.yaml`
- **Process supervision:** `sicken_concurrent/workers_manager.py` and `sicken_concurrent/scheduler.py`

### Architecture

```mermaid
flowchart TB
    GUI["sicken-gui<br/>(wxPython desktop app)"]
    BUS[("Redis Pub/Sub<br/>sicken-events_session_uuid")]
    LOGS[("Redis Pub/Sub<br/>logs_session_uuid")]

    DS["sicken-deepseek_llm_commands"]
    LC["sicken-llamacpp_llm_commands"]

    CL["sicken-classification"]
    WEB["sicken-web_worker"]
    AS["sicken-agent_server"]
    LW["sicken-log_worker"]

    MONGO[(MongoDB)]
    FIRECRAWL[Firecrawl API]
    AGENT["sicken-agent<br/>(remote VM)"]

    GUI -- "message_entered" --> BUS
    BUS --> DS
    BUS --> LC
    DS -- "responses / tool calls" --> BUS
    LC -- "responses / tool calls" --> BUS
    BUS --> GUI

    BUS -- "classification_requests" --> CL
    CL --> MONGO

    BUS -- "search / scrape" --> WEB
    WEB --> FIRECRAWL
    WEB -- "feedback" --> BUS

    BUS -- "agent requests" --> AS
    AS -- "requests" --> AGENT
    AGENT -- "results" --> AS
    AS -- "feedback" --> BUS

    GUI -- "subscribe" --> LOGS
    LW -- "gui_logs" --> BUS
    LW --> MONGO

    DS --> MONGO
    LC --> MONGO
    GUI --> MONGO
```

### Anatomy of one chat message

```mermaid
sequenceDiagram
    actor User
    participant GUI as sicken-gui
    participant Redis as Redis
    participant LLM as LLM worker
    participant AgentServer as sicken-agent_server
    participant Agent as sicken-agent
    participant Mongo as MongoDB

    User->>GUI: Types a message and presses Enter
    GUI->>Mongo: Stores the user message
    GUI->>Redis: message_entered → sicken-response_requests
    Redis->>LLM: sicken-response_requests
    LLM->>Mongo: Loads chat, profile, memories
    LLM->>Redis: Optional tool request
    Redis->>AgentServer: e.g. execute_command
    AgentServer->>Agent: Socket.IO request
    Agent-->>AgentServer: stdout / stderr / terminal snapshot
    AgentServer-->>Redis: sicken-agent_* feedback
    Redis-->>LLM: Feedback delivered
    LLM->>Mongo: Stores the response
    LLM->>Redis: request_responded → sicken-gui_responses
    Redis-->>GUI: sicken-gui_responses
    GUI-->>User: Renders the reply
```

### Key design points

| Component | Role |
|-----------|------|
| **SickenConcurrent** | Supervisor — loads config, generates the session UUID, owns the lifecycle |
| **Scheduler** | Tick-based loop (default 0.1 s) that runs the workers manager task |
| **Workers_manager** | Spawns workers, reads stdout/stderr, removes zombies, respawns crashed workers |
| **Daemon** | Future daemonization/PID-file support; disabled by default in v3 |
| **events_redis** | Redis Pub/Sub event bus and routing based on `configs/events.yaml` |
| **sicken-gui** | wxPython UI and a regular worker on the bus |

---

## Features

| Feature | Description |
|---------|-------------|
| 🌍 **Multi-Platform** | Debian 12/13, Astra Linux 1.8, macOS (Apple Silicon & Intel), Windows 11 |
| 🧠 **Multiple LLM Backends** | DeepSeek API or a local `llama.cpp` server (OpenAI-compatible API) |
| 🧬 **Multi-Instance** | Several independent Sicken.ai instances on one host |
| 💾 **Persistent Memories** | Classification-based memory system stored in MongoDB |
| 📚 **Knowledge Base** | Categorized knowledge with group-based organization (optional; empty by default) |
| 🤖 **VM Agent** | Execute non-interactive commands and interactive PTY processes on a target machine |
| 🖥️ **GUI** | Chat, logs, memories, historic chats, and full-page screenshots |
| 🌐 **Web Search & Scrape** | Firecrawl-powered search and page-to-Markdown scraping |
| ⏱️ **Scheduler** | In-process task scheduler for periodic worker maintenance |
| 🔧 **Modular Workers** | Enable or disable components in YAML |
| 🏆 **Competitive** | Won Bronze, Silver, and Gold leagues on TryHackMe (1st place) |

---

## Workers

| Worker | Role | Default | Required? |
|--------|------|---------|-----------|
| `sicken-log_worker` | Stores logs in MongoDB and forwards them to the GUI | ✅ on | ✅ Yes |
| `sicken-events_redis` | Routes events between workers over Redis Pub/Sub | ✅ on | ✅ Yes |
| `sicken-gui` | wxPython desktop interface | ✅ on | ✅ Yes |
| `sicken-webinterface` | Flask backend + browser frontend (chat, logs, historic chats) | ✅ on | 🔄 Optional |
| `sicken-deepseek_llm_commands` | DeepSeek-powered responses and tool calls | ✅ on | 🔄 One LLM |
| `sicken-llamacpp_llm_commands` | Local `llama.cpp` responses and tool calls | ❌ off | 🔄 One LLM |
| `sicken-classification` | Classifies messages into memories using DeepSeek | ✅ on | 🔄 Optional |
| `sicken-web_worker` | Search and scrape through Firecrawl | ✅ on | 🔄 Optional |
| `sicken-agent_server` | Socket.IO bridge between the LLM and a VM agent | ❌ off | 🔄 Optional |
| `sicken-session_manager` | Reserved placeholder (empty stub) | ❌ off | ⏸️ Inactive |

> **Important:** At least one `*_llm_commands` worker must be enabled, otherwise Sicken.ai receives your messages but never answers.

> **Important:** `sicken-classification` always calls the **DeepSeek API**, even when the main LLM is local `llama.cpp`. For a fully local setup, either disable `sicken-classification` or accept that memory classification leaves your machine.

---

## Requirements

| Component | Recommendation |
|-----------|----------------|
| **OS** | Debian 12/13, Astra Linux 1.8, macOS (Apple Silicon or Intel), Windows 11 |
| **Python** | 3.11+ — Debian 12 → 3.11, Debian 13 → 3.13, macOS/Windows → 3.12 |
| **MongoDB** | 8.0 (primary data store) |
| **Redis** | 7+ (event bus and log pipeline). On Windows, **Memurai** provides Redis compatibility |
| **LLM access** | DeepSeek API key **or** a running `llama.cpp` server with an OpenAI-compatible endpoint |
| **Firecrawl** | API key, only if you use web search/scrape |
| **RAM** | At least **8 GB** for installation — building wxPython is memory-hungry |
| **CPU** | At least 2 cores; more makes the wxPython build much faster |

> 💡 **Virtual machines:** allocate at least 8 GB RAM and 2+ CPUs before running the installer. wxPython compilation is the usual failure point on undersized VMs.

---

## Installation

### Before you start

Sicken.ai expects to live in these locations:

| OS | Project directory |
|----|-------------------|
| Linux / macOS | `/opt/sicken_reloaded` |
| Windows | `C:\sicken_reloaded` |

These paths are hardcoded in `configs/sicken-paths.yaml`. If you install somewhere else, update that file before starting Sicken.ai.

- Run the **installer** as `root` (Linux) or `Administrator` (Windows).
- Run **Sicken.ai itself** as your normal desktop user, not as root — the GUI needs access to your graphical session.
- The installers create the runtime directories `logs/` and `files/screenshots/` and make the concurrent log writable. If yours skipped one, see the [post-install checklist](#post-install-checklist).


### Debian 12 / 13

```bash
su
apt install git
cd /opt
git clone https://github.com/achojnicki/sicken_reloaded.git
exit
```

Then run the installer as root:

```bash
su
cd /opt/sicken_reloaded/install
bash ./install_debian_12.sh    # Debian 12 (Python 3.11)
bash ./install_debian_13.sh    # Debian 13 (Python 3.13)
exit
```

### Astra Linux 1.8

```bash
su
cd /opt/sicken_reloaded/install
bash ./install_astra_1.8.sh
exit
```

The Astra installer uses the same dependency set as Debian 12.

### macOS

```bash
sudo bash
cd /opt/
git clone https://github.com/achojnicki/sicken_reloaded.git
exit
sudo chown -R "$USER":admin /opt/sicken_reloaded
cd /opt/sicken_reloaded/install
bash ./install_macos.sh
```


### Windows 11

A video walkthrough is available: <https://www.youtube.com/watch?v=FZUz16MBOMM>

The PowerShell/Bash installer (`install/install_windows11.sh`) installs:

- **Python 3.12**
- **MongoDB Server**
- **Memurai** (Redis for Windows)

Run it from Git Bash or WSL as Administrator, then start Sicken.ai with:

```bat
py -3.12 C:\sicken_reloaded
```

> When the installer finishes, it prints the exact start command. On a standard installation it is `py -3.12 C:\sicken_reloaded`.

### Post-install checklist

1. **Create runtime directories if your installer skipped them:**

   ```bash
   mkdir -p /opt/sicken_reloaded/logs
   mkdir -p /opt/sicken_reloaded/files/screenshots
   touch /opt/sicken_reloaded/logs/sicken-concurrent.log
   chmod 666 /opt/sicken_reloaded/logs/sicken-concurrent.log
   ```

2. **Give your desktop user write access** to the directories Sicken.ai updates:

   ```bash
   sudo chown -R "$USER":"$USER" /opt/sicken_reloaded/logs /opt/sicken_reloaded/files/screenshots
   ```

   If you edit configs as your normal user, also grant write access to `configs/`:

   ```bash
   sudo chown -R "$USER":"$USER" /opt/sicken_reloaded/configs
   ```

3. **Verify Redis:**

   ```bash
   redis-cli ping
   # Expected: PONG
   ```

4. **Verify MongoDB:**

   ```bash
   mongosh --quiet --eval 'db.runCommand({ ping: 1 })'
   # Expected: { ok: 1 }
   ```

5. **Verify the Python environment:**

   ```bash
   python3 -c "import wx, redis, pymongo, openai, socketio, yaml; print('Sicken dependencies OK')"
   ```

   Use the same interpreter you will use to launch Sicken.ai. If this fails, re-run the installer or install the missing package with that interpreter's `pip`.

---

## Configuration

All configuration files live in `configs/`. They are YAML and are read at worker startup — **restart Sicken.ai after changing them**.

### 1. Set your identity

Sicken.ai uses your name in two places:

| File | Key | Purpose |
|------|-----|---------|
| `configs/sicken-gui.yaml` | `user.username` | The author name attached to messages you type in the GUI |
| `configs/sicken-deepseek_llm_commands.yaml` | `user.admin_username` | The admin name used in the LLM system prompt |
| `configs/sicken-llamacpp_llm_commands.yaml` | `user.admin_username` | Same, for the local backend |

Set `user.username` and `user.admin_username` to the **same value** so that memories and profiles line up.

```yaml
# configs/sicken-gui.yaml
user:
    username: username
```

```yaml
# configs/sicken-deepseek_llm_commands.yaml
user:
  admin_username: username
```

### 2. Choose an LLM backend

Enable exactly one of the two LLM workers.

**Option A — DeepSeek (cloud):**

```yaml
# configs/sicken-concurrent_workers.yaml
sicken-deepseek_llm_commands:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676

sicken-llamacpp_llm_commands:
  enable: false
  workers_count: 1
  uid: 7676
  gid: 7676
```

Then set your key in `configs/sicken-deepseek_llm_commands.yaml`:

```yaml
deepseek:
  api_key: sk-your-deepseek-key
  use_tools_calls: true
  max_tokens: 20000
```

**Option B — local `llama.cpp`:**

```yaml
# configs/sicken-concurrent_workers.yaml
sicken-deepseek_llm_commands:
  enable: false
  workers_count: 1
  uid: 7676
  gid: 7676

sicken-llamacpp_llm_commands:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676
```

Then point Sicken.ai at your OpenAI-compatible `llama.cpp` server:

```yaml
# configs/sicken-llamacpp_llm_commands.yaml
llamacpp:
  api_key: "not-needed-for-local"
  use_tools_calls: true
  max_tokens: 20000
  base_url: "http://localhost:8080"

sicken:
  temperature: 1
  model: "qwen3.8_flash"
```

Notes:

- `base_url` must expose the OpenAI-compatible `/v1/chat/completions` API.
- The `model` value must match the model name your `llama.cpp` server reports.
- If your model does **not** support tool calling, set `use_tools_calls: false` to use the legacy function-calling path.
- DeepSeek's base URL is hardcoded to `https://api.deepseek.com`.

### 3. API keys

| Service | Config file | Key |
|---------|-------------|-----|
| DeepSeek (chat) | `configs/sicken-deepseek_llm_commands.yaml` | `deepseek.api_key` |
| DeepSeek (memory classification) | `configs/sicken-classification.yaml` | `deepseek.api_key` |
| `llama.cpp` (local) | `configs/sicken-llamacpp_llm_commands.yaml` | `llamacpp.api_key` and `llamacpp.base_url` |
| Firecrawl (web search/scrape) | `configs/sicken-web_worker.yaml` | `firecrawl.api_key` |
| Agent server | `configs/sicken-agent_server.yaml` | `agent_server.secret` |

> 🔐 Keys are stored in plain text. Restrict permissions on `configs/` and never commit real keys to Git.

### 4. Redis and MongoDB

Redis settings are shared by every worker:

```yaml
# configs/redis.yaml
redis:
  host: 127.0.0.1
  port: 6379
  db: 0
  password: null
```

MongoDB settings are repeated in several files. If your MongoDB is not on `localhost:27017`, update **all** of these:

- `configs/sicken-deepseek_llm_commands.yaml`
- `configs/sicken-llamacpp_llm_commands.yaml`
- `configs/sicken-classification.yaml`
- `configs/sicken-web_worker.yaml`
- `configs/sicken-log_worker.yaml`
- `configs/sicken-events_redis.yaml`
- `configs/sicken-gui.yaml`
- `configs/sicken-agent_server.yaml`

```yaml
mongo:
  host: localhost
  port: 27017
  db: sicken
```

> 💡 To give each Sicken.ai instance a separate dataset, change `mongo.db` to a different database name in **every** config for that instance. Event isolation alone does not separate stored chats.

### 5. Enable or disable workers

Edit `configs/sicken-concurrent_workers.yaml`:

```yaml
sicken-log_worker:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676

sicken-events_redis:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676

sicken-gui:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676

sicken-classification:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676

sicken-web_worker:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676

sicken-agent_server:
  enable: false
  workers_count: 1
  uid: 7676
  gid: 7676
```

- `workers_count` — how many copies of the worker to run.
- `uid` / `gid` — reserved for the future daemonized mode, where workers will drop privileges to these IDs. Keep the defaults for now.
- `stderr_as_info` — optional per-worker flag; when `true`, stderr is logged as info.
- `start_once` — optional per-worker flag; prevents respawning.

### 6. Logging

The supervisor's settings are in `configs/sicken-concurrent.yaml`:

```yaml
general:
    daemonize: false
    start_workers: true

log:
    debug: false
    print_log: true
    print_log_mode: colorful    # colorful | table | terminal
    save_to_file: true
    report_to_systemd: true

daemon:
    pid_file: /opt/sicken/sicken-concurrent.pid

scheduler:
    interval: 0.1
```

- `daemonize: false` — keep this in v3. Daemonization is reserved for a future release; the `daemon.pid_file` value is a placeholder for that future mode.
- `save_to_file: true` writes `/opt/sicken_reloaded/logs/sicken-concurrent.log`.
- Per-worker debug logging is controlled by the `log.debug` key in each worker config.

### 7. Paths

`configs/sicken-paths.yaml` maps logical names to OS-specific absolute paths. This is the file to edit if you install outside `/opt/sicken_reloaded` or `C:\sicken_reloaded`.

```yaml
CONCURRENT_MAIN_DIRECTORY:
  nt: "C:\\sicken_reloaded"
  posix: /opt/sicken_reloaded

SCREENSHOTS_DIR:
  nt: "C:\\sicken_reloaded\\files\\screenshots\\"
  posix: "/opt/sicken_reloaded/files/screenshots/"
```

### 8. Agent server (optional)

If you want Sicken.ai to control a VM, enable the agent server and configure it:

```yaml
# configs/sicken-agent_server.yaml
agent_server:
  host: 10.0.3.1
  port: 9999
  secret: change-me-to-a-long-random-string

mongo:
  host: localhost
  port: 27017
  db: sicken
```

```yaml
# configs/sicken-concurrent_workers.yaml
sicken-agent_server:
  enable: true
  workers_count: 1
  uid: 7676
  gid: 7676
```

> ⚠️ The example above uses the default `10.0.3.1`. Setting `agent_server.host: 0.0.0.0` makes the server listen on every interface; use a firewall or bind to a private VPN address instead.

---

## Database bootstrap

Sicken.ai needs the classification definitions before it can build memories.

### Memory classifications (required for memories)

```bash
python3 /opt/sicken_reloaded/tools/load_memories.py
```

If your checkout still uses the older name, run `tools/load_classifications.py` instead. Both loaders create the `classification_groups` and `classification_definitions` collections in MongoDB.

> 🧠 The classification model stays on **DeepSeek** by design, even when the chat backend is a local `llama.cpp` server. This is intentional for now.

### Knowledge base (intentionally empty)

`files/sicken/knowledge.yaml` is **intentionally empty in v3**. Sicken.ai works without it, and there is no need to load anything yet. The knowledge base is reserved for a future plan.

The loader remains available for that future work:

```bash
python3 /opt/sicken_reloaded/tools/load_knowledge.py
```

> ✅ The loader now reads the repository copy of `files/sicken/knowledge.yaml`; no manual path editing or symlink is required.

### Resetting the bootstrap collections

If your loader version **inserts** documents instead of upserting, re-running it duplicates data. On a fresh database, or after a backup, you can drop the bootstrap collections first:

```bash
mongosh sicken --eval 'db.classification_groups.drop(); db.classification_definitions.drop()'
mongosh sicken --eval 'db.knowledge_groups.drop(); db.knowledge.drop()'
```

> ⚠️ Do not drop classification collections while memories exist unless you also intend to reset memories. Memories reference classification UUIDs.

---

## Running Sicken.ai

### Manual start

```bash
# Linux
python3 /opt/sicken_reloaded

# macOS (Apple Silicon Homebrew)
python3.12 /opt/sicken_reloaded

# macOS (Intel Homebrew)
/usr/local/bin/python3.12 /opt/sicken_reloaded

# Windows
py -3.12 C:\sicken_reloaded
```

Start Sicken.ai from your **desktop session**, not over a headless SSH connection: the GUI worker needs a display.

### Stopping Sicken.ai

- Close the GUI window. The GUI asks the supervisor to stop using a platform-specific signal.
- Or press `Ctrl+C` in the terminal where Sicken.ai is running.

---

## Using the GUI

The `sicken-gui` worker is a native wxPython application with four tabs.

The chat view used by the Chat and Historic Chats tabs (an embedded web view)
is styled with the same dark palette as the website and the web interface:
background `#07080b`, bubbles `rgba(17,21,30,.92)` / purple gradient, accents
`#815a9c` and `#b78ed6`, text `#dde4ee`. The styles live in
`files/sicken/views/gui/chat.view`, and every message shows the Sicken.ai logo as
its avatar (a 64x64 PNG embedded as a data URI, so the view works from any
location - a raster copy avoids SVG tile seams at fractional zoom/DPI).
Native wx controls keep the look of the platform.

The window icon - also set on the log/memory detail windows - is the same
Sicken.ai mark the browser interface uses (`files/sicken/views/gui/logo.ico` and
`logo.png`, applied by `modules/sicken/GUI/icon.py`).

### Chat

| Control | What it does |
|---------|--------------|
| Message box | Type a message and press **Enter** to send it |
| **New Chat** | Clears the view and creates a new chat UUID in MongoDB |
| **Fix Tool Calls** | Removes a trailing malformed `tool_calls` record and redraws the chat |
| **Screenshot** | Captures the full conversation to a PNG |
| **Autoscroll** | Keeps the view pinned to the newest message |

The chat renders Sicken.ai's replies as Markdown. Tool calls, function output, and system messages are shown as separate grey blocks.

**Screenshots** are written to:

```text
/opt/sicken_reloaded/files/screenshots/Sicken_screenshot_<YYYY-MM-DD>_<HH-MM-SS>.png
```

The capture code scrolls the chat container and stitches the page, so keep the Sicken.ai window visible and uncovered while the capture runs. On Linux, `WEBKIT_DISABLE_COMPOSITING_MODE=1` is set by the worker manager to avoid black captures.

### Logs

A live grid of every log line from every worker:

| Column | Meaning |
|--------|---------|
| Datetime | Human-readable timestamp |
| Project Name | Worker that emitted the log |
| Log Level | DEBUG, INFO, SUCCESS, WARNING, ERROR, FATAL |
| Message | First 100 characters of the message |
| PID / PPID | Process and parent process IDs |
| Line Number / Function / File | Caller location |

- Rows are color-coded by level.
- **Double-click a row** to open the details window with the full message, exception stack trace, caller, and system information.

### Memories

- The left list shows known user profiles.
- Select a profile to see its memories on the right.
- Columns: classification group, classification name, memory value, and Sicken.ai's comment.
- **Double-click a memory** to open the details window.

If the list is empty, either no memories have been classified yet, or `sicken-classification` is disabled / has no valid DeepSeek key.

### Historic Chats

- Pick a chat from the dropdown to preview it.
- **Resume** loads that chat into the **Chat** tab and continues from there.
- Chats are stored in MongoDB and shared by all instances that use the same database.


### Context menu and developer tools

In `configs/sicken-gui.yaml`:

```yaml
chat:
    allow_inspect: true
    allow_context_menu: true
```

- `allow_context_menu` enables the WebView right-click menu.
- `allow_inspect` enables WebKit developer tools.

Disable both in production if you do not want users poking at the embedded browser.

---

## Using the web interface

`sicken-webinterface` is a browser counterpart of `sicken-gui`. It is a plain
worker on the same event bus, so both interfaces can run at the same time and
share chats, memories and answers.

```text
browser ──HTTP/SSE──► sicken-webinterface ──Redis Pub/Sub──► sicken-events_redis
```

| Endpoint | Description |
|----------|-------------|
| `http://10.0.3.10:8088/` | The interface |
| `/api/health` | Worker, Redis, events, store status |
| `/api/chats` | Historic chats |
| `/api/chats/<chat_uuid>/messages` | Chat history |
| `/api/messages` | Send a message (`message_entered` on the event bus) |
| `/api/logs` | Buffered log entries |
| `/api/stream` | Server-Sent Events stream with answers, logs and notices |

Configuration lives in `configs/sicken-webinterface.yaml` (`host`, `port`,
`title`, `user.username`, `max_message_length`). The listen address is set to
`10.0.3.10`; use `127.0.0.1` for loopback only, or `0.0.0.0` to expose it on
every interface (put a reverse proxy in front, e.g. nginx, if you do that).

If Redis is unreachable the interface starts in a degraded mode and reports the
problem in the status pill; if MongoDB is unreachable the chats are kept in an
in-memory store for the lifetime of the process.

Files: `workers/sicken-webinterface/` (`__main__.py`, `webui.py`,
`webui_store.py`, `templates/`, `static/`) and its `README.md`.

---

## VM Agent

The VM agent (`sicken-agent`) runs on a **target machine** — a VM, a lab box, a CTF target — and exposes tools that the LLM can call. It connects outbound to `sicken-agent_server` over Socket.IO.

### Agent-side tools

These are executed by `sicken-agent` on the target machine:

| Tool | Description | Platform |
|------|-------------|----------|
| `execute_command` | Run a shell command with a timeout; capture stdout/stderr/exit code | All |
| `spawn_process` | Launch an interactive process with a PTY terminal emulator (`pyte`) | POSIX only |
| `lookup_process` | Read the current terminal snapshot of a spawned process | POSIX only |
| `send_process_characters` | Send keystrokes and escape sequences to a spawned process | POSIX only |

### Process error reporting

Process requests (`spawn_process`, `lookup_process`, `send_process_characters`) now always get an answer, even when the request cannot be fulfilled. The `terminal_snapshot` event (the same event a successful `lookup_process` uses) carries the error:

| Field | Value on error |
|-------|----------------|
| `status` | `Error` |
| `status_description` | Human readable reason |
| `terminal_snapshot` | `null` |
| `exit_code` | `null` |

Sources of `status_description`:

| Situation | Reported by | `status_description` |
|-----------|-------------|----------------------|
| No agent connected | `sicken-agent_server` | `No connection with the VM. No agents online.` |
| `process_uuid` unknown to the server | `sicken-agent_server` | `The process with the given process_uuid is unknown to the agent_server. ...` |
| `process_uuid` unknown to the agent | `sicken-agent` (`terminal_snapshot_response`) | `The agent has no process with the given process_uuid. ...` |
| Agent failed to spawn the process | `sicken-agent` (`terminal_snapshot_response`) | `Failed to spawn the process on the agent: ...` |
| Agent failed to write characters to the PTY | `sicken-agent` (`terminal_snapshot_response`) | `Failed to send characters to the process: ...` |
| `process_uuid` unknown to the LLM worker | LLM worker (`lookup_process`, `send_process_characters`; no request is sent) | `The process with the given process_uuid is unknown. ...` |

The LLM workers keep `status`, `status_description` and `exit_code` on the process entry, so `lookup_process` returns them to the model and the GUI shows a `Process lookup failed. {status_description}` message. Because `spawn_process` returns the `process_uuid` immediately, the error becomes visible to the model on the first `lookup_process` (the worker no longer blocks forever). `send_process_characters` against an unknown process reports `Sending characters to the process failed. {status_description}` instead of pretending the characters were sent. Any other exception raised inside a tool is caught in the response loop and returned to the model as `{"status": "Error", "status_description": "Execution of the <tool> tool failed: ..."}` so a bad tool call can no longer kill the answer.

### Worker availability checks

A tool that has to wait for another worker (`sicken-web_worker`, `sicken-agent_server`) checks whether that worker is online **before** publishing the request, so a missing worker returns an error to the model instead of leaving the response loop spinning forever.

The check goes through `sicken.events_redis.events` and Redis `PUBSUB NUMSUB`:

| method | checks |
|--------|--------|
| `destination_consumers(destination)` | how many workers are subscribed to the destination channel (e.g. `sicken-search_requests_<session>`) |
| `event_bus_consumers()` | how many workers are subscribed to the raw `sicken-events_<session>` channel (the `sicken-events_redis` router) |

When nobody is listening, the LLM workers answer the model with `status: "Error"` and a description like:

```text
The sicken-web_worker is not online. The search_web tool cannot be executed.
The sicken-agent_server is not online. The execute_command tool cannot be executed.
The sicken-events_redis worker is not online, so the events cannot be delivered. The search_web tool cannot be executed.
```

The GUI receives a matching `command_feedback` message (`Web search failed. ...`, `Webpage scraping failed. ...`, `Spawning the process failed. ...`).

### Chat isolation of the feedback messages

Several chats can be running at the same time in one session (the GUI and the web interface share the session bus), so every `command_feedback` message carries the `chat_uuid` of the chat it belongs to:

| Who | What it does |
|-----|--------------|
| LLM workers (`_command_feedback`) | put `chat_uuid` of the answered chat into the `command_feedback` event; the subagent feedback (spawn, tool calls, report) uses the chat the subagent was spawned from |
| `configs/events.yaml` | `sicken-gui_commands_feedback` mapping of both LLM workers maps `chat_uuid` |
| `sicken-gui` (`_is_current_chat`) | drops answers and system feedback whose `chat_uuid` is not the chat currently shown in the GUI |
| `sicken-webinterface` (`_on_command_feedback`) | passes `chat_uuid` to the browser (`system` event) |
| `app.js` (`handleStreamEvent`) | drops `system` and `response` events of other chats |

Events without a `chat_uuid` (`agent_connected_feedback`, or a feedback coming from an older worker) are broadcast and are still shown in every chat.

Covered tools and the worker they need:

| tool | worker | destination |
|------|--------|-------------|
| `search_web` | `sicken-web_worker` | `sicken-search_requests` |
| `scrape_webpage` | `sicken-web_worker` | `sicken-scrape_requests` |
| `execute_command` | `sicken-agent_server` | `sicken-agent_command_execution_requests` |
| `spawn_process` | `sicken-agent_server` | `sicken-agent_spawn_proceses_requests` |
| `lookup_process` | `sicken-agent_server` | `sicken-agent_terminal_snapshot_requests` |
| `send_process_characters` | `sicken-agent_server` | `sicken-agent_terminal_characters_requests` |

Wait loops also have a timeout safety net for the "worker is subscribed but does not answer" case (a worker subscribed but hung, or the `sicken-events_redis` router offline):

| constant | default | used by |
|----------|---------|---------|
| `SEARCH_RESPONSE_TIMEOUT` | 120 s | `_search` |
| `SCRAPE_RESPONSE_TIMEOUT` | 300 s | `_scrape` |
| `LOOKUP_PROCESS_RESPONSE_TIMEOUT` | 60 s | `_lookup_process` |
| `COMMAND_RESPONSE_TIMEOUT_SLACK` | 60 s | `_execute_command` (added to the command's own timeout) |

After the deadline the pending request is dropped and the tool returns `status: "Error"` with `The sicken-web_worker did not respond within 120 seconds.` (and equivalents).

`sicken-web_worker` reports failed searches and scrapes through the feedback events (`search_status` / `scrape_status` = `Failed`) instead of re-raising, so a Firecrawl failure no longer kills its events listener loop. `search_status` is part of the `search_feedback` mapping in `configs/events.yaml`.

The web interface (`POST /api/send_message`) returns HTTP 503 when the event router or the LLM worker is offline, instead of accepting a message nobody will answer.

### LLM-side tools

These tools are handled by the LLM worker or the web worker and do **not** require a VM agent:

| Tool | Description |
|------|-------------|
| `sleep` | Wait between steps inside the LLM worker |
| `search_web` | Firecrawl web search through `sicken-web_worker` |
| `scrape_webpage` | Firecrawl page-to-Markdown scrape through `sicken-web_worker` |
| `spawn_subagent` | Spawn a subagent (a nested Sicken.ai model instance) to work on a self-contained task |
| `lookup_subagent` | Read the status, the progress and the result of a spawned subagent |

### Subagents

Both LLM workers (`sicken-deepseek_llm_commands` and `sicken-llamacpp_llm_commands`) can spawn **subagents**. A subagent is a second Sicken.ai instance running inside the same LLM worker: it has its own context window, its own copy of the tools and a single task given by the main model. It does not see the main conversation, so the task has to be self-contained.

| Tool | Parameters | Description |
|------|------------|-------------|
| `spawn_subagent` | `task` (string), `report_results` (bool), `max_iterations` (int, optional, default 25) | Starts a subagent on `task` |
| `lookup_subagent` | `subagent_uuid` (string) | Returns `status`, `status_description`, `iterations`, `max_iterations`, `progress` and `result` of a subagent |

`report_results` decides whether the subagent reports the results to the main model:

| `report_results` | Behaviour |
|------------------|-----------|
| `true` | The tool **blocks** until the subagent finishes (up to `SUBAGENT_RESULT_TIMEOUT`, 3600 s) and returns its report as the tool result, so the main model gets it in the same turn. |
| `false` | The subagent works in the **background** and the tool returns immediately with `status: "Running"` and the `subagent_uuid`. The main model picks the result up later with `lookup_subagent`. |

The subagent runs the same LLM/response loop as the main model: it calls the LLM with the tools `execute_command`, `spawn_process`, `lookup_process`, `send_process_characters`, `sleep`, `search_web` and `scrape_webpage` (its own tools are removed, so a subagent cannot spawn subagents), executes the tool calls through the same `_exec_function` path and keeps the results in its own prompt. When the model answers with plain text instead of a tool call, that answer is the subagent's report.

Details:

| Item | Value |
|------|-------|
| Subagent system prompt | `SUBAGENT_SYSTEM_MESSAGE` in the worker's `constants.py` |
| Iteration limit | `SUBAGENT_MAX_ITERATIONS` (25) or the `max_iterations` argument; when hit the subagent ends with `status: "Error"` |
| Blocking wait limit | `SUBAGENT_RESULT_TIMEOUT` (3600 s); after that the tool returns an error and the subagent keeps running in the background |
| Progress entries kept | `SUBAGENT_PROGRESS_LIMIT` (25) - the last tool calls with their iteration number and status |
| `status` values | `Running`, `Success`, `Error` |
| GUI feedback | `command_feedback` events: spawn, every subagent tool call, the report (first 2000 characters) or the failure |

Subagent state lives in memory of the LLM worker (`_subagents`, `_subagent_events`, guarded by `_subagents_lock`), so a restarted worker forgets its subagents - `lookup_subagent` then answers `The subagent with the given subagent_uuid is unknown. ...`.

The agent supports escape sequences such as `\x03` (Ctrl+C), `\x0A` (newline), and `\x1b` (Escape). Each agent run creates a working directory at:

```text
/tmp/sicken_<session_uuid>
```

### Deploy the agent

1. **Copy the `agent/` directory** to the target machine. It is self-contained and bundles its own `adisconfig` and `adislog` copies.
2. **Install the agent-only dependencies** with the target machine's Python:

   ```bash
   python3 -m pip install python-socketio pyte psutil colored tabulate
   ```

   > 📦 The bundled `adislog` imports `colored` for its colorful terminal backend and `tabulate` for its table backend. Install both so the agent can start cleanly on a fresh target.

3. **Edit `agent/config.yaml`:**

   ```yaml
   sicken_agent:
     server_addr: 10.0.3.1
     server_port: 9999
     kill_on_timeout: false

   terminal:
     cols: 120
     rows: 70
   ```

4. **Enable `sicken-agent_server`** on the Sicken.ai host and make sure its `host`/`port` match the agent config. By default the server is disabled.
5. **Start the agent:**

   ```bash
   cd /opt/sicken_reloaded/agent
   python3 .
   ```

   The agent connects outbound to the server, emits `agent_connect`, and sends `agent_ping` every second. The server removes an agent after 10 seconds without a ping.

### Agent configuration reference

| Key | Meaning |
|-----|---------|
| `sicken_agent.server_addr` | IP or hostname of the machine running `sicken-agent_server` |
| `sicken_agent.server_port` | Socket.IO port (default `9999`) |
| `sicken_agent.kill_on_timeout` | If `true`, kill the process tree when `execute_command` times out |
| `terminal.cols` / `terminal.rows` | Virtual terminal size used by `pyte` for snapshots |

### Security notes for the agent

- The agent executes **arbitrary commands** as the user that runs it. Run it in a disposable VM, container, or lab network — never on a production host with sensitive data.
- The agent server does **not** perform a per-agent token handshake in the current code. `agent_server.secret` is the Flask session key, not an authentication token for agents. Treat the agent server as trusted-network only.
- Bind the agent server to a private interface or VPN address and restrict it with a firewall.

---

## Multiple instances

v3 replaces RabbitMQ queues with Redis Pub/Sub, so one machine can host several independent Sicken.ai instances.

- `sicken-concurrent` generates a `SICKEN_SESSION_UUID` per run and injects it into every worker.
- Event destinations and log channels are suffixed with that UUID (`sicken-events_<uuid>`, `logs_<uuid>`), so instances do not see each other's messages.
- Each instance has its own GUI window and its own worker processes.

Important caveats:

- **MongoDB data is shared** by default. All instances use the same `mongo.db` (`sicken`) and therefore see the same chats, profiles, memories, and logs. To separate data, give each instance a distinct `mongo.db` in every config.
- **Redis is shared** by default. The session UUID isolates event and log channels, so a shared Redis DB is fine. If you prefer stronger separation, use a different `redis.db` per instance.
- **PID file conflicts (future):** when daemonization is enabled in a later release, give each instance a distinct `daemon.pid_file` in `configs/sicken-concurrent.yaml`.
- **Port conflicts:** only one `sicken-agent_server` can bind a given `host:port`. Give each instance a different port, or share one agent server.

---

## Operations

### Where the logs are

| Log | Location |
|-----|----------|
| Supervisor log | `/opt/sicken_reloaded/logs/sicken-concurrent.log` |
| Worker logs (MongoDB) | `sicken.logs` collection |
| Worker logs (GUI) | **Logs** tab |
| Event routing metrics | `sicken.events_metrics` collection |

### Backup

Back up MongoDB and your configs:

```bash
mongodump --db sicken --out /backup/sicken-$(date +%F)
tar czf /backup/sicken-configs-$(date +%F).tar.gz /opt/sicken_reloaded/configs
```

Do not back up API keys into a public repository.

### Update

```bash
cd /opt/sicken_reloaded
sudo git pull
# Re-run the installer if dependencies changed
sudo bash install/install_debian_12.sh
# Compare configs with the new examples if keys were added or renamed
```

Restart Sicken.ai after updating. If a release changes `configs/events.yaml` or worker names, merge those changes manually — `git pull` will not overwrite your local config edits cleanly.

### Reset conversations and memory

```bash
# Delete all chats and messages
mongosh sicken --eval 'db.chats.drop(); db.chat_messages.drop()'

# Delete all profiles and memories
mongosh sicken --eval 'db.profiles.drop(); db.memories.drop()'

# Delete logs and event metrics
mongosh sicken --eval 'db.logs.drop(); db.events_metrics.drop()'
```

Stop Sicken.ai before dropping collections.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `ModuleNotFoundError: No module named 'wx'` | Dependencies installed for a different Python interpreter | Run `python3 -m pip install ...` with the interpreter that launches Sicken.ai, or re-run the installer |
| wxPython build fails or the VM freezes | Not enough RAM/CPU | Allocate at least 8 GB RAM and 2+ CPUs; retry |
| `redis.exceptions.ConnectionError` | Redis/Memurai is not running | Linux: `sudo systemctl start redis-server`; macOS: `brew services start redis`; Windows: start the Memurai service |
| `pymongo.errors.ServerSelectionTimeoutError` | MongoDB is not running or the host/port is wrong | Start MongoDB and check the `mongo:` block in **every** config |
| GUI opens but Sicken.ai never replies | No LLM worker enabled, bad API key, or a broken model name | Enable exactly one `*_llm_commands` worker; check the **Logs** tab and `logs/sicken-concurrent.log` |
| `No agents online` | `sicken-agent_server` is disabled or the agent cannot reach it | Set `enable: true`, check `server_addr`/`server_port`, and open the firewall |
| Agent connects but `execute_command` hangs | Long-running command or timeout too low | Increase `timeout`, or use `spawn_process` for interactive/long jobs |
| Screenshot is black or partial | WebKit compositing or the window is covered | Keep the window visible; `WEBKIT_DISABLE_COMPOSITING_MODE=1` is set automatically on Linux |
| `Permission denied` writing logs or screenshots | Directory ownership | `sudo chown -R "$USER":"$USER" /opt/sicken_reloaded/logs /opt/sicken_reloaded/files/screenshots` |
| Re-running loaders duplicates data | Loaders insert instead of upsert | Drop the target collections first, or use a fresh database |
| GUI shows "Exception occurred" | A worker hit an unhandled exception | Open the **Logs** tab, double-click the red row, and read the stack trace |
| `deepseek` returns tool-calling errors | The selected model does not support tools | Set `use_tools_calls: false`, or switch to a tool-capable model |

### Where to look first

1. `logs/sicken-concurrent.log` — supervisor startup and worker crashes.
2. **Logs** tab — live worker messages and stack traces.
3. `configs/sicken-concurrent_workers.yaml` — is the worker actually enabled?
4. `configs/sicken-paths.yaml` — does the project really live at `/opt/sicken_reloaded`?
5. `redis-cli ping` and `mongosh --eval 'db.runCommand({ ping: 1 })'` — are the backends alive?

---

## Security and privacy

Sicken.ai is a powerful local agent. Treat it accordingly.

- **Command execution:** the VM agent can run arbitrary commands as its OS user. Isolate it in a disposable VM or lab network.
- **Agent server exposure:** the current agent protocol has no per-agent token authentication. Do not expose port `9999` to the internet.
- **Redis and MongoDB:** the default configs have no passwords and bind to localhost. If you move them to another host, enable authentication and TLS, and restrict network access.
- **API keys:** stored in plaintext YAML. Set `chmod 600` on config files containing keys and keep them out of Git.
- **Cloud data flow:** DeepSeek receives your prompts, memories (if `include_memories: true`), and classification requests. Firecrawl receives search queries and scraped URLs. For a fully local setup, use `llama.cpp` and disable `sicken-classification` and `sicken-web_worker`.
- **Logs:** commands, stdout/stderr, and exception traces may contain secrets. Protect MongoDB and the log files.
- **Screenshots:** full chat captures may contain sensitive data. They are written to `files/screenshots/`.

---

## FAQ

**Does Sicken.ai work fully offline?**
Only partly. `llama.cpp` provides local inference, but `sicken-classification` uses DeepSeek and `sicken-web_worker` uses Firecrawl. Disable both for a fully local setup, and expect no memory classification or web tools.

**Can I use OpenAI, Anthropic, or another provider?**
v3 ships DeepSeek and `llama.cpp` workers only. Any OpenAI-compatible server can work through the `llamacpp` worker by changing `base_url` and `model`, but it is not officially supported.

**Where are my chats stored?**
MongoDB, database `sicken` (by default), collections `chats` and `chat_messages`.

**Where are memories stored?**
`profiles`, `memories`, `classification_groups`, and `classification_definitions`.

**How do I change the model?**
Set `sicken.model` in the active LLM worker config. For `llama.cpp`, the name must match what the server reports.

**How do I change the temperature?**
Set `sicken.temperature` in the active LLM worker config. Classification always uses temperature `0`.

**How do I stop Sicken.ai from remembering things?**
Disable the `sicken-classification` worker, or set `include_memories: false` in the active LLM config. Existing memories stay in MongoDB until you delete them.

**Can I run Sicken.ai on a headless server?**
The GUI worker needs a display. You can run the non-GUI workers headless, but the normal end-user experience is a desktop session. Use X11 forwarding, VNC, or a virtual display if necessary.

---

## Project structure

```text
/opt/sicken_reloaded/
├── __main__.py                 # Entry point — starts SickenConcurrent
├── agent/                      # VM Agent (Socket.IO client)
│   ├── __main__.py             # PTY terminal emulator + command executor
│   ├── config.yaml             # Agent configuration
│   ├── adisconfig/             # Bundled config loader
│   └── adislog/                # Bundled logging library
├── configs/                    # YAML configuration files
│   ├── sicken-concurrent.yaml
│   ├── sicken-concurrent_workers.yaml
│   ├── sicken-paths.yaml
│   ├── events.yaml
│   ├── redis.yaml
│   ├── sicken-events_redis.yaml
│   ├── sicken-gui.yaml
│   ├── sicken-agent_server.yaml
│   ├── sicken-deepseek_llm_commands.yaml
│   ├── sicken-llamacpp_llm_commands.yaml
│   ├── sicken-classification.yaml
│   ├── sicken-web_worker.yaml
│   ├── sicken-webinterface.yaml
│   └── sicken-log_worker.yaml
├── sicken_concurrent/          # Process manager (supervisor)
│   ├── __init__.py             # SickenConcurrent class
│   ├── workers_manager.py      # Worker lifecycle
│   ├── scheduler.py            # In-process task scheduler
│   ├── daemon.py               # Future daemonization support
│   ├── constants/
│   ├── adisconfig/
│   └── adislog/
├── workers/                    # Modular workers
│   ├── sicken-log_worker/
│   ├── sicken-events_redis/
│   ├── sicken-deepseek_llm_commands/
│   ├── sicken-llamacpp_llm_commands/
│   ├── sicken-gui/
│   ├── sicken-webinterface/  # Flask backend + browser frontend
│   ├── sicken-classification/
│   ├── sicken-agent_server/
│   ├── sicken-web_worker/
│   └── sicken-session_manager/ # Reserved stub
├── modules/                    # Shared Python modules
│   ├── sicken/
│   │   ├── DB/                 # Chats, profiles, memories, knowledge, classifications
│   │   ├── GUI/                # GUI frame, pages and icon.py (window icon)
│   │   ├── config/             # Config helpers
│   │   ├── events_redis/       # Redis Pub/Sub event bus
│   │   ├── knowledge/          # Knowledge base
│   │   ├── log/                # Redis log emitters and probes
│   │   ├── memories/           # Memory system
│   │   └── paths/              # Path resolution
│   └── adistools/              # Shared tooling
├── files/sicken/               # Static assets
│   ├── classifications.yaml    # Memory classification definitions
│   ├── knowledge.yaml          # Knowledge base data (intentionally empty in v3)
│   ├── commands_help.yaml      # Legacy command help (unused in v3)
│   └── views/gui/chat.view     # Chat HTML template
├── tools/                      # Utility scripts
│   ├── load_classifications.py
│   └── load_knowledge.py
├── install/                    # Installation scripts
│   ├── install_debian_12.sh
│   ├── install_debian_13.sh
│   ├── install_astra_1.8.sh
│   ├── install_macos.sh
│   ├── install_windows11.sh
│   └── readme.md
├── docs/                       # Additional documentation
│   ├── README.md               # Documentation index
│   ├── diagrams/               # Architecture diagrams (legacy)
│   ├── img/
│   ├── installation_debian_12.md
│   └── installation_macos.md
├── logs/                       # Application logs
├── files/screenshots/          # GUI chat screenshots
└── systemd/                    # Legacy systemd template
    └── sicken.service
```

---

## Dependencies

### Runtime

- **Python 3.11+** with `numpy`, `openai`, `eventlet`, `flask`, `flask-socketio`, `python-socketio`, `psutil`, `tabulate`, `colored`, `pymongo`, `pyyaml`, `websockets`, `websocket-client`, `wxpython`, `mistune`, `firecrawl`, `redis`
- **VM Agent** additionally needs `pyte`, `python-socketio`, `colored`, and `tabulate` (the bundled `adislog` imports `colored` and uses `tabulate` for its table backend)
- **MongoDB 8.0**
- **Redis 7+** (or **Memurai** on Windows)

### Python packages by component

| Component | Packages |
|-----------|----------|
| Supervisor | `pyyaml`, `colored`, `psutil` |
| Event bus / logs | `redis`, `pymongo`, `pyyaml` |
| LLM workers | `openai`, `redis`, `pymongo`, `pyyaml` |
| GUI | `wxpython`, `mistune` |
| Agent server | `flask`, `flask-socketio`, `eventlet`, `python-socketio` |
| Web worker | `firecrawl` |
| VM Agent | `python-socketio`, `pyte`, `psutil`, `colored`, `tabulate` |

---


---

## Achievements

| League | Date | Place |
|--------|------|-------|
| 🥉 **Bronze** | April 20, 2026 | **1st** on TryHackMe |
| 🥈 **Silver** | April 27, 2026 | **1st** on TryHackMe |
| 🥇 **Golden** | May 4, 2026 | **1st** on TryHackMe |

Sicken.ai competed and won **three consecutive TryHackMe leagues**.

---

## Demo videos

| | | |
|:---:|:---:|:---:|
| [![Video 1](https://img.youtube.com/vi/cwjDW99yS5U/0.jpg)](https://www.youtube.com/watch?v=cwjDW99yS5U) | [![Video 2](https://img.youtube.com/vi/FZUz16MBOMM/0.jpg)](https://www.youtube.com/watch?v=FZUz16MBOMM) | [![Video 3](https://img.youtube.com/vi/d4FViSgLyCI/0.jpg)](https://www.youtube.com/watch?v=d4FViSgLyCI) |
| [![Video 4](https://img.youtube.com/vi/NF8PHVxOCcE/0.jpg)](https://www.youtube.com/watch?v=NF8PHVxOCcE) | [![Video 5](https://img.youtube.com/vi/YxmQ3sJWp4Q/0.jpg)](https://www.youtube.com/watch?v=YxmQ3sJWp4Q) | [![Video 6](https://img.youtube.com/vi/ABzlS1dK3RY/0.jpg)](https://www.youtube.com/watch?v=ABzlS1dK3RY) |
| [![Video 7](https://img.youtube.com/vi/q7B6ed3dzgo/0.jpg)](https://www.youtube.com/watch?v=q7B6ed3dzgo) | [![Video 8](https://img.youtube.com/vi/x8zqPQhl_AY/0.jpg)](https://www.youtube.com/watch?v=x8zqPQhl_AY) | [![Video 9](https://img.youtube.com/vi/1IxvRef8ONg/0.jpg)](https://www.youtube.com/watch?v=1IxvRef8ONg) |
| [![Video 10](https://img.youtube.com/vi/XZCfM8WMTpY/0.jpg)](https://www.youtube.com/watch?v=XZCfM8WMTpY) | [![Video 11](https://img.youtube.com/vi/-KiWwlaFSB8/0.jpg)](https://www.youtube.com/watch?v=-KiWwlaFSB8) | [![Video 12](https://img.youtube.com/vi/L_fhyy7_cC0/0.jpg)](https://www.youtube.com/watch?v=L_fhyy7_cC0) |
| [![Video 13](https://img.youtube.com/vi/R32qCdirY0Q/0.jpg)](https://www.youtube.com/watch?v=R32qCdirY0Q) | [![Video 14](https://img.youtube.com/vi/csZaeHXelew/0.jpg)](https://www.youtube.com/watch?v=csZaeHXelew) | [![Video 15](https://img.youtube.com/vi/70b49_JuV0A/0.jpg)](https://www.youtube.com/watch?v=70b49_JuV0A) |
| [![Video 16](https://img.youtube.com/vi/XYsKSbxBzCw/0.jpg)](https://www.youtube.com/watch?v=XYsKSbxBzCw) | [![Video 17](https://img.youtube.com/vi/oCNRJKvZh8U/0.jpg)](https://www.youtube.com/watch?v=oCNRJKvZh8U) | [![Video 18](https://img.youtube.com/vi/HqM2EizVSCs/0.jpg)](https://www.youtube.com/watch?v=HqM2EizVSCs) |
| [![Video 19](https://img.youtube.com/vi/dKAFL-RSBk4/0.jpg)](https://www.youtube.com/watch?v=dKAFL-RSBk4) | [![Video 20](https://img.youtube.com/vi/bMa2iOfs5V4/0.jpg)](https://www.youtube.com/watch?v=bMa2iOfs5V4) | [![Video 21](https://img.youtube.com/vi/rZoyxQqLn0k/0.jpg)](https://www.youtube.com/watch?v=rZoyxQqLn0k) |
| [![Video 22](https://img.youtube.com/vi/6GqASKLQUC8/0.jpg)](https://www.youtube.com/watch?v=6GqASKLQUC8) | | |

---

## Author

**Adrian Chojnicki**

- GitHub: [@achojnicki](https://github.com/achojnicki)
- X/Twitter: [@sicken_ai](https://x.com/sicken_ai)
- Website: [sicken.ai](https://sicken.ai)

---

## Support

If you like Sicken.ai, consider buying me a coffee!

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X8X71FY43J)

---

## License

This project is proprietary software. All rights reserved.

---

<p align="center"><i>"I'm not just an AI — I'm <b>Sicken.ai</b>. 💀⚡"</i></p>
