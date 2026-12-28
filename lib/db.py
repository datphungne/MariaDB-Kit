"""Live MariaDB connection and topology inspection helpers."""
from __future__ import annotations

import os
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

ROOT_PASSWORD = os.environ.get("LAB_ROOT_PASSWORD", "labroot")

NODES: dict[str, dict[str, Any]] = {
    "primary": {
        "host": os.environ.get("PRIMARY_HOST", "mariadb-primary"),
        "port": int(os.environ.get("PRIMARY_PORT", "3306")),
        "role": "Primary (RW)",
        "alias": "m-pri",
    },
    "replica1": {
        "host": os.environ.get("REPLICA1_HOST", "mariadb-replica1"),
        "port": int(os.environ.get("REPLICA1_PORT", "3306")),
        "role": "Replica 1 (Read / GTID)",
        "alias": "m-rep1",
    },
    "replica2": {
        "host": os.environ.get("REPLICA2_HOST", "mariadb-replica2"),
        "port": int(os.environ.get("REPLICA2_PORT", "3306")),
        "role": "Replica 2 (Delayed / DR)",
        "alias": "m-rep2",
    },
}


def connect(
    node: str = "primary",
    *,
    user: str = "root",
    password: str | None = None,
    database: str | None = None,
    autocommit: bool = True,
    timeout: int = 4,
):
    cfg = NODES[node]
    return pymysql.connect(
        host=cfg["host"],
        port=cfg["port"],
        user=user,
        password=ROOT_PASSWORD if password is None else password,
        database=database,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=autocommit,
        connect_timeout=timeout,
        read_timeout=timeout,
        write_timeout=timeout,
    )


def query_all(
    node: str,
    sql: str,
    params: tuple | list | None = None,
    *,
    database: str | None = None,
) -> list[dict[str, Any]]:
    with connect(node, database=database) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())


def query_one(
    node: str,
    sql: str,
    params: tuple | list | None = None,
    *,
    database: str | None = None,
) -> dict[str, Any] | None:
    rows = query_all(node, sql, params, database=database)
    return rows[0] if rows else None


def execute_many_sql(node: str, statements: list[str], *, database: str | None = None) -> None:
    with connect(node, database=database) as conn:
        with conn.cursor() as cur:
            for stmt in statements:
                sql = stmt.strip()
                if sql:
                    cur.execute(sql)


def inspect_node(node: str) -> dict[str, Any]:
    cfg = NODES[node]
    base = {
        "name": node,
        "host": cfg["host"],
        "role": cfg["role"],
        "alias": cfg["alias"],
        "ready": False,
        "error": "",
        "version": "",
        "server_id": None,
        "read_only": None,
        "gtid_current_pos": "",
        "threads_running": 0,
        "threads_connected": 0,
        "buffer_hit_ratio": None,
        "replica": None,
    }
    try:
        with connect(node, timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT @@version AS version, @@server_id AS server_id, "
                    "@@read_only AS read_only, @@gtid_current_pos AS gtid_current_pos"
                )
                row = cur.fetchone() or {}
                base.update(
                    {
                        "ready": True,
                        "version": str(row.get("version", "")),
                        "server_id": row.get("server_id"),
                        "read_only": bool(row.get("read_only")),
                        "gtid_current_pos": str(row.get("gtid_current_pos") or ""),
                    }
                )
                cur.execute(
                    "SHOW GLOBAL STATUS WHERE Variable_name IN ("
                    "'Threads_running','Threads_connected',"
                    "'Innodb_buffer_pool_read_requests','Innodb_buffer_pool_reads')"
                )
                st = {r["Variable_name"]: int(r["Value"]) for r in cur.fetchall()}
                base["threads_running"] = st.get("Threads_running", 0)
                base["threads_connected"] = st.get("Threads_connected", 0)
                reqs = st.get("Innodb_buffer_pool_read_requests", 0)
                reads = st.get("Innodb_buffer_pool_reads", 0)
                if reqs > 0:
                    base["buffer_hit_ratio"] = round((1.0 - reads / reqs) * 100.0, 2)

                cur.execute("SHOW REPLICA STATUS")
                rep = cur.fetchone()
                if rep:
                    base["replica"] = {
                        "master_host": rep.get("Master_Host", ""),
                        "io_running": rep.get("Slave_IO_Running", "No"),
                        "sql_running": rep.get("Slave_SQL_Running", "No"),
                        "seconds_behind": rep.get("Seconds_Behind_Master"),
                        "sql_delay": rep.get("SQL_Delay", 0),
                        "gtid_io_pos": rep.get("Gtid_IO_Pos", ""),
                        "last_error": rep.get("Last_Error") or rep.get("Last_IO_Error") or "",
                    }
    except Exception as exc:
        base["error"] = str(exc)
    return base


def cluster_snapshot() -> dict[str, Any]:
    nodes = [inspect_node(n) for n in ("primary", "replica1", "replica2")]
    databases: list[dict[str, Any]] = []
    processes: list[dict[str, Any]] = []
    try:
        dbs = query_all(
            "primary",
            "SELECT TABLE_SCHEMA AS name, COUNT(*) AS tables, "
            "ROUND(SUM(DATA_LENGTH + INDEX_LENGTH)/1024/1024, 2) AS size_mb "
            "FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA NOT IN ('information_schema','performance_schema','mysql','sys') "
            "GROUP BY TABLE_SCHEMA ORDER BY TABLE_SCHEMA",
        )
        databases = [
            {"name": r["name"], "tables": int(r["tables"]), "size_mb": float(r["size_mb"] or 0.0)}
            for r in dbs
        ]
        procs = query_all("primary", "SHOW FULL PROCESSLIST")
        processes = [
            {
                "id": p.get("Id"),
                "user": p.get("User", ""),
                "host": p.get("Host", ""),
                "db": p.get("db") or "—",
                "command": p.get("Command", ""),
                "time": p.get("Time", 0),
                "state": p.get("State") or "—",
                "info": (p.get("Info") or "")[:140],
            }
            for p in procs
        ][:25]
    except Exception:
        pass
    ready_count = sum(1 for n in nodes if n["ready"])
    return {
        "connected": ready_count > 0,
        "readyNodes": ready_count,
        "totalNodes": len(nodes),
        "nodes": nodes,
        "databases": databases,
        "processes": processes,
    }
