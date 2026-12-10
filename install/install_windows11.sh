#!/bin/bash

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


print 'Installing Sicken...'
run cd /c/sicken_reloaded

print "1st stage installation of dependencies(may take a while)"
run "winget install -e --id Python.Python.3.12 --disable-interactivity --accept-package-agreements --scope machine"
run "winget install -e --id ffmpeg --disable-interactivity --accept-package-agreements --scope machine"

print "2nd stage installation of dependencies(may take a while)"
run "py -3.12 -m pip install --upgrade setuptools wheel"
run "py -3.12 -m pip install --break-system-packages numpy openai eventlet flask flask-socketio python-socketio psutil tabulate colored pymongo pyyaml websockets wxpython websocket-client mistune firecrawl redis"

print "Installing MongoDB database"
run "winget install -e --id MongoDB.Server --disable-interactivity --accept-package-agreements --scope machine"

print "Installing Redis/Memurai"
run "winget install -e --id Memurai.MemuraiDeveloper --disable-interactivity --accept-package-agreements --scope machine"

run "mkdir /c/sicken_reloaded/logs"
run "mkdir /c/sicken_reloaded/files/screenshots"
run "touch /c/sicken_reloaded/logs/sicken-concurrent.log"

print "Installation complete."
print "Type command py -3.12 /opt/sicken_reloaded to start sicken. Do not forget to update the API keys in config files or re-configure Sicken to work with local llama.cpp instance"
read nothing