"""Live setup, cleanup, doctor, and auto-grader for all 6 MariaDB-KIT labs."""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable

from lib import db, progress

Emit = Callable[[str], None]


def _ensure_repl_user(emit: Emit) -> None:
    db.execute_many_sql(
        "primary",
        [
            "CREATE USER IF NOT EXISTS 'repl_user'@'%' IDENTIFIED BY 'ReplSecret#2026'",
            "GRANT REPLICATION SLAVE ON *.* TO 'repl_user'@'%'",
            "FLUSH PRIVILEGES",
        ],
    )
    emit("  [OK] Ensured replication account 'repl_user'@'%' on mariadb-primary")


def _reset_answers(lab_id: int) -> Path:
    d = progress.lab_answers_dir(lab_id)
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_doctor(emit: Emit) -> bool:
    emit("Checking MariaDB-KIT 3-node topology...")
    snap = db.cluster_snapshot()
    all_ok = True
    for n in snap["nodes"]:
        if n["ready"]:
            rep = n.get("replica")
            rep_s = ""
            if rep:
                rep_s = f" | Repl IO={rep['io_running']} SQL={rep['sql_running']} Delay={rep['sql_delay']}s"
            emit(
                f"  [OK] {n['host']} ({n['role']}): v{n['version']} "
                f"server_id={n['server_id']} read_only={int(bool(n['read_only']))}{rep_s}"
            )
        else:
            all_ok = False
            emit(f"  [FAIL] {n['host']}: {n['error']}")
    for tool in ("mariadb", "mariadb-dump", "mariadb-admin"):
        found = shutil.which(tool)
        emit(f"  [{'OK' if found else 'WARN'}] CLI {tool}: {found or 'not found in PATH'}")
    return all_ok


def run_cleanup(lab_id: int, emit: Emit) -> bool:
    emit(f"Cleaning up Lab {lab_id:02d} resources and answer files...")
    _reset_answers(lab_id)
    if lab_id == 1:
        db.execute_many_sql("primary", ["DROP DATABASE IF EXISTS lab01_app"])
    elif lab_id == 2:
        db.execute_many_sql(
            "primary",
            [
                "DROP USER IF EXISTS 'grafana'@'%'",
                "DROP USER IF EXISTS 'repl_lab'@'%'",
                "DROP ROLE IF EXISTS sre_readonly",
                "DROP ROLE IF EXISTS sre_writer",
                "DROP DATABASE IF EXISTS lab02_mon",
            ],
        )
    elif lab_id == 3:
        db.execute_many_sql("primary", ["DROP DATABASE IF EXISTS lab03_perf"])
    elif lab_id == 4:
        db.execute_many_sql(
            "primary",
            [
                "DROP DATABASE IF EXISTS lab04_ops",
                "DROP DATABASE IF EXISTS lab04_ops_restored",
            ],
        )
    elif lab_id == 5:
        for rep in ("replica1", "replica2"):
            try:
                db.execute_many_sql(rep, ["STOP REPLICA", "RESET REPLICA ALL"])
            except Exception:
                pass
        db.execute_many_sql("primary", ["DROP DATABASE IF EXISTS lab05_repl"])
    elif lab_id == 6:
        db.execute_many_sql("primary", ["DROP DATABASE IF EXISTS lab06_triage"])
    emit(f"Lab {lab_id:02d} cleaned up.")
    return True


