#!/bin/bash
#
# Sicken.ai installer for Debian 13 (Python 3.13) - web interface only (NO wxPython)
#
# Differences vs install_debian_13.sh:
#   - wxpython is NOT installed via pip
#   - wxPython build/runtime prerequisites are not installed
#     (dpkg-dev, libjpeg-dev, libtiff-dev, libsdl1.2-dev, libgstreamer-plugins-base1.0-dev,
#      libnotify-dev, freeglut3-dev, libsm-dev, libgtk-3-dev, libwebkit2gtk-4.1-dev,
#      libxtst-dev, libsdl2-dev)
# The desktop GUI worker (workers/sicken-gui) will not run on this install;
# use the web interface instead.
#

red='\033[0;31m'
green='\033[0;32m'
nc='\033[0m'
bold='\033[1m'

run() {
	prompt_char='#'
	command=$*
	echo $prompt_char $command
	output=`$* 2>&1`
	exit_code=$?
	
	if [ $exit_code != 0 ] 
	then 
		echo Output: $output
  		echo -e Status: ${red}Failed${nc}
  	else
  		echo -e Status: ${green}Success${nc}
	fi
}

print() {
echo -e ${bold}$*${nc}	
}

logo() {
cat <<"EOF"
 ____ ___ ____ _  _______ _   _ 
/ ___|_ _/ ___| |/ / ____| \ | |
\___ \| | |   | ' /|  _| |  \| |
 ___) | | |___| . \| |___| |\  |
|____/___\____|_|\_\_____|_| \_|

EOF
}

logo

if [ "$EUID" -ne 0 ]
  then 
  	print "This script must be run as root. Exitting"
  exit
fi

print 'Installing Sicken...'
run cd /opt/sicken_reloaded

print "Updating \$PATH"
export PATH=$PATH:/sbin:/usr/sbin:/usr/local/sbin:/opt/sicken_reloaded/install

print "Updating local APT cache"
run "apt-get update"

print "1st stage installation of dependencies(may take a while)"
run "apt-get install curl gnupg apt-transport-https python3 python3-pip nginx build-essential redis-server redis-tools -y"

print "2nd stage installation of dependencies(may take a while)"
run "python3.13 -m pip install --break-system-packages numpy openai eventlet flask flask-socketio python-socketio psutil tabulate colored pymongo pyyaml websockets websocket-client mistune firecrawl redis"

print "Downloading and instaling MongoDB key"
curl -fsSL https://www.mongodb.org/static/pgp/server-8.0.asc | gpg --dearmor -o /usr/share/keyrings/mongodb-server-8.0.gpg

print "Adding MongoDB APT repository"
echo  "deb [ signed-by=/usr/share/keyrings/mongodb-server-8.0.gpg ] http://repo.mongodb.org/apt/debian bookworm/mongodb-org/8.0 main" | tee /etc/apt/sources.list.d/mongodb-org-8.0.list >/dev/null

print "Updating local APT cache"
run "apt-get update"

print "Installing MongoDB database"
run "apt-get install -y mongodb-org"

print "Enabling MongoDB service"
run "systemctl enable mongod.service"

print "Staring MongoDB service"
run "service mongod start"



run "mkdir /opt/sicken_reloaded/logs"
run "mkdir /opt/sicken_reloaded/files/screenshots"
run "touch /opt/sicken_reloaded/logs/sicken-concurrent.log"
run "chmod 666 /opt/sicken_reloaded/logs/sicken-concurrent.log"

print "Installation complete"   