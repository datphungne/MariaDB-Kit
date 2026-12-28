"""Fault injection and grading for the operations labs (07-11)."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from lib import db, nodes

Emit = Callable[[str], None]
BACKUP = Path("/backup")
OPS_LABS = (7, 8, 9, 10, 11)
PREPARED = ("log-applied", "full-prepared")  # 12.3 writes log-applied after --prepare
_idle_connections: list = []  # keeps the "connection storm" sessions open


def _sql(node: str, *statements: str) -> None:
    db.execute_many_sql(node, list(statements))


def _rows(node: str, table: str) -> list[tuple]:
    return [tuple(r.values()) for r in db.query_all(node, f"SELECT * FROM {table} ORDER BY 1")]


def _replication(node: str) -> dict:
    return db.query_one(node, "SHOW REPLICA STATUS") or {}


def _replicating(node: str) -> bool:
    status = _replication(node)
    return status.get("Slave_IO_Running") == "Yes" and status.get("Slave_SQL_Running") == "Yes"


def checkpoints(directory: str) -> dict[str, str]:
    """Parse mariadb_backup_checkpoints of a backup directory; {} if it is not a backup."""
    path = BACKUP / directory / "mariadb_backup_checkpoints"
    if not path.is_file():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text(errors="replace").splitlines() if "=" in line)
    return {key.strip(): value.strip() for key, value in pairs}


# ---------------------------------------------------------------- setup

def _setup_7(emit: Emit) -> None:
    nodes.ensure_repl_user()
    _sql(
        "primary",
        "CREATE DATABASE lab07_shop",
        "CREATE TABLE lab07_shop.orders (id INT PRIMARY KEY, customer VARCHAR(32) NOT NULL, amount INT NOT NULL)",
        "INSERT INTO lab07_shop.orders VALUES (1,'alice',100),(2,'bob',200)",
        "CREATE TABLE lab07_shop.inventory (sku VARCHAR(16) PRIMARY KEY, stock INT NOT NULL)",
        "INSERT INTO lab07_shop.inventory VALUES ('SKU-1',10),('SKU-2',20)",
        "CREATE USER 'shop_app'@'%' IDENTIFIED BY 'ShopPass#2026'",
        "GRANT SELECT, INSERT, UPDATE ON lab07_shop.* TO 'shop_app'@'%'",
        "CREATE USER 'batch_job'@'%' IDENTIFIED BY 'BatchPass#2026'",
        "GRANT SELECT, UPDATE ON lab07_shop.* TO 'batch_job'@'%'",
    )
    nodes.start_replication("replica1")
    nodes.wait_synced("replica1")
    # 7.1: a stray local write on the replica collides with the next order -> error 1062
    _sql("replica1", "SET SESSION sql_log_bin = 0", "INSERT INTO lab07_shop.orders VALUES (3,'manual-test',0)")
    _sql("primary", "INSERT INTO lab07_shop.orders VALUES (3,'carol',300)",
         "INSERT INTO lab07_shop.orders VALUES (4,'dave',400)")
    # 7.2: a batch job leaves a transaction open while holding a row lock
    subprocess.Popen(
        ["mariadb", "-h", db.NODES["primary"]["host"], "-ubatch_job", "-pBatchPass#2026", "-e",
         "BEGIN; UPDATE lab07_shop.inventory SET stock = stock - 999 WHERE sku = 'SKU-1'; SELECT SLEEP(86400);"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
    )
    # 7.3: the application leaks connections against a small max_connections
    _sql("primary", "SET GLOBAL max_connections = 25")
    for _ in range(20):
        _idle_connections.append(db.connect("primary", user="shop_app", password="ShopPass#2026"))
    # 7.4: a typo in a config drop-in keeps replica2 from starting
    nodes.ssh("replica2", "printf '[mysqld]\\ninnodb_buffer_pool_sizee = 256M\\n' > /etc/mysql/conf.d/zz-app.cnf"
                          " && mariadbctl stop >/dev/null && { mariadbctl start >/dev/null 2>&1; true; }")
    emit("  [OK] Injected: broken replica1, blocking transaction, connection storm, replica2 down")


def _setup_8(emit: Emit) -> None:
    _sql(
        "primary",
        "CREATE DATABASE lab08_shop",
        "CREATE TABLE lab08_shop.orders (id INT PRIMARY KEY, item VARCHAR(32) NOT NULL)",
        "INSERT INTO lab08_shop.orders VALUES (1,'disk'),(2,'cpu'),(3,'ram'),(4,'nic'),(5,'psu')",
        "CREATE DATABASE lab08_ledger",
        "CREATE TABLE lab08_ledger.ledger (id INT PRIMARY KEY, note VARCHAR(32) NOT NULL)",
        "INSERT INTO lab08_ledger.ledger VALUES (1,'open'),(2,'fee'),(3,'sale'),(4,'sale'),(5,'refund')",
    )
    nodes.ssh("primary", "mariadb-dump --single-transaction --master-data=2 --databases lab08_ledger"
                         " > /backup/lab08-base.sql")
    _sql("primary",
         "INSERT INTO lab08_ledger.ledger VALUES (6,'sale')",
         "INSERT INTO lab08_ledger.ledger VALUES (7,'sale')",
         "INSERT INTO lab08_ledger.ledger VALUES (8,'payout')",
         "DROP TABLE lab08_ledger.ledger")
    emit("  [OK] Nightly dump in /backup/lab08-base.sql, then someone ran DROP TABLE lab08_ledger.ledger")


def _setup_9(emit: Emit) -> None:
    nodes.ensure_repl_user()
    _sql(
        "primary",
        "CREATE DATABASE lab09_app",
        "CREATE TABLE lab09_app.customers (id INT PRIMARY KEY, name VARCHAR(32) NOT NULL)",
        "INSERT INTO lab09_app.customers VALUES (1,'an'),(2,'binh'),(3,'chi')",
        "CREATE DATABASE test",
        "CREATE USER ''@'%'",
        "CREATE USER 'legacy'@'%'",
        "CREATE USER 'backup_admin'@'%' IDENTIFIED BY '123456'",
        "GRANT ALL PRIVILEGES ON *.* TO 'backup_admin'@'%' WITH GRANT OPTION",
    )
    nodes.ssh("replica2", "mariadbctl stop >/dev/null && find /var/lib/mysql -mindepth 1 -delete")
    emit("  [OK] replica2 is now a blank server; primary carries insecure leftover accounts")


def _setup_10(emit: Emit) -> None:
    nodes.ensure_repl_user()
    _sql(
        "primary",
        "CREATE DATABASE lab10_repl",
        "CREATE TABLE lab10_repl.events (id INT AUTO_INCREMENT PRIMARY KEY, name VARCHAR(32) NOT NULL)",
        "INSERT INTO lab10_repl.events (name) VALUES ('signup'),('login'),('order'),('payment')",
    )
    for node in nodes.REPLICAS:
        nodes.start_replication(node)
        nodes.wait_synced(node)
    _sql("replica2", "SET SESSION sql_log_bin = 0",
         "UPDATE lab10_repl.events SET name = 'LOGIN?' WHERE id = 2",
         "DELETE FROM lab10_repl.events WHERE id = 3")
    emit("  [OK] Primary with two replicas; replica2 has silently drifted")


def _setup_11(emit: Emit) -> None:
    nodes.ensure_repl_user()
    _sql(
        "primary",
        "CREATE DATABASE lab11_shop",
        "CREATE TABLE lab11_shop.orders (id INT AUTO_INCREMENT PRIMARY KEY, item VARCHAR(32) NOT NULL)",
        "INSERT INTO lab11_shop.orders (item) VALUES ('keyboard'),('mouse')",
        "CREATE USER 'shop_app'@'%' IDENTIFIED BY 'ShopPass#2026'",
        "GRANT SELECT, INSERT ON lab11_shop.* TO 'shop_app'@'%'",
        "CREATE USER 'report'@'localhost' IDENTIFIED BY 'ReportPass#2026'",
        "GRANT SELECT ON lab11_shop.* TO 'report'@'localhost'",
    )
    for node in nodes.REPLICAS:
        nodes.start_replication(node)
        nodes.wait_synced(node)
    nodes.start_replication("replica1", password="expired-password")
    _sql("replica2", "STOP REPLICA", "SET GLOBAL replicate_ignore_db = 'lab11_shop'",
         "CHANGE MASTER TO MASTER_DELAY = 3600", "START REPLICA")
    _sql("primary", "INSERT INTO lab11_shop.orders (item) VALUES ('monitor'),('webcam')",
         "SET GLOBAL read_only = ON")
    emit("  [OK] Four production tickets are open. Good luck.")


def close_sessions() -> None:
    """Release the connections a lab opened from inside this process."""
    while _idle_connections:
        try:
            _idle_connections.pop().close()
        except Exception:
            pass  # the server restart already dropped it


def setup(lab_id: int, emit: Emit) -> None:
    {7: _setup_7, 8: _setup_8, 9: _setup_9, 10: _setup_10, 11: _setup_11}[lab_id](emit)


# ---------------------------------------------------------------- grading

def _same_on(node: str, table: str) -> bool:
    return _replicating(node) and _rows(node, table) == _rows("primary", table)


def _g71():
    expected = [(1, "alice", 100), (2, "bob", 200), (3, "carol", 300), (4, "dave", 400)]
    ok = _same_on("replica1", "lab07_shop.orders") and _rows("primary", "lab07_shop.orders") == expected
    return ok, f"replica1 replicating={_replicating('replica1')}, all 4 orders identical={ok}"


def _g72():
    blockers = db.query_one("primary", "SELECT COUNT(*) AS c FROM information_schema.PROCESSLIST WHERE USER='batch_job'")["c"]
    stock = db.query_one("primary", "SELECT stock FROM lab07_shop.inventory WHERE sku='SKU-1'")["stock"]
    return blockers == 0 and stock == 42, f"blocking sessions={blockers}, SKU-1 stock={stock}"


def _g73():
    limit = db.query_one("primary", "SELECT @@max_connections AS m")["m"]
    cap = db.query_one("primary", "SELECT max_user_connections AS c FROM mysql.user WHERE User='shop_app'")["c"]
    idle = db.query_one("primary", "SELECT COUNT(*) AS c FROM information_schema.PROCESSLIST WHERE USER='shop_app'")["c"]
    ok = limit >= 150 and 0 < cap <= 20 and idle <= cap
    return ok, f"max_connections={limit}, shop_app cap={cap}, shop_app sessions={idle}"


def _g74():
    server = db.query_one("replica2", "SELECT @@server_id AS id")["id"]
    return server == 3, "replica2 is up again"


def _g81():
    kind = checkpoints("full").get("backup_type", "missing")
    return kind == "full-backuped" or kind in PREPARED, f"/backup/full backup_type={kind}"


def _g82():
    inc, full = checkpoints("inc1"), checkpoints("full")
    row = db.query_one("primary", "SELECT id FROM lab08_shop.orders WHERE id=6")
    ok = (inc.get("backup_type") == "incremental" and bool(full) and bool(row)
          and 0 < int(inc.get("from_lsn", 0)) <= int(full.get("to_lsn", 0)))
    return ok, f"/backup/inc1 type={inc.get('backup_type', 'missing')}, from_lsn={inc.get('from_lsn')}, order 6={bool(row)}"


def _g83():
    inc, full = checkpoints("inc1"), checkpoints("full")
    ok = full.get("backup_type") in PREPARED and bool(inc) and full.get("to_lsn") == inc.get("to_lsn")
    return ok, f"full type={full.get('backup_type')}, full to_lsn={full.get('to_lsn')}, inc1 to_lsn={inc.get('to_lsn')}"


def _g84():
    ids = [r[0] for r in _rows("primary", "lab08_ledger.ledger")]
    return ids == list(range(1, 9)), f"ledger ids={ids}"


def _g91():
    ok = _same_on("replica2", "lab09_app.customers")
    return ok, f"replica2 replicating and identical={ok}"


def _g92():
    expected = {"MAX_CONNECTIONS": "300", "INNODB_BUFFER_POOL_SIZE": str(256 * 1024 * 1024),
                "LONG_QUERY_TIME": "0.500000", "SLOW_QUERY_LOG": "ON"}
    found = db.query_all(
        "primary",
        "SELECT VARIABLE_NAME, GLOBAL_VALUE, GLOBAL_VALUE_ORIGIN, GLOBAL_VALUE_PATH "
        "FROM information_schema.SYSTEM_VARIABLES WHERE VARIABLE_NAME IN "
        "('MAX_CONNECTIONS','INNODB_BUFFER_POOL_SIZE','LONG_QUERY_TIME','SLOW_QUERY_LOG')",
    )
    wrong = [r["VARIABLE_NAME"].lower() for r in found
             if r["GLOBAL_VALUE"] != expected[r["VARIABLE_NAME"]]
             or "/zz-" not in (r["GLOBAL_VALUE_PATH"] or "")]
    return not wrong, "all 4 values come from a zz-*.cnf drop-in" if not wrong else f"not set in zz-*.cnf: {wrong}"


def _g93():
    problems = []
    users = db.query_all("primary", "SELECT User, Host, authentication_string AS auth, plugin, Super_priv, is_role FROM mysql.user")
    for u in users:
        if u["is_role"] == "Y" or u["User"] in nodes.SYSTEM_USERS:
            continue
        if u["User"] == "":
            problems.append("anonymous account")
        elif not u["auth"]:
            problems.append(f"{u['User']} has no password")
        if u["User"] == "backup_admin" and u["Super_priv"] == "Y":
            problems.append("backup_admin still has SUPER")
    if db.query_one("primary", "SELECT 1 AS x FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='test'"):
        problems.append("database test exists")
    return not problems, "no insecure leftovers" if not problems else "; ".join(sorted(set(problems)))


def _g94():
    grants = " ".join(str(next(iter(r.values()))) for r in db.query_all("primary", "SHOW GRANTS FOR 'mariabackup'@'localhost'"))
    needed = all(p in grants for p in ("RELOAD", "PROCESS", "LOCK TABLES", "BINLOG MONITOR"))
    minimal = "ALL PRIVILEGES" not in grants and "SUPER" not in grants
    info = BACKUP / "leastpriv" / "mariadb_backup_info"
    used = info.is_file() and "--user=mariabackup" in info.read_text(errors="replace")
    ok = needed and minimal and used and bool(checkpoints("leastpriv"))
    return ok, f"required grants={needed}, least privilege={minimal}, backup taken as mariabackup={used}"


def _g85():
    ids = [r[0] for r in _rows("replica2", "lab08_shop.orders")]
    return ids == list(range(1, 7)), f"replica2 (DR) orders ids={ids}"


def _g86():
    archive = BACKUP / "stream" / "full.xb.gz"
    packed = archive.is_file() and archive.read_bytes()[:2] == b"\x1f\x8b"
    kind = checkpoints("stream/restore").get("backup_type", "missing")
    return packed and kind in PREPARED, f"gzip archive={packed}, extracted backup_type={kind}"


def _g87():
    ids = [r[0] for r in _rows("primary", "lab08_shop.orders_restored")]
    return ids == list(range(1, 7)), f"orders_restored ids={ids}"


def _source(node: str) -> str:
    """Name of the node that `node` replicates from."""
    host = _replication(node).get("Master_Host")
    return next((name for name, cfg in db.NODES.items() if cfg["host"] == host), "")


def _follows(node: str, source: str) -> bool:
    table = "lab10_repl.events"
    return _replicating(node) and _source(node) == source and _rows(node, table) == _rows(source, table)


def _g101():
    for node in ("primary", "replica1"):
        status = {r["Variable_name"]: r["Value"]
                  for r in db.query_all(node, "SHOW GLOBAL STATUS LIKE 'Rpl_semi_sync_master%'")}
        if status.get("Rpl_semi_sync_master_status") == "ON" and int(status.get("Rpl_semi_sync_master_clients", 0)) >= 1:
            return True, f"semi-sync active on {node}, clients={status['Rpl_semi_sync_master_clients']}"
    return False, "no node is running semi-sync with a connected client"


def _g102():
    source = _source("replica2")
    ok = bool(source) and _follows("replica2", source)
    return ok, f"replica2 follows {source or 'nothing'} and is identical={ok}"


def _g103():
    writable = str(db.query_one("replica1", "SELECT @@read_only AS r")["r"]) in ("0", "OFF")
    promoted = writable and not _replication("replica1")
    moved = _replicating("replica2") and _source("replica2") == "replica1"
    arrived = bool(db.query_one("replica2", "SELECT id FROM lab10_repl.events WHERE name='after-failover'"))
    return promoted and moved and arrived, f"replica1 promoted={promoted}, replica2 repointed={moved}, new row arrived={arrived}"


def _g104():
    read_only = str(db.query_one("primary", "SELECT @@read_only AS r")["r"]) in ("1", "ON")
    ok = _follows("primary", "replica1") and read_only
    return ok, f"old primary follows replica1={_source('primary') == 'replica1'}, read_only={read_only}"


def _g111():
    ok = _same_on("replica1", "lab11_shop.orders")
    return ok, f"replica1 replicating and identical={ok}"


def _g112():
    status = _replication("replica2")
    delay, ignored = status.get("SQL_Delay"), status.get("Replicate_Ignore_DB")
    ok = delay == 0 and not ignored and _same_on("replica2", "lab11_shop.orders")
    return ok, f"replica2 delay={delay}, ignored db={ignored or 'none'}, identical={ok}"


def _g113():
    read_only = db.query_one("primary", "SELECT @@read_only AS r")["r"]
    with db.connect("primary", user="shop_app", password="ShopPass#2026", autocommit=False) as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO lab11_shop.orders (item) VALUES ('probe')")
        conn.rollback()
    return str(read_only) in ("0", "OFF"), f"read_only={read_only}, shop_app can write"


def _g114():
    with db.connect("primary", user="report", password="ReportPass#2026") as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM lab11_shop.orders")
        cur.execute("SHOW GRANTS")
        grants = " ".join(str(next(iter(r.values()))) for r in cur.fetchall())
    readonly = not any(p in grants for p in ("ALL PRIVILEGES", "INSERT", "UPDATE", "DELETE", "SUPER"))
    return readonly, f"report can connect and SELECT, read-only grants={readonly}"


GRADERS = {
    7: [_g71, _g72, _g73, _g74],
    8: [_g81, _g82, _g83, _g84, _g85, _g86, _g87],
    9: [_g91, _g92, _g93, _g94],
    10: [_g101, _g102, _g103, _g104],
    11: [_g111, _g112, _g113, _g114],
}


def grade(lab_id: int) -> list[tuple[str, bool, str]]:
    results = []
    for number, grader in enumerate(GRADERS[lab_id], 1):
        try:
            ok, detail = grader()
        except Exception as exc:
            ok, detail = False, str(exc)
        results.append((f"{lab_id}.{number}", bool(ok), detail))
    return results
