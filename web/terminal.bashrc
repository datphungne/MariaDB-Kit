# MariaDB-KIT interactive terminal profile
export TERM=xterm-256color
export LAB_ROOT_PASSWORD="${LAB_ROOT_PASSWORD:-labroot}"
export PRIMARY_HOST="${PRIMARY_HOST:-mariadb-primary}"
export REPLICA1_HOST="${REPLICA1_HOST:-mariadb-replica1}"
export REPLICA2_HOST="${REPLICA2_HOST:-mariadb-replica2}"
export LAB_ID="${MARIADB_LAB:-01}"

LAB_DIR="/workspace/answers/lab${LAB_ID}"
mkdir -p "${LAB_DIR}/answers"
cd "${LAB_DIR}" || true

# Convenient MariaDB node shortcuts (no password prompt needed inside local lab)
alias m-pri='mariadb -h "$PRIMARY_HOST" -uroot -p"$LAB_ROOT_PASSWORD"'
alias m-rep1='mariadb -h "$REPLICA1_HOST" -uroot -p"$LAB_ROOT_PASSWORD"'
alias m-rep2='mariadb -h "$REPLICA2_HOST" -uroot -p"$LAB_ROOT_PASSWORD"'
alias m-dump='mariadb-dump -h "$PRIMARY_HOST" -uroot -p"$LAB_ROOT_PASSWORD"'
alias m-admin='mariadb-admin -h "$PRIMARY_HOST" -uroot -p"$LAB_ROOT_PASSWORD"'

# Log into a node's operating system (password handled for you)
_node_ssh() {
  local host=$1 no_input=""; shift
  # with a command typed at the prompt, ssh must not swallow the lines that follow
  [ $# -gt 0 ] && [ -t 0 ] && no_input="-n"
  sshpass -p "$LAB_ROOT_PASSWORD" ssh $no_input -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "root@$host" "$@"
}
ssh-pri() { _node_ssh "$PRIMARY_HOST" "$@"; }
ssh-rep1() { _node_ssh "$REPLICA1_HOST" "$@"; }
ssh-rep2() { _node_ssh "$REPLICA2_HOST" "$@"; }

m-status() {
  for h in "$PRIMARY_HOST" "$REPLICA1_HOST" "$REPLICA2_HOST"; do
    printf "\033[1;36m=== %s ===\033[0m\n" "$h"
    mariadb -h "$h" -uroot -p"$LAB_ROOT_PASSWORD" -N -e \
      "SELECT CONCAT('version=', @@version, ' | server_id=', @@server_id, ' | read_only=', @@read_only, ' | gtid=', @@gtid_current_pos);" 2>/dev/null \
      || echo "  (unreachable)"
  done
}

PS1='\[\e[1;36m\]mariadb-lab${LAB_ID}\[\e[0m\] \[\e[0;34m\]\w\[\e[0m\] \[\e[1;33m\]❯\[\e[0m\] '

printf "\033[1;36mMariaDB-KIT Terminal\033[0m · Lab %s · Shortcuts: \033[1;33mm-pri\033[0m | \033[1;33mm-rep1\033[0m | \033[1;33mm-rep2\033[0m | \033[1;33mm-dump\033[0m | \033[1;33mm-status\033[0m | \033[1;33mssh-pri/rep1/rep2\033[0m\n" "$LAB_ID"
printf "Save evidence files under \033[1manswers/\033[0m (current dir: %s)\n\n" "$(pwd)"