def run_setup(lab_id: int, emit: Emit) -> bool:
    emit(f"Preparing Lab {lab_id:02d}...")
    run_cleanup(lab_id, emit)

    if lab_id == 1:
        emit("  [OK] Lab 01 ready — Primary & Replicas online for architecture inspection.")
        return True

    if lab_id == 2:
        db.execute_many_sql(
            "primary",
            [
                "CREATE DATABASE lab02_mon CHARACTER SET utf8mb4",
                (
                    "CREATE TABLE lab02_mon.alerts ("
                    "id INT AUTO_INCREMENT PRIMARY KEY, "
                    "service VARCHAR(64) NOT NULL, "
                    "severity VARCHAR(16) NOT NULL, "
                    "state VARCHAR(16) NOT NULL"
                    ") ENGINE=InnoDB"
                ),
                (
                    "INSERT INTO lab02_mon.alerts (service, severity, state) VALUES "
                    "('api-gateway','P1','FIRING'), ('billing','P2','ACKED'), ('auth','P3','RESOLVED')"
                ),
            ],
        )
        emit("  [OK] Seeded lab02_mon.alerts (3 rows).")
        return True

    if lab_id == 3:
        db.execute_many_sql(
            "primary",
            [
                "CREATE DATABASE lab03_perf CHARACTER SET utf8mb4",
                (
                    "CREATE TABLE lab03_perf.alert_events ("
                    "id INT AUTO_INCREMENT PRIMARY KEY, "
                    "service_name VARCHAR(64) NOT NULL, "
                    "severity VARCHAR(16) NOT NULL, "
                    "created_at DATETIME NOT NULL, "
                    "payload VARCHAR(128)"
                    ") ENGINE=InnoDB"
                ),
                (
                    "CREATE TABLE lab03_perf.incidents ("
                    "id INT AUTO_INCREMENT PRIMARY KEY, "
                    "code VARCHAR(32) NOT NULL UNIQUE, "
                    "severity VARCHAR(16) NOT NULL, "
                    "status VARCHAR(16) NOT NULL"
                    ") ENGINE=InnoDB"
                ),
                (
                    "INSERT INTO lab03_perf.incidents (code, severity, status) VALUES "
                    "('INC-001', 'P2', 'RESOLVED')"
                ),
            ],
        )
        # Seed 5,000 rows quickly using batch INSERT
        svcs = ["payment-api", "auth-svc", "search-api", "order-svc", "notify-svc"]
        sevs = ["P1", "P2", "P3"]
        with db.connect("primary", database="lab03_perf") as conn:
            with conn.cursor() as cur:
                rows = [
                    (
                        svcs[i % len(svcs)],
                        sevs[i % len(sevs)],
                        f"2026-12-{(i % 27) + 1:02d} {(i % 24):02d}:{(i % 60):02d}:00",
                        f"evt-payload-{i}",
                    )
                    for i in range(1, 5001)
                ]
                cur.executemany(
                    "INSERT INTO alert_events (service_name, severity, created_at, payload) VALUES (%s,%s,%s,%s)",
                    rows,
                )
        emit("  [OK] Seeded lab03_perf.alert_events (5,000 rows, no secondary index) & incidents.")
        return True

    if lab_id == 4:
        db.execute_many_sql(
            "primary",
            [
                "CREATE DATABASE lab04_ops CHARACTER SET utf8mb4",
                (
                    "CREATE TABLE lab04_ops.oncall_schedule ("
                    "id INT AUTO_INCREMENT PRIMARY KEY, "
                    "engineer VARCHAR(64) NOT NULL, "
                    "shift_name VARCHAR(32) NOT NULL, "
                    "region VARCHAR(16) NOT NULL"
                    ") ENGINE=InnoDB"
                ),
                (
                    "INSERT INTO lab04_ops.oncall_schedule (engineer, shift_name, region) VALUES "
                    "('minh.sre', 'primary-day', 'ap-se-1'), "
                    "('lan.sre', 'primary-night', 'ap-se-1'), "
                    "('hung.dba', 'escalation', 'ap-se-1'), "
                    "('vy.sre', 'weekend-1', 'ap-se-1'), "
                    "('duc.sre', 'weekend-2', 'ap-se-1')"
                ),
            ],
        )
        emit("  [OK] Seeded lab04_ops.oncall_schedule (5 rows).")
        return True

    if lab_id == 5:
        _ensure_repl_user(emit)
        # Ensure clean starting point so replica1 & replica2 sync cleanly via GTID from scratch
        db.execute_many_sql(
            "primary",
            [
                "CREATE DATABASE lab05_repl CHARACTER SET utf8mb4",
                (
                    "CREATE TABLE lab05_repl.slo_metrics ("
                    "id INT AUTO_INCREMENT PRIMARY KEY, "
                    "service VARCHAR(64) NOT NULL, "
                    "availability DECIMAL(5,2) NOT NULL"
                    ") ENGINE=InnoDB"
                ),
                "INSERT INTO lab05_repl.slo_metrics (service, availability) VALUES ('gateway-api', 99.99)",
            ],
        )
        # Reset replicas so learner configures GTID replication & delayed replica cleanly
        for rep in ("replica1", "replica2"):
            db.execute_many_sql(
                rep,
                [
                    "STOP REPLICA",
                    "RESET REPLICA ALL",
                    "DROP DATABASE IF EXISTS lab05_repl",
                    "SET GLOBAL read_only = ON",
                ],
            )
        db.execute_many_sql(
            "replica1",
            [
                "SET GLOBAL slave_parallel_threads = 2",
                "SET GLOBAL slave_parallel_mode = 'conservative'",
            ],
        )
        emit("  [OK] Seeded lab05_repl on Primary; Replica 1 & Replica 2 ready for GTID setup.")
        return True

    if lab_id == 6:
        _ensure_repl_user(emit)
        db.execute_many_sql(
            "primary",
            [
                "CREATE DATABASE lab06_triage CHARACTER SET utf8mb4",
                (
                    "CREATE TABLE lab06_triage.raw_webhook_logs ("
                    "source VARCHAR(64) NOT NULL, "
                    "status_code INT NOT NULL, "
                    "received_at DATETIME NOT NULL"
                    ") ENGINE=InnoDB"
                ),
                (
                    "INSERT INTO lab06_triage.raw_webhook_logs VALUES "
                    "('prometheus', 200, NOW()), ('alertmanager', 202, NOW())"
                ),
                (
                    "CREATE TABLE lab06_triage.heartbeat ("
                    "id INT AUTO_INCREMENT PRIMARY KEY, "
                    "label VARCHAR(64) NOT NULL, "
                    "ts DATETIME NOT NULL"
                    ") ENGINE=InnoDB"
                ),
                "INSERT INTO lab06_triage.heartbeat (label, ts) VALUES ('sre-probe-ok', NOW())",
            ],
        )
        # Seed stopped replica1 for exercise 6.3
        db.execute_many_sql("replica1", ["STOP REPLICA"])
        emit("  [OK] Seeded lab06_triage (table missing PK + stopped Replica 1 for triage).")
        return True

    return False


