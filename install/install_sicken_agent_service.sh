#!/bin/bash
#
# Installs the Sicken.ai VM Agent (sicken-agent) as a systemd service.
#
# Usage (as root):
#   ./install_sicken_agent_service.sh
#
# What it does:
#   1. copies the agent (`__main__.py`, `agent.py`, `adisconfig`, `adislog`) to
#      /opt/sicken_reloaded/agent (an existing config.yaml is kept),
#   2. copies systemd/sicken-agent.service to /etc/systemd/system/,
#   3. enables and (re)starts the sicken-agent service.
#
# Before (or after) running this script set the agent server address and port in
# /opt/sicken_reloaded/agent/config.yaml, then:
#   systemctl restart sicken-agent
#
# Logs:
#   journalctl -u sicken-agent -f
#

red='\033[0;31m'
green='\033[0;32m'
nc='\033[0m'
bold='\033[1m'

print() {
	echo -e ${bold}$*${nc}
}

ok() {
	echo -e "  ${green}$*${nc}"
}

fail() {
	echo -e "  ${red}$*${nc}"
}

INSTALL_DIRECTORY=/opt/sicken_reloaded/agent
SERVICE_NAME=sicken-agent.service
SERVICE_DESTINATION=/etc/systemd/system/${SERVICE_NAME}

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPOSITORY_DIRECTORY="$(dirname "${SCRIPT_DIRECTORY}")"
AGENT_SOURCE_DIRECTORY="${REPOSITORY_DIRECTORY}/agent"
SYSTEMD_SOURCE_FILE="${REPOSITORY_DIRECTORY}/systemd/${SERVICE_NAME}"

if [ "${EUID}" -ne 0 ]; then
	print "This script must be run as root. Exitting"
	exit 1
fi

if ! command -v systemctl > /dev/null 2>&1; then
	print "systemctl was not found - this script requires systemd. Exitting"
	exit 1
fi

if [ ! -f "${AGENT_SOURCE_DIRECTORY}/__main__.py" ]; then
	print "The agent sources were not found in ${AGENT_SOURCE_DIRECTORY}. Exitting"
	exit 1
fi

if [ ! -f "${SYSTEMD_SOURCE_FILE}" ]; then
	print "The systemd unit ${SYSTEMD_SOURCE_FILE} was not found. Exitting"
	exit 1
fi

print "Installing sicken-agent to ${INSTALL_DIRECTORY}"
mkdir -p "${INSTALL_DIRECTORY}"
cp "${AGENT_SOURCE_DIRECTORY}/__main__.py" "${INSTALL_DIRECTORY}/__main__.py"
cp "${AGENT_SOURCE_DIRECTORY}/agent.py" "${INSTALL_DIRECTORY}/agent.py"
cp -r "${AGENT_SOURCE_DIRECTORY}/adisconfig" "${INSTALL_DIRECTORY}/"
cp -r "${AGENT_SOURCE_DIRECTORY}/adislog" "${INSTALL_DIRECTORY}/"
rm -rf "${INSTALL_DIRECTORY}/__pycache__" "${INSTALL_DIRECTORY}/adisconfig/__pycache__" "${INSTALL_DIRECTORY}/adislog/__pycache__"

if [ -f "${INSTALL_DIRECTORY}/config.yaml" ]; then
	ok "Keeping the existing ${INSTALL_DIRECTORY}/config.yaml"
else
	cp "${AGENT_SOURCE_DIRECTORY}/config.yaml" "${INSTALL_DIRECTORY}/config.yaml"
	ok "Created ${INSTALL_DIRECTORY}/config.yaml"
fi

print "Installing the systemd unit ${SERVICE_DESTINATION}"
install -m 644 "${SYSTEMD_SOURCE_FILE}" "${SERVICE_DESTINATION}"

print "Enabling and starting the service"
systemctl daemon-reload
systemctl enable "${SERVICE_NAME}" > /dev/null 2>&1 && ok "sicken-agent enabled at boot"
systemctl restart "${SERVICE_NAME}" && ok "sicken-agent started"

print "Service status"
systemctl --no-pager --full status "${SERVICE_NAME}" || true

print "Done. Do not forget to set server_addr and server_port in ${INSTALL_DIRECTORY}/config.yaml"
print "and then run: systemctl restart sicken-agent"
