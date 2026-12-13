# Installation notes

> **For the full end-user guide, see [`../readme.md`](../readme.md).** This file only covers installer-specific caveats.

## Before running an installer

- Install Sicken to `/opt/sicken_reloaded` on Linux/macOS or `C:\sicken_reloaded` on Windows. The application resolves most paths from `configs/sicken-paths.yaml`, but the installers and several tools assume these default locations.
- Run the installer as **root** (Linux) or **Administrator** (Windows).
- Run Sicken itself as your **normal desktop user** — the wxPython GUI needs access to your graphical session.

## RAM and CPU

When installing in a virtual machine, allocate **at least 8 GB RAM** and **2+ CPUs**. wxPython may be built from source during installation; it is memory-hungry and can fail or take a very long time on undersized VMs. Adding swap helps if you cannot add RAM.

## Supported installers

| Script | Target |
|--------|--------|
| `install_debian_12.sh` | Debian 12 (Python 3.11) |
| `install_debian_13.sh` | Debian 13 (Python 3.13) |
| `install_astra_1.8.sh` | Astra Linux 1.8 (same dependency set as Debian 12) |
| `install_macos.sh` | macOS (hardcodes the Apple Silicon Homebrew Python path; see the Intel note in the root README) |
| `install_windows11.sh` | Windows 11 (Python 3.12, MongoDB, Memurai) |

## Installer notes

- The macOS installer calls `/opt/homebrew/bin/python3.12`; on Intel Macs, change it to `/usr/local/bin/python3.12`.

> ⚠️ Installers may lag behind the current dependency set. If a package import fails after installation, install the missing package with the same Python interpreter that launches Sicken.
