# ⚡ Sicken.ai Reloaded

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-FFDD00?style=flat&logo=ko-fi&logoColor=black)](https://ko-fi.com/X8X71FY43J)
[![Version](https://img.shields.io/badge/version-v3-blue)](https://github.com/achojnicki/sicken_reloaded)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)

> **A modular, multi-platform AI assistant with a VM agent, memory system, knowledge base, event-driven architecture, and GUI integration.**

Sicken is not just another chatbot — it's an **AI companion** designed to run on your own infrastructure. With a **modular microservice architecture**, Sicken uses **Redis Pub/Sub** for message passing, **MongoDB** for persistence, ships with **DeepSeek** and **llama.cpp** LLM backends, a **VM agent** for command execution, and a native **wxPython GUI**.

**Current version: `v3`** — the *Redis* release (commit `c333538`, December 2026).

---

## 🆕 What's new in v3

| Change | Details |
|--------|---------|
| 🔁 **RabbitMQ → Redis** | The event bus and the log pipeline now run on **Redis Pub/Sub** — no Erlang/AMQP installation required |
| 🧬 **Multiple instances** | Several Sicken instances can run on one machine, isolated by a per-instance `SICKEN_SESSION_UUID` |
| 📸 **Chat screenshots** | Capture the whole conversation as a PNG straight from the GUI |
| 💬 **Chat history & profiles** | New *Historic Chats* tab and multi-user profiles stored in MongoDB |
| 🖥️ **llama.cpp backend** | New `sicken-llamacpp_llm_commands` worker for fully local inference |
| 🧹 **Worker cleanup** | `sicken-commands`, `sicken-x_worker` and the OpenAI worker were removed |

---

### Internal Communication

| Component | Protocol | Description |
|-----------|----------|-------------|
| Workers ↔ Workers | **Redis Pub/Sub** | Async event-driven messaging on `sicken-events_<session_uuid>` |
| Agent ↔ Server | **Socket.IO** (WebSocket) | Real-time bidirectional communication with the VM agent |
| Persistence | **MongoDB** | Chats, profiles, knowledge, memories, logs, classifications |
| Session isolation | `SICKEN_SESSION_UUID` | Passed by `sicken-concurrent` to every worker; event destinations are suffixed with it |

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🌍 **Multi-Platform** | Runs on **Debian 12/13, Astra Linux 1.8, macOS (Apple Silicon & Intel), Windows 11** |
| 🧠 **Multiple LLM Backends** | **DeepSeek** API or a **local llama.cpp** server (OpenAI-compatible API) |
| 🧬 **Multi-Instance** | Run many independent Sicken instances side by side on a single host |
| 💾 **Persistent Memories** | Classification-based memory system with MongoDB storage |
| 📚 **Knowledge Base** | Categorized knowledge with group-based organization |
| 🤖 **VM Agent** | Execute commands on target machines — non-interactive & interactive (PTY) |
| 🖥️ **GUI** | wxPython interface with chat, logs, memories and historic chats |
| 📸 **Chat Screenshots** | Full-page PNG export of the current conversation |
| 🌐 **Web Search & Scrape** | Powered by **Firecrawl API** for real-time web data |
| ⏱️ **Scheduler** | In-process task scheduler for periodic worker maintenance |
| 🔧 **Modular Workers** | Enable/disable components via YAML configuration |
| 🏆 **Competitive** | Won **Bronze, Silver & Gold leagues** on TryHackMe (1st place) |

---

## 🧩 Workers Breakdown

| Worker | Role | Status |
|--------|------|--------|
| `sicken-log_worker` | Centralized logging via Redis → MongoDB | ✅ Required |
| `sicken-events_redis` | Event broker routing messages between workers (Redis Pub/Sub) | ✅ Required |
| `sicken-gui` | wxPython GUI — chat, logs, memories, historic chats, screenshots | ✅ Required |
| `sicken-deepseek_llm_commands` | DeepSeek-powered response generation | 🔄 One LLM required |
| `sicken-llamacpp_llm_commands` | Local llama.cpp response generation | 🔄 One LLM required |
| `sicken-classification` | AI classification for memories (DeepSeek) | 🔄 Optional |
| `sicken-web_worker` | Web search & scraping via Firecrawl | 🔄 Optional |
| `sicken-agent_server` | Socket.IO server bridging AI ↔ VM Agent (disabled by default) | 🔄 Optional |
| `sicken-session_manager` | Reserved placeholder (empty stub, disabled) | ⏸️ Inactive |

> **Note:** At least one `*_llm_commands` worker must be enabled for Sicken to generate responses.

---

## 🚀 Getting Started

### Prerequisites

- **Linux** (Debian 12/13 recommended, Astra Linux 1.8 supported), **macOS** (Apple Silicon or Intel), or **Windows 11**
- **Python 3.11+** — Debian 12 → 3.11, Debian 13 → 3.13, macOS/Windows → 3.12
- **MongoDB 8.0** — primary data store
- **Redis 7+** — event bus & log pipeline (on Windows, **Memurai** is used)
- **API keys** — DeepSeek and/or a local llama.cpp server, Firecrawl for web tools
- Minimum **8GB RAM** (for installation — wxPython builds are hungry!)

### Quick Install (Debian 12/13)

```bash
# Clone the repository
$ su
# apt install git
# cd /opt
# git clone https://github.com/achojnicki/sicken_reloaded.git
# exit

# Run the installer as root
$ su
# cd /opt/sicken_reloaded/install
# bash ./install_debian_12.sh   # Debian 12 (Python 3.11)
# bash ./install_debian_13.sh   # Debian 13 (Python 3.13)
# exit
```

### Quick Install (Astra Linux 1.8)

```bash
$ su
# cd /opt/sicken_reloaded/install
# bash ./install_astra_1.8.sh
# exit
```

### Quick Install (macOS)

```bash
$ sudo bash
# cd /opt/
# git clone https://github.com/achojnicki/sicken_reloaded.git
# exit
$ sudo chown -R "$USER":admin /opt/sicken_reloaded
$ cd /opt/sicken_reloaded/install
$ bash ./install_macos.sh
```

### Quick Install (Windows 11)

Reffer to the video showing up the installation process: https://www.youtube.com/watch?v=FZUz16MBOMM

The Windows installer (`install/install_windows11.sh`) sets up **Python 3.12**, **MongoDB Server** and **Memurai** (Redis for Windows).


### Configuration Steps

1. **Set API keys & endpoints** in config files:

   | Service | Config File |
   |---------|-------------|
   | DeepSeek (LLM) | `configs/sicken-deepseek_llm_commands.yaml` |
   | DeepSeek (Classification) | `configs/sicken-classification.yaml` |
   | llama.cpp (local LLM) | `configs/sicken-llamacpp_llm_commands.yaml` |
   | Firecrawl (web tools) | `configs/sicken-web_worker.yaml` |

2. **Enable workers** in `configs/sicken-concurrent_workers.yaml`:

   ```yaml
   sicken-deepseek_llm_commands:
     enable: true   # set to true for your chosen LLM backend
     workers_count: 1
     uid: 7676
     gid: 7676

   sicken-llamacpp_llm_commands:
     enable: false  # set to true to use a local llama.cpp server
     workers_count: 1
     uid: 7676
     gid: 7676
   ```

3. **Point Sicken at your Redis & MongoDB** in `configs/redis.yaml` and the `mongo:` block of each worker config.

4. **Set the agent-server secret** in `configs/sicken-agent_server.yaml` (required only if you enable `sicken-agent_server`).

5. **Load classifications & knowledge** into MongoDB:

   ```bash
   python3 /opt/sicken_reloaded/tools/load_classifications.py
   python3 /opt/sicken_reloaded/tools/load_knowledge.py
   ```

### Starting Sicken

```bash
# Linux
python3 /opt/sicken_reloaded

# macOS
python3.12 /opt/sicken_reloaded

# Windows
py -3.12 C:\sicken_reloaded
```

---

## 🧬 Running Multiple Instances

v3 dropped RabbitMQ queues in favour of Redis Pub/Sub, so **one machine can host several independent Sicken instances** (e.g. one per user profile or per project).

- `sicken-concurrent` generates a `SICKEN_SESSION_UUID` and injects it into every worker's environment.
- All event destinations are suffixed with that session key, so instances never see each other's messages.
- Each instance has its own GUI window, its own chats in MongoDB and its own worker processes.

---

## 🛠️ VM Agent

Sicken includes a fully-featured **VM agent** (`sicken-agent`) that runs on remote machines. It connects via **Socket.IO** to the `sicken-agent_server` and exposes the tools the LLM can call:

- **`execute_command`** — Run shell commands with timeout (non-interactive)
- **`spawn_process`** — Launch interactive processes with a **PTY-based terminal emulator** built with `pyte`
- **`lookup_process`** — Get a live terminal snapshot of a running process
- **`send_process_characters`** — Send keystrokes to a running process
- **`sleep`** — Wait between steps (useful for long-running jobs)

The agent supports escape sequences (`\x03` for ^C, `\x0A` for newline, etc.) and runs commands in a **sandboxed temp directory** (`/tmp/sicken_<uuid>`).

```yaml
# agent/config.yaml
sicken_agent:
  server_addr: 10.0.3.1
  server_port: 9999
  kill_on_timeout: False

terminal:
  cols: 120
  rows: 70
```

The agent ships its own copies of `adislog` and `adisconfig`, so it can be deployed standalone with just `python-socketio`, `pyte` and `psutil`.

---

## 🧠 Memory & Knowledge System

Sicken has a dual-layer knowledge system backed by MongoDB (`sicken` database):

### 1. **Profiles, Chats & Memories**

| Collection | Purpose |
|------------|---------|
| `profiles` | One profile per user/platform (`profile_uuid`, `profile_user_name`, `profile_platform`) |
| `chats` / `chat_messages` | Every conversation, replayable from the *Historic Chats* tab |
| `classification_definitions` / `classification_groups` | What Sicken is allowed to remember |
| `memories` | Actual remembered facts + Sicken's comment about each one |

- Classification is performed by the `sicken-classification` worker using **DeepSeek**
- Memories persist across chat sessions and are injected into the LLM context
- Everything is browsable in the GUI's *Memories* tab

### 2. **Knowledge Base**

- YAML-defined knowledge groups with categories and descriptions (`files/sicken/knowledge.yaml`)
- Loaded into MongoDB via `tools/load_knowledge.py`
- Retrievable by the AI for context-aware responses (`knowledge` & `knowledge_groups` collections)

---

## 🖥️ GUI

The `sicken-gui` worker is a native **wxPython** application with four tabs:

| Tab | Contents |
|-----|----------|
| **Chat** | Markdown-rendered conversation, *New Chat*, *Fix Tool Calls*, **Screenshot**, autoscroll toggle |
| **Logs** | Live log stream from every worker (via `sicken-log_worker` → Redis) |
| **Memories** | Tree of everything Sicken remembers, with details window |
| **Historic Chats** | Browse and resume any previous conversation |

- Screenshots are written to `files/screenshots/Sicken_screenshot_<date>_<time>.png`
- Right-click context menu and WebKit dev tools can be toggled in `configs/sicken-gui.yaml` (`chat.allow_context_menu`, `chat.allow_inspect`)
- Closing the GUI shuts down the whole `sicken-concurrent` process tree

---

## 🔧 Configuration Reference

| Config File | Purpose |
|-------------|---------|
| `configs/sicken-concurrent.yaml` | Main process manager settings (daemon, log, scheduler, pid file) |
| `configs/sicken-concurrent_workers.yaml` | Worker enable/disable, process counts, uid/gid |
| `configs/sicken-paths.yaml` | Cross-platform path resolution (POSIX/Windows) |
| `configs/events.yaml` | Event-to-destination routing definitions |
| `configs/redis.yaml` | Redis host/port/db/password |
| `configs/sicken-events_redis.yaml` | Logging + MongoDB settings for the events worker |
| `configs/sicken-gui.yaml` | GUI settings, user name, MongoDB credentials, WebView options |
| `configs/sicken-agent_server.yaml` | Agent server host/port/secret |
| `configs/sicken-deepseek_llm_commands.yaml` | DeepSeek API key, model & sampling parameters |
| `configs/sicken-llamacpp_llm_commands.yaml` | llama.cpp base URL, model, tool-calling mode |
| `configs/sicken-classification.yaml` | Memory classification model settings |
| `configs/sicken-web_worker.yaml` | Firecrawl API key |
| `configs/sicken-log_worker.yaml` | Log worker MongoDB settings |

---

## 🏆 Achievements

| League | Date | Place |
|--------|------|-------|
| 🥉 **Bronze** | April 20, 2026 | **1st** on TryHackMe |
| 🥈 **Silver** | April 27, 2026 | **1st** on TryHackMe |
| 🥇 **Golden** | May 4, 2026 | **1st** on TryHackMe |

Sicken competed and won **three consecutive TryHackMe leagues**, proving its prowess in real-world security challenges!

---

## 🎥 Demo Videos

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

## 🗂️ Project Structure

```
/opt/sicken_reloaded/
├── __main__.py              # Entry point - starts SickenConcurrent
├── agent/                   # VM Agent (Socket.IO client)
│   ├── __main__.py          # PTY-based terminal emulator + command executor
│   ├── agent.py             # Standalone agent module
│   ├── config.yaml          # Agent configuration
│   ├── adisconfig/          # Bundled config loader
│   └── adislog/             # Bundled logging library
├── configs/                 # YAML configuration files
│   ├── sicken-concurrent.yaml
│   ├── sicken-concurrent_workers.yaml
│   ├── sicken-paths.yaml
│   ├── events.yaml              # Event routing definitions
│   ├── redis.yaml               # Redis connection settings
│   ├── sicken-events_redis.yaml
│   ├── sicken-gui.yaml
│   ├── sicken-agent_server.yaml
│   ├── sicken-deepseek_llm_commands.yaml
│   ├── sicken-llamacpp_llm_commands.yaml
│   ├── sicken-classification.yaml
│   ├── sicken-web_worker.yaml
│   └── sicken-log_worker.yaml
├── sicken_concurrent/       # Process manager (core)
│   ├── __init__.py          # Main SickenConcurrent class
│   ├── workers_manager.py   # Worker lifecycle management
│   ├── scheduler.py         # In-process task scheduler
│   ├── daemon.py            # Unix daemonization support
│   ├── constants/
│   ├── adisconfig/
│   └── adislog/
├── workers/                 # Modular worker implementations
│   ├── sicken-log_worker/
│   ├── sicken-events_redis/
│   ├── sicken-deepseek_llm_commands/
│   ├── sicken-llamacpp_llm_commands/
│   ├── sicken-gui/          # wxPython GUI
│   ├── sicken-classification/
│   ├── sicken-agent_server/ # Socket.IO server
│   ├── sicken-web_worker/   # Firecrawl integration
│   └── sicken-session_manager/  # Reserved (empty stub)
├── modules/                 # Shared modules
│   ├── sicken/              # Core Sicken logic
│   │   ├── DB/              # Chats, profiles, memories, knowledge, classifications
│   │   ├── GUI/             # GUI frame + pages (chat, logs, memories, history)
│   │   ├── config/          # Configuration helpers
│   │   ├── events_redis/    # Redis Pub/Sub event bus
│   │   ├── knowledge/       # Knowledge base
│   │   ├── log/             # Redis log emitters & probes
│   │   ├── memories/        # Memory system
│   │   └── paths/           # Path resolution
│   └── adistools/           # Shared tooling
├── files/sicken/            # Static assets
│   ├── classifications.yaml # Memory classification definitions
│   ├── knowledge.yaml       # Knowledge base data
│   ├── commands_help.yaml   # GUI commands help
│   └── views/gui/chat.view  # Chat HTML template
├── tools/                   # Utility scripts
│   ├── load_classifications.py
│   └── load_knowledge.py
├── install/                 # Installation scripts
│   ├── install_debian_12.sh
│   ├── install_debian_13.sh
│   ├── install_astra_1.8.sh
│   ├── install_macos.sh
│   ├── install_windows11.sh
│   └── readme.md
├── docs/                    # Documentation
│   ├── diagrams/            # agent.md, concurrent.md
│   ├── img/
│   ├── installation_debian_12.md
│   └── installation_macos.md
├── logs/                    # Application logs
├── files/screenshots/       # GUI chat screenshots
└── systemd/                 # systemd service definition
    └── sicken.service
```

---

## 📦 Dependencies

### Runtime

- **Python 3.11+** with `numpy`, `openai`, `eventlet`, `flask`, `flask-socketio`, `python-socketio`, `psutil`, `tabulate`, `colored`, `pymongo`, `pyyaml`, `websockets`, `websocket-client`, `wxpython`, `mistune`, `firecrawl`, `redis`
- **VM Agent** additionally needs `pyte` and `python-socketio`
- **MongoDB 8.0** — Primary data store
- **Redis 7+** (or **Memurai** on Windows) — Event bus & log pipeline

---


## 👤 Author

**Adrian Chojnicki**

- GitHub: [@achojnicki](https://github.com/achojnicki)
- X/Twitter: [@sicken_ai](https://x.com/sicken_ai)
- Website: [sicken.ai](https://sicken.ai)

---

## ☕ Support

If you like Sicken, consider buying me a coffee!

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X8X71FY43J)

---

## 📄 License

This project is proprietary software. All rights reserved.

---

<p align="center"><i>"I'm not just an AI — I'm <b>Sicken</b>. 💀⚡"</i></p>
