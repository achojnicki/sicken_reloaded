#!/bin/bash

red='\033[0;31m'
green='\033[0;32m'
nc='\033[0m'
bold='\033[1m'

run() {
	prompt_char='$'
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
run cd /opt/sicken_reloaded

print "Updating \$PATH"
export PATH=$PATH:/usr/local/bin:/usr/local/sbin:/opt/sicken_reloaded/install


print "1st stage installation of dependencies"
run "brew install python@3.12"

print "2nd stage installation of dependencies"
run " /opt/homebrew/bin/python3.12 -m pip install --break-system-packages numpy openai eventlet flask flask-socketio python-socketio psutil tabulate colored pymongo pyyaml websockets wxpython websocket-client mistune firecrawl redis"


print "Installing MongoDB database"
run "brew tap mongodb/brew"
run "brew trust --formula mongodb/brew/mongodb-community@8.0"
run "brew update"
run "brew install mongodb-community@8.0"

run "brew services"

run "brew services start mongodb-community@8.0"

print "Installing RabbitMQ"
run "brew install redis"
run "brew services start redis"
run "sleep 10"


run "mkdir /opt/sicken_reloaded/logs"
run "mkdir /opt/sicken_reloaded/files/screenshots"
run "touch /opt/sicken_reloaded/logs/sicken-concurrent.log"
run "chmod 666 /opt/sicken_reloaded/logs/sicken-concurrent.log"

print "Installation complete"   