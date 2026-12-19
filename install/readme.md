# Installation notes

> **For the full end-user guide, see [`../readme.md`](../readme.md).** This file only covers installer-specific caveats.

## Before running an installer

- Install Sicken.ai to `/opt/sicken_reloaded` on Linux/macOS or `C:\sicken_reloaded` on Windows. The application resolves most paths from `configs/sicken-paths.yaml`, but the installers and several tools assume these default locations.
- Run the installer as **root** (Linux) or **Administrator** (Windows).
- Run Sicken.ai itself as your **normal desktop user** — the wxPython GUI needs access to your graphical session.

## RAM and CPU

When installing in a virtual machine, allocate **at least 8 GB RAM** and **2+ CPUs**. wxPython may be built from source during installation; it is memory-hungry and can fail or take a very long time on undersized VMs. Adding swap helps if you cannot add RAM.

## Supported installers

| Script | Target |
|--------|--------|
| `install_debian_12.sh` | Debian 12 (Python 3.11) |
| `install_debian_13.sh` | Debian 13 (Python 3.13) |
| `install_debian_13_nowx.sh` | Debian 13 (Python 3.13) — web interface only, **no wxPython** (lighter; skips wxPython build deps and the wxPython pip package, so the desktop GUI worker will not run) |
| `install_astra_1.8.sh` | Astra Linux 1.8 (same dependency set as Debian 12) |
| `install_macos_apple_silicon.sh` | macOS Apple Silicon |
| `install_macos_intel.sh` | macOS Intel |
| `install_windows11.sh` | Windows 11 (Python 3.12, MongoDB, Memurai) |

## Installing the VM Agent as a systemd service

`install_sicken_agent_service.sh` is not an installer for Sicken.ai itself - it
installs the **VM Agent** (`sicken-agent`) on a target machine as a systemd
service. It copies the `agent/` directory to `/opt/sicken_reloaded/agent`
(keeping an existing `config.yaml`), installs `systemd/sicken-agent.service` in
`/etc/systemd/system/`, enables it and starts it. See the "VM Agent" section of
[`../readme.md`](../readme.md) for the details.
