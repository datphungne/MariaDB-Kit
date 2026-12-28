"""Operate the three lab nodes: run commands over ssh, reset them, set up replication."""
from __future__ import annotations

import subprocess
import time
from typing import Callable

from lib import db

Emit = Callable[[str], None]
REPLICAS = ("replica1", "replica2")
REPL_PASSWORD = "ReplSecret#2026"
SYSTEM_SCHEMAS = ("mysql", "information_schema", "performance_schema", "sys")
SYSTEM_USERS = ("root", "mariadb.sys", "healthcheck", "PUBLIC")


def ssh(node: str, command: str, *, timeout: int = 180) -> str:
    """Run a shell command on a node and return its output; raise if it fails."""
    done = subprocess.run(
        ["sshpass", "-p", db.ROOT_PASSWORD, "ssh",
         "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR",
         f"root@{db.NODES[node]['host']}", command],
        capture_output=True, text=True, timeout=timeout,
    )
    if done.returncode != 0:
        raise RuntimeError(f"{node}: `{command}` failed: {(done.stderr or done.stdout).strip()[-600:]}")
    return done.stdout


def _wipe_lab_objects(node: str) -> None:
    """Drop every lab database and account on one node without writing it to the binlog."""
    with db.connect(node, timeout=30) as conn, conn.cursor() as cur:
        cur.execute("SET SESSION sql_log_bin = 0")
        cur.execute("SHOW DATABASES")
        for name in [row["Database"] for row in cur.fetchall()]:
            if name not in SYSTEM_SCHEMAS:
                cur.execute(f"DROP DATABASE `{name}`")
        cur.execute("SELECT User, Host, is_role FROM mysql.user")
        for row in cur.fetchall():
            if row["User"] in SYSTEM_USERS:
                continue
            if row["is_role"] == "Y":
                cur.execute("DROP ROLE IF EXISTS %s", (row["User"],))
            else:
                cur.execute("DROP USER IF EXISTS %s@%s", (row["User"], row["Host"]))


def _reset_binlog(node: str) -> None:
    for attempt in range(10):  # a killed dump thread needs a moment to let go of the binlog
        try:
            db.execute_many_sql(node, ["RESET MASTER", "SET GLOBAL gtid_slave_pos = ''"])
            return
        except Exception:
            if attempt == 9:
                raise
            time.sleep(1)


def reset_cluster(emit: Emit) -> None:
    """Bring all three nodes back to a clean, healthy, unreplicated state."""
    for node in ("primary", *REPLICAS):
        ssh(node, "mariadbctl reset")
    # Any node may be a replica (the primary is one after the failover exercise).
    for node in ("primary", *REPLICAS):
        db.execute_many_sql(node, ["STOP ALL SLAVES", "RESET REPLICA ALL"])
    for node in ("primary", *REPLICAS):
        for row in db.query_all(node, "SELECT ID FROM information_schema.PROCESSLIST WHERE COMMAND LIKE 'Binlog Dump%%'"):
            db.execute_many_sql(node, [f"KILL {int(row['ID'])}"])
    for node in ("primary", *REPLICAS):
        _wipe_lab_objects(node)
        _reset_binlog(node)
    ssh("primary", "rm -rf /backup/* && chmod 777 /backup")
    emit("  [OK] Cluster reset: 3 nodes running, lab data removed, replication cleared")


def ensure_repl_user() -> None:
    db.execute_many_sql(
        "primary",
        [
            f"CREATE USER IF NOT EXISTS 'repl_user'@'%' IDENTIFIED BY '{REPL_PASSWORD}'",
            "GRANT REPLICATION SLAVE ON *.* TO 'repl_user'@'%'",
        ],
    )


def start_replication(node: str, *, delay: int = 0, password: str = REPL_PASSWORD) -> None:
    ensure_repl_user()
    db.execute_many_sql(
        node,
        [
            "STOP REPLICA",
            "CHANGE MASTER TO MASTER_HOST='mariadb-primary', MASTER_PORT=3306, "
            f"MASTER_USER='repl_user', MASTER_PASSWORD='{password}', "
            f"MASTER_USE_GTID=slave_pos, MASTER_DELAY={int(delay)}",
            "START REPLICA",
        ],
    )


def wait_synced(node: str, seconds: int = 30) -> None:
    pos = db.query_one("primary", "SELECT @@gtid_binlog_pos AS p")["p"]
    with db.connect(node, timeout=seconds + 5) as conn, conn.cursor() as cur:
        cur.execute("SELECT MASTER_GTID_WAIT(%s, %s) AS r", (pos, seconds))
        if cur.fetchone()["r"] != 0:
            raise RuntimeError(f"{node} did not catch up with the primary")
