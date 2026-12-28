#!/bin/bash
# PID 1 of a lab node: keeps the container (and ssh) alive while mariadbd is
# started, stopped or broken by the learner. Desired state lives in /run/dbctl/want.
set -u
mkdir -p /run/dbctl /run/sshd /var/log/mariadb
touch /var/log/mariadb/error.log
chown -R mysql:mysql /var/log/mariadb

PASSWORD="${MARIADB_ROOT_PASSWORD:-labroot}"
echo "root:${PASSWORD}" | chpasswd
printf '[client]\nuser=root\npassword=%s\n' "$PASSWORD" > /root/.my.cnf
chmod 600 /root/.my.cnf
/usr/sbin/sshd

pid=""
alive() { [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; }
start_db() {
  docker-entrypoint.sh mariadbd >>/var/log/mariadb/error.log 2>&1 &
  pid=$!
}
stop_db() {
  alive && kill -TERM "$pid" && wait "$pid"
  pid=""
}
trap 'stop_db; exit 0' TERM INT

echo start > /run/dbctl/want
start_db
while true; do
  want=$(cat /run/dbctl/want)
  if [ -n "$pid" ] && ! alive; then
    wait "$pid"
    pid=""
    echo stop > /run/dbctl/want   # crashed: stay down, like a failed systemd unit
  elif [ "$want" = stop ] && alive; then
    stop_db
  elif [ "$want" = start ] && ! alive; then
    start_db
  fi
  sleep 1 & wait $!
done