def _read_answer(lab_id: int, filename: str) -> str:
    p = progress.lab_answers_dir(lab_id) / filename
    if not p.exists():
        return ""
    return p.read_text(encoding="utf-8", errors="replace")


def _check(ex_id: str, ok: bool, detail: str, emit: Emit) -> dict:
    status = "PASS" if ok else "FAIL"
    emit(f"  [{status}] {ex_id} — {detail}")
    return {"id": ex_id, "status": status, "detail": detail}


def run_verify(lab_id: int, emit: Emit) -> list[dict]:
    emit(f"Grading Lab {lab_id:02d} against live MariaDB cluster...")
    res: list[dict] = []

    if lab_id == 1:
        txt = _read_answer(1, "01-01-info.txt")
        ok = all(tok in txt for tok in ("12.3", "/var/lib/mysql", "ROW")) and ("1" in txt)
        res.append(_check("1.1", ok, "answers/01-01-info.txt contains 12.3, /var/lib/mysql, server_id=1, ROW", emit))

        txt2 = _read_answer(1, "01-02-params.txt")
        ok2 = all(k in txt2 for k in ("innodb_buffer_pool_size", "max_connections", "innodb_snapshot_isolation"))
        res.append(_check("1.2", ok2, "answers/01-02-params.txt lists all 3 InnoDB/server parameters", emit))

        try:
            tbl = db.query_one(
                "primary",
                "SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA='lab01_app' AND TABLE_NAME='services'",
            )
            pk = db.query_one(
                "primary",
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE TABLE_SCHEMA='lab01_app' AND TABLE_NAME='services' AND CONSTRAINT_TYPE='PRIMARY KEY'",
            )
            cnt = db.query_one("primary", "SELECT COUNT(*) AS c FROM lab01_app.services")
            ok3 = bool(tbl and tbl["ENGINE"] == "InnoDB" and pk and cnt and cnt["c"] >= 3)
            detail3 = f"engine={tbl['ENGINE'] if tbl else None}, pk={bool(pk)}, rows={cnt['c'] if cnt else 0}"
        except Exception as exc:
            ok3, detail3 = False, str(exc)
        res.append(_check("1.3", ok3, detail3, emit))

        txt4 = _read_answer(1, "01-04-meta.txt")
        ok4 = all(k in txt4 for k in ("services", "InnoDB", "utf8mb4"))
        res.append(_check("1.4", ok4, "answers/01-04-meta.txt contains services, InnoDB, utf8mb4", emit))

    elif lab_id == 2:
        try:
            g_ro = " ".join(str(list(r.values())[0]) for r in db.query_all("primary", "SHOW GRANTS FOR 'sre_readonly'"))
            g_rw = " ".join(str(list(r.values())[0]) for r in db.query_all("primary", "SHOW GRANTS FOR 'sre_writer'"))
            ok1 = ("SELECT" in g_ro and "lab02_mon" in g_ro) and all(
                p in g_rw for p in ("SELECT", "INSERT", "UPDATE", "lab02_mon")
            )
            d1 = "Both RBAC roles configured on lab02_mon.*"
        except Exception as exc:
            ok1, d1 = False, str(exc)
        res.append(_check("2.1", ok1, d1, emit))

        try:
            with db.connect("primary", user="grafana", password="GrafanaLab#2026") as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) AS c FROM lab02_mon.alerts")
                    cnt = cur.fetchone()["c"]
                    write_blocked = False
                    try:
                        cur.execute("INSERT INTO lab02_mon.alerts (service, severity, state) VALUES ('x','P3','OK')")
                    except Exception:
                        write_blocked = True
            ok2 = cnt >= 3 and write_blocked
            d2 = f"grafana SELECT ok (rows={cnt}), INSERT blocked={write_blocked}"
        except Exception as exc:
            ok2, d2 = False, str(exc)
        res.append(_check("2.2", ok2, d2, emit))

        try:
            g_repl = " ".join(
                str(list(r.values())[0]) for r in db.query_all("primary", "SHOW GRANTS FOR 'repl_lab'@'%'")
            )
            ok3 = ("REPLICATION SLAVE" in g_repl) and ("ALL PRIVILEGES" not in g_repl) and ("SUPER" not in g_repl)
            d3 = "repl_lab has REPLICATION SLAVE only (no SUPER / ALL)"
        except Exception as exc:
            ok3, d3 = False, str(exc)
        res.append(_check("2.3", ok3, d3, emit))

        txt4 = _read_answer(2, "02-04-audit.txt")
        ok4 = ("root" in txt4) and ("repl_lab" not in txt4) and ("grafana" not in txt4)
        res.append(_check("2.4", ok4, "answers/02-04-audit.txt lists SUPER accounts cleanly", emit))

    elif lab_id == 3:
        txt1 = _read_answer(3, "03-01-before.txt")
        ok1 = ("alert_events" in txt1) and ("ALL" in txt1)
        res.append(_check("3.1", ok1, "answers/03-01-before.txt captures EXPLAIN type=ALL", emit))

        try:
            idx_rows = db.query_all(
                "primary",
                "SELECT COLUMN_NAME, SEQ_IN_INDEX FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA='lab03_perf' AND TABLE_NAME='alert_events' AND INDEX_NAME='idx_svc_created' "
                "ORDER BY SEQ_IN_INDEX",
            )
            cols = [r["COLUMN_NAME"] for r in idx_rows]
            exp = db.query_one(
                "primary",
                "EXPLAIN SELECT * FROM lab03_perf.alert_events "
                "WHERE service_name='payment-api' AND created_at >= '2026-12-20 00:00:00'",
            )
            ok2 = cols == ["service_name", "created_at"] and exp is not None and exp.get("type") != "ALL"
            d2 = f"idx_svc_created={cols}, EXPLAIN type={exp.get('type') if exp else None}"
        except Exception as exc:
            ok2, d2 = False, str(exc)
        res.append(_check("3.2", ok2, d2, emit))

        try:
            r100 = db.query_one("primary", "SELECT code FROM lab03_perf.incidents WHERE code='INC-100'")
            r999 = db.query_one("primary", "SELECT code FROM lab03_perf.incidents WHERE code='INC-999'")
            ok3 = bool(r100) and not bool(r999)
            d3 = f"INC-100 committed={bool(r100)}, INC-999 rolled back={not bool(r999)}"
        except Exception as exc:
            ok3, d3 = False, str(exc)
        res.append(_check("3.3", ok3, d3, emit))

        try:
            col = db.query_one(
                "primary",
                "SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA='lab03_perf' AND TABLE_NAME='incidents' AND COLUMN_NAME='ack_by'",
            )
            ok4 = bool(col and col["DATA_TYPE"] == "varchar" and int(col["CHARACTER_MAXIMUM_LENGTH"]) == 64)
            d4 = f"ack_by column present={bool(col)}"
        except Exception as exc:
            ok4, d4 = False, str(exc)
        res.append(_check("3.4", ok4, d4, emit))

    elif lab_id == 4:
        bkp = _read_answer(4, "04-01-backup.sql")
        ok1 = ("oncall_schedule" in bkp) and ("CHANGE MASTER TO" in bkp)
        res.append(_check("4.1", ok1, "answers/04-01-backup.sql has oncall_schedule + CHANGE MASTER TO", emit))

        txt2 = _read_answer(4, "04-02-binlog.txt")
        ok2 = ("mariadb-bin." in txt2) and ("-" in txt2)
        res.append(_check("4.2", ok2, "answers/04-02-binlog.txt captures SHOW BINARY LOGS & GTID", emit))

        try:
            cnt = db.query_one("primary", "SELECT COUNT(*) AS c FROM lab04_ops_restored.oncall_schedule")
            ok3 = bool(cnt and cnt["c"] == 5)
            d3 = f"lab04_ops_restored.oncall_schedule rows={cnt['c'] if cnt else 0}"
        except Exception as exc:
            ok3, d3 = False, str(exc)
        res.append(_check("4.3", ok3, d3, emit))

        txt4 = _read_answer(4, "04-04-pitr.txt")
        ok4 = ("binlog_expire_logs_seconds" in txt4) and ("604800" in txt4)
        res.append(_check("4.4", ok4, "answers/04-04-pitr.txt confirms 604800s binlog retention", emit))

    elif lab_id == 5:
        try:
            st = db.query_one("replica1", "SHOW REPLICA STATUS") or {}
            ok1 = (
                st.get("Slave_IO_Running") == "Yes"
                and st.get("Slave_SQL_Running") == "Yes"
                and str(st.get("Using_Gtid", "")).lower() == "slave_pos"
            )
            d1 = (
                f"IO={st.get('Slave_IO_Running')}, SQL={st.get('Slave_SQL_Running')}, "
                f"Using_Gtid={st.get('Using_Gtid')}"
            )
        except Exception as exc:
            ok1, d1 = False, str(exc)
        res.append(_check("5.1", ok1, d1, emit))

        try:
            p_row = db.query_one("primary", "SELECT service FROM lab05_repl.slo_metrics WHERE service='checkout-api'")
            r_row = db.query_one("replica1", "SELECT service FROM lab05_repl.slo_metrics WHERE service='checkout-api'")
            txt2 = _read_answer(5, "05-02-repl.txt")
            ok2 = bool(p_row and r_row) and ("1" in txt2) and ("checkout-api" in txt2)
            d2 = f"replicated checkout-api={bool(p_row and r_row)}, evidence file ok={bool(txt2)}"
        except Exception as exc:
            ok2, d2 = False, str(exc)
        res.append(_check("5.2", ok2, d2, emit))

        try:
            v = db.query_one(
                "replica1",
                "SELECT @@slave_parallel_threads AS thr, @@slave_parallel_mode AS mode",
            ) or {}
            st = db.query_one("replica1", "SHOW REPLICA STATUS") or {}
            ok3 = (
                int(v.get("thr", 0)) == 4
                and str(v.get("mode", "")).lower() == "optimistic"
                and st.get("Slave_SQL_Running") == "Yes"
            )
            d3 = f"threads={v.get('thr')}, mode={v.get('mode')}, SQL={st.get('Slave_SQL_Running')}"
        except Exception as exc:
            ok3, d3 = False, str(exc)
        res.append(_check("5.3", ok3, d3, emit))

        try:
            st2 = db.query_one("replica2", "SHOW REPLICA STATUS") or {}
            ok4 = (
                st2.get("Slave_IO_Running") == "Yes"
                and st2.get("Slave_SQL_Running") == "Yes"
                and int(st2.get("SQL_Delay", 0)) == 300
            )
            d4 = (
                f"replica2 IO={st2.get('Slave_IO_Running')}, SQL={st2.get('Slave_SQL_Running')}, "
                f"SQL_Delay={st2.get('SQL_Delay')}s"
            )
        except Exception as exc:
            ok4, d4 = False, str(exc)
        res.append(_check("5.4", ok4, d4, emit))

    elif lab_id == 6:
        txt1 = _read_answer(6, "06-01-kpis.txt")
        ok1 = all(
            k in txt1
            for k in (
                "Threads_running",
                "Threads_connected",
                "Innodb_buffer_pool_read_requests",
                "Innodb_buffer_pool_reads",
            )
        )
        res.append(_check("6.1", ok1, "answers/06-01-kpis.txt contains all 4 KPI counters", emit))

        try:
            missing = db.query_all(
                "primary",
                "SELECT t.TABLE_NAME FROM information_schema.TABLES t "
                "LEFT JOIN information_schema.TABLE_CONSTRAINTS c "
                "  ON t.TABLE_SCHEMA=c.TABLE_SCHEMA AND t.TABLE_NAME=c.TABLE_NAME AND c.CONSTRAINT_TYPE='PRIMARY KEY' "
                "WHERE t.TABLE_SCHEMA='lab06_triage' AND t.TABLE_TYPE='BASE TABLE' AND c.CONSTRAINT_NAME IS NULL",
            )
            ok2 = len(missing) == 0
            d2 = "All tables in lab06_triage have a PRIMARY KEY" if ok2 else f"Missing PK: {[m['TABLE_NAME'] for m in missing]}"
        except Exception as exc:
            ok2, d2 = False, str(exc)
        res.append(_check("6.2", ok2, d2, emit))

        try:
            st = db.query_one("replica1", "SHOW REPLICA STATUS") or {}
            hb = db.query_one("replica1", "SELECT label FROM lab06_triage.heartbeat WHERE label='sre-probe-ok'")
            ok3 = (
                st.get("Slave_IO_Running") == "Yes"
                and st.get("Slave_SQL_Running") == "Yes"
                and st.get("Seconds_Behind_Master") == 0
                and bool(hb)
            )
            d3 = (
                f"IO={st.get('Slave_IO_Running')}, SQL={st.get('Slave_SQL_Running')}, "
                f"Lag={st.get('Seconds_Behind_Master')}s, heartbeat={bool(hb)}"
            )
        except Exception as exc:
            ok3, d3 = False, str(exc)
        res.append(_check("6.3", ok3, d3, emit))

        txt4 = _read_answer(6, "06-04-diag.txt")
        ok4 = ("mariadb-primary" in txt4) and ("mariadb-replica1" in txt4) and ("Slave_SQL_Running: Yes" in txt4)
        res.append(_check("6.4", ok4, "answers/06-04-diag.txt captures 3-node status & SHOW REPLICA STATUS", emit))

    passed = sum(1 for r in res if r["status"] == "PASS")
    emit(f"Result: {passed}/{len(res)} exercises passed.")
    return res
