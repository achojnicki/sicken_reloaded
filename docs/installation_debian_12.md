# Installing Sicken.ai on Debian 12

> **This is a platform-specific supplement.** For the full end-user guide — configuration, GUI usage, agent setup, troubleshooting — see the repository [`README.md`](../readme.md).

## Requirements

- Debian 12 (Bookworm), AMD64
- At least **8 GB RAM** and **2 CPUs** (the wxPython build is memory-hungry)
- A DeepSeek API key **or** a running `llama.cpp` server with an OpenAI-compatible endpoint
- MongoDB 8.0 and Redis 7+ (the installer sets both up)

## Install

1. **Clone the repository to `/opt/sicken_reloaded`:**

   ```bash
   su
   apt install git
   cd /opt
   git clone https://github.com/achojnicki/sicken_reloaded.git
   exit
   ```

2. **Run the Debian 12 installer as root:**

   ```bash
   su
   cd /opt/sicken_reloaded/install
   bash ./install_debian_12.sh
   exit
   ```

   The installer installs Python 3.11, GTK/WebKit build dependencies, wxPython and the other Python packages, MongoDB 8.0, and Redis. It also creates `logs/` and `files/screenshots/`.

3. **Set your API key(s).** At minimum, configure the backend you intend to use:

   | Service | File | Key |
   |---------|------|-----|
   | DeepSeek (chat) | `configs/sicken-deepseek_llm_commands.yaml` | `deepseek.api_key` |
   | DeepSeek (classification) | `configs/sicken-classification.yaml` | `deepseek.api_key` |
   | Firecrawl (optional) | `configs/sicken-web_worker.yaml` | `firecrawl.api_key` |
   | `llama.cpp` (optional) | `configs/sicken-llamacpp_llm_commands.yaml` | `llamacpp.base_url` and `llamacpp.api_key` |

   Also set `user.username` in `configs/sicken-gui.yaml` and `user.admin_username` in the active LLM config to the same value.

4. **Enable exactly one LLM worker** in `configs/sicken-concurrent_workers.yaml`. The default is DeepSeek:

   ```yaml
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

5. **Load the memory classifications:**

   ```bash
   python3 /opt/sicken_reloaded/tools/load_memories.py   # older checkouts: load_classifications.py
   ```

6. **Start Sicken.ai from your desktop session:**

   ```bash
   python3 /opt/sicken_reloaded
   ```

   Do not run Sicken.ai as root unless you have a specific reason. The GUI needs access to your X11/Wayland session.

## Verify

```bash
redis-cli ping
mongosh --quiet --eval 'db.runCommand({ ping: 1 })'
python3 -c "import wx, redis, pymongo, openai, socketio, yaml; print('OK')"
```

All three commands should succeed before you start Sicken.ai.

## Common problems

| Problem | Fix |
|---------|-----|
| `No module named 'wx'` | The installer used a different interpreter. Re-run it or install wxPython with the interpreter that launches Sicken.ai. |
| wxPython build runs out of memory | Add RAM/swap and retry. 8 GB is the practical minimum. |
| MongoDB connection error | `sudo systemctl status mongod` and check the `mongo:` block in every config. |
| Redis connection error | `sudo systemctl status redis-server` and check `configs/redis.yaml`. |
| No reply in the GUI | One LLM worker must be enabled and its API key must be valid. Check the **Logs** tab. |

For everything else, see the root [`README.md`](../readme.md).
