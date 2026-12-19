# Installing Sicken.ai on macOS

> **This is a platform-specific supplement.** For the full end-user guide — configuration, GUI usage, agent setup, troubleshooting — see the repository [`README.md`](../readme.md).

## Requirements

- macOS (tested on Sonoma and Sequoia)
- **Apple Silicon or Intel** — see the Homebrew path note below
- [Homebrew](https://brew.sh/) installed
- At least **8 GB RAM** (wxPython build)
- A DeepSeek API key **or** a running `llama.cpp` server with an OpenAI-compatible endpoint

## Install

1. **Clone the repository to `/opt/sicken_reloaded`:**

   ```bash
   sudo bash
   cd /opt/
   git clone https://github.com/achojnicki/sicken_reloaded.git
   exit
   sudo chown -R "$USER":admin /opt/sicken_reloaded
   ```

2. **Run the macOS installer:**

   ```bash
   cd /opt/sicken_reloaded/install
   bash ./install_macos.sh
   ```

   The installer installs Python 3.12, wxPython and the other Python packages, MongoDB Community 8.0, and Redis. It starts both services with `brew services`.

   > 🍎 **Intel Macs:** the script does not detect the CPU architecture. It simply calls `/opt/homebrew/bin/python3.12`, which is the Homebrew prefix used on Apple Silicon. On an Intel Mac, edit `install_macos.sh` and replace that path with `/usr/local/bin/python3.12`.

3. **Set your API key(s):**

   | Service | File | Key |
   |---------|------|-----|
   | DeepSeek (chat) | `configs/sicken-deepseek_llm_commands.yaml` | `deepseek.api_key` |
   | DeepSeek (classification) | `configs/sicken-classification.yaml` | `deepseek.api_key` |
   | Firecrawl (optional) | `configs/sicken-web_worker.yaml` | `firecrawl.api_key` |
   | `llama.cpp` (optional) | `configs/sicken-llamacpp_llm_commands.yaml` | `llamacpp.base_url` and `llamacpp.api_key` |

   Match `user.username` in `configs/sicken-gui.yaml` with `user.admin_username` in the active LLM config.

4. **Enable exactly one LLM worker** in `configs/sicken-concurrent_workers.yaml` (DeepSeek by default; set `sicken-llamacpp_llm_commands.enable: true` and disable the DeepSeek worker to go local).

5. **Load the memory classifications:**

   ```bash
   python3.12 /opt/sicken_reloaded/tools/load_memories.py   # older checkouts: load_classifications.py
   ```

6. **Start Sicken.ai:**

   ```bash
   # Apple Silicon
   python3.12 /opt/sicken_reloaded

   # Intel
   /usr/local/bin/python3.12 /opt/sicken_reloaded
   ```

## Verify

```bash
brew services list
redis-cli ping
mongosh --quiet --eval 'db.runCommand({ ping: 1 })'
python3.12 -c "import wx, redis, pymongo, openai, socketio, yaml; print('OK')"
```

## Common problems

| Problem | Fix |
|---------|-----|
| Installer cannot find `python3.12` | On Intel, change the Homebrew path in `install_macos.sh` to `/usr/local/bin/python3.12`. |
| wxPython build fails | Ensure the Xcode command-line tools are installed (`xcode-select --install`) and enough RAM is available. |
| MongoDB/Redis not running | `brew services start mongodb-community@8.0` and `brew services start redis`. |
| `No module named 'wx'` | Install with the same `python3.12` that launches Sicken.ai. |
| GUI does not open | Launch Sicken.ai from a Terminal inside your macOS desktop session, not over SSH. |

For everything else, see the root [`README.md`](../readme.md).
