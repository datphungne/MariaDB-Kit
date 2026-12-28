"""
11 Labs · 47 Exercises cho MariaDB-KIT (MariaDB 12.3 LTS + Replication + SRE Monitoring).
Mỗi bài tập có:
  - knowledge (tiếng Việt: khái niệm, lệnh mẫu, lỗi hay gặp)
  - mission (đề bài rõ ràng)
  - pass_when (tiêu chí chấm tự động)
  - check_cmd (lệnh tự kiểm tra nhanh)
  - hint + docs (link official mariadb.com/docs)
  - solution (lời giải chuẩn đã kiểm chứng)
"""
from __future__ import annotations

from typing import Any

from lib.ops_labs import OPS_LABS

LABS: list[dict[str, Any]] = [
    # ------------------------------------------------------------------
    # LAB 01: Architecture, Filesystem & Core Config
    # ------------------------------------------------------------------
    {
        "id": 1,
        "title": "Kiến trúc, Filesystem & Cấu hình 12.3 LTS",
        "subtitle": "Làm quen 3 node MariaDB 12.3, tham số lõi InnoDB và metadata bảng",
        "focus": "Nền tảng",
        "exercises": [
            {
                "id": "1.1",
                "title": "Khảo sát phiên bản, datadir & Binary Log",
                "minutes": 5,
                "mission": (
                    "Kết nối vào node **Primary** (`m-pri`) và kiểm tra 4 biến hệ thống: "
                    "`@@version`, `@@datadir`, `@@server_id`, `@@binlog_format`.\n\n"
                    "Lưu kết quả vào file `answers/01-01-info.txt` (mỗi giá trị có mặt trong file)."
                ),
                "pass_when": "File `answers/01-01-info.txt` chứa số phiên bản `12.3`, đường dẫn `/var/lib/mysql`, `server_id` = `1` và `ROW`.",
                "check_cmd": "cat answers/01-01-info.txt",
                "hint": "Dùng `m-pri -e \"SELECT @@version, @@datadir, @@server_id, @@binlog_format\\G\" > answers/01-01-info.txt`.",
                "docs": [
                    {
                        "title": "Server System Variables",
                        "url": "https://mariadb.com/docs/server/server-management/variables-and-modes/server-system-variables",
                    },
                    {
                        "title": "Binary Log Overview",
                        "url": "https://mariadb.com/docs/server/server-management/server-monitoring-logs/binary-log",
                    },
                ],
                "solution": (
                    "m-pri -e \"SELECT @@version AS version, @@datadir AS datadir, "
                    "@@server_id AS server_id, @@binlog_format AS binlog_format\\G\" "
                    "> answers/01-01-info.txt"
                ),
                "knowledge": """## Là gì
MariaDB 12.3 LTS là nhánh hỗ trợ dài hạn mới nhất. Sau khi cài đặt trên Linux, dữ liệu bảng nằm trong `/var/lib/mysql/` (`@@datadir`), cấu hình tùy chỉnh nên đặt ở `/etc/mysql/conf.d/99-*.cnf` để không bị ghi đè khi nâng cấp.

| Biến hệ thống | Ý nghĩa vận hành |
|---|---|
| `@@version` | Phiên bản MariaDB đang chạy (nhánh `12.3.x` LTS) |
| `@@datadir` | Thư mục chứa `*.ibd`, `ibdata1`, `ib_logfile0`, Binary Log |
| `@@server_id` | Định danh duy nhất của node trong cụm Replication |
| `@@binlog_format` | Khuyến nghị `ROW` trên Production để tránh lệch dữ liệu |

## Lệnh mẫu
```bash
m-status
m-pri -e "SELECT @@version, @@datadir, @@server_id, @@binlog_format\\G"
```

## Lỗi hay gặp
- Dùng nhầm `m-rep1` thay vì `m-pri` (sẽ ra `server_id = 2`).
- Quên thư mục `answers/` khi redirect file kết quả.""",
            },
            {
                "id": "1.2",
                "title": "Kiểm tra tham số InnoDB & Snapshot Isolation",
                "minutes": 5,
                "mission": (
                    "Truy vấn 3 tham số lõi trên **Primary**: `innodb_buffer_pool_size`, `max_connections` "
                    "và `innodb_snapshot_isolation` (mặc định bật `ON` từ MariaDB 12.3).\n\n"
                    "Lưu kết quả vào `answers/01-02-params.txt`."
                ),
                "pass_when": "File `answers/01-02-params.txt` chứa đủ 3 tên biến cùng giá trị hiện tại trên Primary.",
                "check_cmd": "cat answers/01-02-params.txt",
                "hint": "Dùng `SHOW VARIABLES WHERE Variable_name IN (...)` rồi redirect ra file.",
                "docs": [
                    {
                        "title": "InnoDB System Variables",
                        "url": "https://mariadb.com/docs/server/server-usage/storage-engines/innodb/innodb-system-variables",
                    }
                ],
                "solution": (
                    "m-pri -e \"SHOW VARIABLES WHERE Variable_name IN "
                    "('innodb_buffer_pool_size','max_connections','innodb_snapshot_isolation');\" "
                    "> answers/01-02-params.txt"
                ),
                "knowledge": """## Là gì
- `innodb_buffer_pool_size`: vùng RAM đệm trang dữ liệu & index nóng của InnoDB (Production chuyên dụng thường đặt 60–75% RAM).
- `max_connections`: giới hạn số kết nối đồng thời tới `mariadbd`.
- `innodb_snapshot_isolation`: từ MariaDB 12.3 mặc định là `ON`, giúp phát hiện xung đột ghi đè dưới `REPEATABLE READ` bằng `ERROR 1020`.

## Lệnh mẫu
```sql
SHOW VARIABLES LIKE 'innodb_buffer_pool_size';
SHOW VARIABLES LIKE 'innodb_snapshot_isolation';
```""",
            },
            {
                "id": "1.3",
                "title": "Tạo Database & Bảng InnoDB chuẩn Production",
                "minutes": 6,
                "mission": (
                    "Trên **Primary** (`m-pri`), tạo database `lab01_app` (charset `utf8mb4`), "
                    "tạo bảng `services` dùng engine `InnoDB` gồm các cột:\n"
                    "- `id` INT AUTO_INCREMENT **PRIMARY KEY**\n"
                    "- `name` VARCHAR(64) NOT NULL UNIQUE\n"
                    "- `tier` VARCHAR(16) NOT NULL\n\n"
                    "Chèn tối thiểu **3 dịch vụ** (ví dụ `api-gateway`, `billing`, `alert-router`)."
                ),
                "pass_when": "Bảng `lab01_app.services` tồn tại với engine `InnoDB`, có `PRIMARY KEY` và có ≥ 3 dòng.",
                "check_cmd": "m-pri -e 'SELECT * FROM lab01_app.services;'",
                "hint": "Luôn khai báo `ENGINE=InnoDB DEFAULT CHARSET=utf8mb4` và `PRIMARY KEY` rõ ràng.",
                "docs": [
                    {
                        "title": "CREATE TABLE",
                        "url": "https://mariadb.com/docs/server/reference/sql-statements/data-definition/create/create-table",
                    }
                ],
                "solution": (
                    "m-pri <<'SQL'\n"
                    "CREATE DATABASE IF NOT EXISTS lab01_app CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"
                    "CREATE TABLE IF NOT EXISTS lab01_app.services (\n"
                    "  id INT AUTO_INCREMENT PRIMARY KEY,\n"
                    "  name VARCHAR(64) NOT NULL UNIQUE,\n"
                    "  tier VARCHAR(16) NOT NULL\n"
                    ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;\n"
                    "INSERT IGNORE INTO lab01_app.services (name, tier) VALUES\n"
                    "  ('api-gateway', 'tier-1'),\n"
                    "  ('billing', 'tier-1'),\n"
                    "  ('alert-router', 'tier-0');\n"
                    "SQL"
                ),
                "knowledge": """## Vì sao bắt buộc có Primary Key?
Trong InnoDB, Primary Key chính là **Clustered Index** (dữ liệu nằm trực tiếp ở nút lá). Khi bật Replication định dạng `ROW`, bảng thiếu Primary Key sẽ buộc Replica phải quét toàn bảng (`Full Table Scan`) cho từng dòng `UPDATE`/`DELETE`, gây Lag nghiêm trọng.

## Lỗi hay gặp
- Dùng `utf8` (3-byte cũ) thay vì `utf8mb4`.
- Quên `PRIMARY KEY` trên bảng log/event.""",
            },
            {
                "id": "1.4",
                "title": "Tra cứu Metadata bảng trong information_schema",
                "minutes": 5,
                "mission": (
                    "Truy vấn `information_schema.TABLES` trên **Primary** để lấy `TABLE_NAME`, `ENGINE`, "
                    "`TABLE_COLLATION` và `TABLE_ROWS` của bảng `lab01_app.services`, lưu vào `answers/01-04-meta.txt`."
                ),
                "pass_when": "File `answers/01-04-meta.txt` có tên bảng `services`, `InnoDB` và `utf8mb4`.",
                "check_cmd": "cat answers/01-04-meta.txt",
                "hint": "Lọc theo `WHERE TABLE_SCHEMA='lab01_app' AND TABLE_NAME='services'`.",
                "docs": [
                    {
                        "title": "Information Schema TABLES Table",
                        "url": "https://mariadb.com/docs/server/reference/system-tables/information-schema/information-schema-tables/information-schema-tables-table",
                    }
                ],
                "solution": (
                    "m-pri -e \"SELECT TABLE_NAME, ENGINE, TABLE_COLLATION, TABLE_ROWS "
                    "FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA='lab01_app' AND TABLE_NAME='services';\" "
                    "> answers/01-04-meta.txt"
                ),
                "knowledge": """## Là gì
`information_schema.TABLES` là nơi nhanh nhất để kiểm tra toàn bộ database có bảng nào đang dùng nhầm `MyISAM`/`MEMORY` hay dung lượng `.ibd` nào đang phình to trên Production.

## Lệnh kiểm tra nhanh Production
```sql
SELECT TABLE_SCHEMA, TABLE_NAME, ENGINE,
       ROUND((DATA_LENGTH + INDEX_LENGTH)/1024/1024, 2) AS size_mb
FROM information_schema.TABLES
WHERE TABLE_SCHEMA NOT IN ('mysql','information_schema','performance_schema','sys')
ORDER BY size_mb DESC LIMIT 10;
```""",
            },
        ],
    },
    # ------------------------------------------------------------------
    # LAB 02: Security, RBAC Roles & Least Privilege
    # ------------------------------------------------------------------
    {
        "id": 2,
        "title": "Bảo mật, RBAC Roles & Nguyên tắc Tối thiểu",
        "subtitle": "Quản trị Role, tài khoản Grafana chỉ đọc và user Replication tách biệt",
        "focus": "Bảo mật",
        "exercises": [
            {
                "id": "2.1",
                "title": "Tạo RBAC Roles cho SRE Monitoring",
                "minutes": 5,
                "mission": (
                    "Database `lab02_mon` đã được khởi tạo sẵn trên **Primary**.\n\n"
                    "Tạo 2 Role trên Primary:\n"
                    "- `sre_readonly`: chỉ có quyền `SELECT` trên `lab02_mon.*`\n"
                    "- `sre_writer`: có quyền `SELECT, INSERT, UPDATE` trên `lab02_mon.*`"
                ),
                "pass_when": "Cả 2 Role `sre_readonly` và `sre_writer` tồn tại với đúng quyền trên `lab02_mon.*`.",
                "check_cmd": "m-pri -e \"SHOW GRANTS FOR 'sre_readonly'; SHOW GRANTS FOR 'sre_writer';\"",
                "hint": "Dùng `CREATE ROLE IF NOT EXISTS ...; GRANT ... TO ...;`.",
                "docs": [
                    {
                        "title": "Roles Overview",
                        "url": "https://mariadb.com/docs/server/reference/sql-statements/account-management-sql-statements/roles",
                    }
                ],
                "solution": (
                    "m-pri <<'SQL'\n"
                    "CREATE ROLE IF NOT EXISTS sre_readonly;\n"
                    "CREATE ROLE IF NOT EXISTS sre_writer;\n"
                    "GRANT SELECT ON lab02_mon.* TO sre_readonly;\n"
                    "GRANT SELECT, INSERT, UPDATE ON lab02_mon.* TO sre_writer;\n"
                    "SQL"
                ),
                "knowledge": """## Là gì
MariaDB hỗ trợ **RBAC Roles** native: thay vì gán quyền rời rạc cho hàng chục tài khoản, ta gán quyền vào Role (`sre_readonly`, `sre_writer`) rồi gán Role cho từng user.

## Lệnh mẫu
```sql
CREATE ROLE sre_readonly;
GRANT SELECT ON lab02_mon.* TO sre_readonly;
GRANT sre_readonly TO 'grafana'@'%';
SET DEFAULT ROLE sre_readonly FOR 'grafana'@'%';
```

## Lỗi hay gặp
- Quên `SET DEFAULT ROLE` khiến user đăng nhập xong vẫn chưa kích hoạt quyền của Role.""",
            },
            {
                "id": "2.2",
                "title": "Tạo user Grafana chỉ đọc với Default Role",
                "minutes": 6,
                "mission": (
                    "Tạo tài khoản `'grafana'@'%'` với mật khẩu `'GrafanaLab#2026'` trên **Primary**, "
                    "gán Role `sre_readonly` và đặt `sre_readonly` làm **DEFAULT ROLE** cho user này.\n\n"
                    "Thử đăng nhập bằng user `grafana` để `SELECT` bảng `lab02_mon.alerts`."
                ),
                "pass_when": "User `'grafana'@'%'` kết nối được, đọc được `lab02_mon.alerts` và bị từ chối khi thử `INSERT`.",
                "check_cmd": "mariadb -h mariadb-primary -ugrafana -p'GrafanaLab#2026' -e 'SELECT * FROM lab02_mon.alerts;'",
                "hint": "Sau `GRANT sre_readonly TO 'grafana'@'%'`, nhớ chạy `SET DEFAULT ROLE sre_readonly FOR 'grafana'@'%'`.",
                "docs": [
                    {
                        "title": "SET DEFAULT ROLE",
                        "url": "https://mariadb.com/docs/server/reference/sql-statements/account-management-sql-statements/set-default-role",
                    }
                ],
                "solution": (
                    "m-pri <<'SQL'\n"
                    "CREATE USER IF NOT EXISTS 'grafana'@'%' IDENTIFIED BY 'GrafanaLab#2026';\n"
                    "GRANT sre_readonly TO 'grafana'@'%';\n"
                    "SET DEFAULT ROLE sre_readonly FOR 'grafana'@'%';\n"
                    "SQL"
                ),
                "knowledge": """## Vì sao Dashboard phải dùng tài khoản Read-Only?
Tài khoản kết nối từ Grafana / BI chỉ cần quyền `SELECT` trên schema giám sát. Nếu bị lộ token/datasource config, kẻ tấn công cũng không thể sửa hay xóa bảng dữ liệu.

## Kiểm tra quyền hiệu lực
```bash
mariadb -h mariadb-primary -ugrafana -p'GrafanaLab#2026' -e "SELECT CURRENT_ROLE(); SHOW GRANTS;"
```""",
            },
            {
                "id": "2.3",
                "title": "Tạo tài khoản Replication theo nguyên tắc tối thiểu",
                "minutes": 5,
                "mission": (
                    "Trên **Primary**, tạo tài khoản `'repl_lab'@'%'` với mật khẩu `'ReplPass#2026'` "
                    "và **chỉ cấp đúng** quyền `REPLICATION SLAVE ON *.*` (tuyệt đối không cấp `ALL PRIVILEGES` hay `SUPER`)."
                ),
                "pass_when": "`'repl_lab'@'%'` có quyền `REPLICATION SLAVE` và KHÔNG có quyền `SUPER` hay `ALL PRIVILEGES`.",
                "check_cmd": "m-pri -e \"SHOW GRANTS FOR 'repl_lab'@'%';\"",
                "hint": "`GRANT REPLICATION SLAVE ON *.* TO 'repl_lab'@'%' IDENTIFIED BY 'ReplPass#2026';`.",
                "docs": [
                    {
                        "title": "Setting Up Replication",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/standard-replication/setting-up-replication",
                    }
                ],
                "solution": (
                    "m-pri <<'SQL'\n"
                    "CREATE USER IF NOT EXISTS 'repl_lab'@'%' IDENTIFIED BY 'ReplPass#2026';\n"
                    "GRANT REPLICATION SLAVE ON *.* TO 'repl_lab'@'%';\n"
                    "FLUSH PRIVILEGES;\n"
                    "SQL"
                ),
                "knowledge": """## Nguyên tắc tách tài khoản Replication
Replica chỉ cần đọc luồng Binary Log từ Primary nên chỉ cần duy nhất quyền `REPLICATION SLAVE`. Không dùng chung user `root` cho Replication để tránh lộ toàn quyền quản trị nếu tệp `master.info` hoặc cấu hình bị rò rỉ.""",
            },
            {
                "id": "2.4",
                "title": "Kiểm toán (Audit) tài khoản có quyền SUPER",
                "minutes": 5,
                "mission": (
                    "Cờ `read_only=ON` trên Replica **không chặn** tài khoản có quyền `SUPER` hoặc `READ_ONLY ADMIN`.\n\n"
                    "Truy vấn bảng `mysql.global_priv` hoặc `mysql.user` trên **Primary** để liệt kê tất cả `User` và `Host` "
                    "đang có `Super_priv = 'Y'`, lưu vào `answers/02-04-audit.txt`."
                ),
                "pass_when": "File `answers/02-04-audit.txt` liệt kê được tài khoản `root` có quyền `SUPER` và không chứa `repl_lab` hay `grafana`.",
                "check_cmd": "cat answers/02-04-audit.txt",
                "hint": "Dùng `SELECT User, Host, Super_priv FROM mysql.user WHERE Super_priv='Y';`.",
                "docs": [
                    {
                        "title": "Read-Only Mode & READ_ONLY ADMIN",
                        "url": "https://mariadb.com/docs/server/server-management/variables-and-modes/server-system-variables#read_only",
                    }
                ],
                "solution": (
                    "m-pri -e \"SELECT User, Host, Super_priv FROM mysql.user WHERE Super_priv='Y';\" "
                    "> answers/02-04-audit.txt"
                ),
                "knowledge": """## Cảnh báo Production quan trọng
Rất nhiều sự cố Data Drift (lệch dữ liệu giữa Primary và Replica) xảy ra vì cronjob hoặc ứng dụng dùng tài khoản có quyền `SUPER`, nên vẫn ghi lọt vào Replica dù đã bật `read_only=ON`. Luôn kiểm toán định kỳ danh sách tài khoản có `Super_priv='Y'`.""",
            },
        ],
    },
    # ------------------------------------------------------------------
    # LAB 03: B-Tree Index, EXPLAIN & InnoDB Transactions
    # ------------------------------------------------------------------
    {
        "id": 3,
        "title": "Index B+Tree, EXPLAIN & InnoDB Transactions",
        "subtitle": "Chẩn đoán Full Table Scan, tối ưu composite index và ALTER ALGORITHM=INSTANT",
        "focus": "Hiệu năng",
        "exercises": [
            {
                "id": "3.1",
                "title": "Bắt bệnh Full Table Scan bằng EXPLAIN",
                "minutes": 5,
                "mission": (
                    "Bảng `lab03_perf.alert_events` đã được nạp sẵn 5.000 dòng nhưng chưa có index cho cột truy vấn.\n\n"
                    "Chạy `EXPLAIN` trên **Primary** cho truy vấn:\n"
                    "`SELECT * FROM lab03_perf.alert_events WHERE service_name = 'payment-api' AND created_at >= '2026-12-20 00:00:00';`\n\n"
                    "Lưu kết quả `EXPLAIN` vào `answers/03-01-before.txt`."
                ),
                "pass_when": "File `answers/03-01-before.txt` ghi nhận kế hoạch thực thi `ALL` (Full Table Scan) trên `alert_events`.",
                "check_cmd": "cat answers/03-01-before.txt",
                "hint": "Dùng `m-pri -e \"EXPLAIN SELECT ...\" > answers/03-01-before.txt`.",
                "docs": [
                    {
                        "title": "EXPLAIN Overview",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/optimization-and-tuning/query-optimizations/explain",
                    }
                ],
                "solution": (
                    "m-pri -e \"EXPLAIN SELECT * FROM lab03_perf.alert_events "
                    "WHERE service_name = 'payment-api' AND created_at >= '2026-12-20 00:00:00';\" "
                    "> answers/03-01-before.txt"
                ),
                "knowledge": """## Đọc nhanh EXPLAIN trong 10 giây
| Cột | Cần chú ý |
|---|---|
| `type` | `ALL` = quét toàn bảng (xấu); `range` / `ref` / `eq_ref` / `const` = dùng B+Tree tốt |
| `key` | Index thực sự được Optimizer chọn (`NULL` = không dùng index) |
| `rows` | Ước lượng số dòng phải đọc |
| `Extra` | `Using filesort` / `Using temporary` cảnh báo sắp xếp nặng |""",
            },
            {
                "id": "3.2",
                "title": "Tạo Composite B+Tree Index tối ưu truy vấn",
                "minutes": 6,
                "mission": (
                    "Tạo composite index tên `idx_svc_created` trên bảng `lab03_perf.alert_events` "
                    "với thứ tự cột `(service_name, created_at)` (cột so sánh bằng `=` đặt trước cột khoảng `>=`)."
                ),
                "pass_when": "Index `idx_svc_created` tồn tại đúng thứ tự cột và `EXPLAIN` truy vấn ở 3.1 chuyển từ `ALL` sang `range`.",
                "check_cmd": "m-pri -e \"EXPLAIN SELECT * FROM lab03_perf.alert_events WHERE service_name='payment-api' AND created_at >= '2026-12-20 00:00:00';\"",
                "hint": "`CREATE INDEX idx_svc_created ON lab03_perf.alert_events (service_name, created_at);`.",
                "docs": [
                    {
                        "title": "Getting Started with Indexes",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/optimization-and-tuning/optimization-and-indexes/getting-started-with-indexes",
                    }
                ],
                "solution": (
                    "m-pri -e \"CREATE INDEX idx_svc_created ON lab03_perf.alert_events (service_name, created_at);\""
                ),
                "knowledge": """## Quy tắc cột trong Composite Index (Leftmost Prefix)
Với điều kiện `WHERE service_name = '...' AND created_at >= '...'`, luôn đặt cột **so sánh bằng (`=`) đứng trước** và cột **so sánh khoảng (`>=`, `BETWEEN`) đứng sau** để tận dụng tối đa cây B+Tree.""",
            },
            {
                "id": "3.3",
                "title": "Kiểm chứng Atomicity & ROLLBACK trong InnoDB",
                "minutes": 5,
                "mission": (
                    "Trên bảng `lab03_perf.incidents`, thực hiện một Transaction: `BEGIN`, chèn một bản ghi `INC-999` rồi `ROLLBACK` "
                    "để kiểm chứng bản ghi không tồn tại; sau đó chèn và `COMMIT` bản ghi `INC-100` (`severity='P1'`, `status='OPEN'`)."
                ),
                "pass_when": "Bảng `lab03_perf.incidents` chứa `INC-100` và KHÔNG chứa `INC-999`.",
                "check_cmd": "m-pri -e 'SELECT * FROM lab03_perf.incidents;'",
                "hint": "Dùng `START TRANSACTION; ... ROLLBACK;` rồi `START TRANSACTION; ... COMMIT;`.",
                "docs": [
                    {
                        "title": "START TRANSACTION / COMMIT / ROLLBACK",
                        "url": "https://mariadb.com/docs/server/reference/sql-statements/transactions/start-transaction",
                    }
                ],
                "solution": (
                    "m-pri <<'SQL'\n"
                    "START TRANSACTION;\n"
                    "INSERT INTO lab03_perf.incidents (code, severity, status) VALUES ('INC-999', 'P3', 'TEST');\n"
                    "ROLLBACK;\n"
                    "START TRANSACTION;\n"
                    "INSERT INTO lab03_perf.incidents (code, severity, status) VALUES ('INC-100', 'P1', 'OPEN');\n"
                    "COMMIT;\n"
                    "SQL"
                ),
                "knowledge": """## Cơ chế bên dưới
Khi `ROLLBACK`, InnoDB đọc **Undo Log** để hoàn tác sạch sẽ thay đổi trong Buffer Pool. Khi `COMMIT`, InnoDB `fsync` bản ghi vào **Redo Log (WAL)** rồi trả kết quả thành công ngay lập tức.""",
            },
            {
                "id": "3.4",
                "title": "Thay đổi Schema không khóa bảng với ALGORITHM=INSTANT",
                "minutes": 5,
                "mission": (
                    "Thêm cột `ack_by VARCHAR(64) DEFAULT NULL` vào bảng `lab03_perf.incidents` bằng cú pháp "
                    "`ALTER TABLE ... ALGORITHM=INSTANT` để tránh rebuild toàn bộ bảng và giảm thời gian giữ Metadata Lock."
                ),
                "pass_when": "Cột `ack_by` (`varchar(64)`) tồn tại trong bảng `lab03_perf.incidents`.",
                "check_cmd": "m-pri -e 'DESCRIBE lab03_perf.incidents;'",
                "hint": "`ALTER TABLE lab03_perf.incidents ADD COLUMN ack_by VARCHAR(64) DEFAULT NULL, ALGORITHM=INSTANT;`.",
                "docs": [
                    {
                        "title": "InnoDB Online DDL & ALGORITHM=INSTANT",
                        "url": "https://mariadb.com/docs/server/server-usage/storage-engines/innodb/innodb-online-ddl-overview",
                    }
                ],
                "solution": (
                    "m-pri -e \"ALTER TABLE lab03_perf.incidents ADD COLUMN ack_by VARCHAR(64) DEFAULT NULL, ALGORITHM=INSTANT;\""
                ),
                "knowledge": """## Tránh treo Production khi ALTER bảng lớn
Trên MariaDB, `ALGORITHM=INSTANT` chỉ cập nhật metadata trong vài mili-giây mà không sao chép dữ liệu bảng — đồng thời tránh gây đột biến Replication Lag như lệnh `ALTER` kiểu `COPY` truyền thống.""",
            },
        ],
    },
    # ------------------------------------------------------------------
    # LAB 04: Backup & Point-in-Time Recovery (PITR)
    # ------------------------------------------------------------------
    {
        "id": 4,
        "title": "Backup nhất quán & Point-in-Time Recovery",
        "subtitle": "Sao lưu không khóa bảng với mariadb-dump, ghi nhận tọa độ Binlog/GTID và khôi phục",
        "focus": "Backup & DR",
        "exercises": [
            {
                "id": "4.1",
                "title": "Sao lưu nhất quán bằng mariadb-dump",
                "minutes": 6,
                "mission": (
                    "Database `lab04_ops` chứa bảng lịch trực `oncall_schedule` (5 dòng).\n\n"
                    "Thực hiện sao lưu nhất quán không khóa bảng bằng `m-dump` với cờ `--single-transaction` "
                    "và `--master-data=2` vào file `answers/04-01-backup.sql`."
                ),
                "pass_when": "File `answers/04-01-backup.sql` tồn tại, chứa câu lệnh tạo bảng `oncall_schedule` và dòng comment `CHANGE MASTER TO`.",
                "check_cmd": "grep -E 'CHANGE MASTER TO|oncall_schedule' answers/04-01-backup.sql | head -n 5",
                "hint": "Dùng `m-dump --single-transaction --master-data=2 --databases lab04_ops > answers/04-01-backup.sql`.",
                "docs": [
                    {
                        "title": "mariadb-dump Documentation",
                        "url": "https://mariadb.com/docs/server/clients-and-utilities/backup-restore-and-import-clients/mariadb-dump",
                    }
                ],
                "solution": (
                    "m-dump --single-transaction --master-data=2 --databases lab04_ops > answers/04-01-backup.sql"
                ),
                "knowledge": """## Ý nghĩa 2 cờ quan trọng
- `--single-transaction`: mở một giao dịch `REPEATABLE READ` (MVCC snapshot) để sao lưu nhất quán toàn bộ bảng InnoDB mà **không khóa ghi**.
- `--master-data=2`: ghi tọa độ Binary Log (`MASTER_LOG_FILE`, `MASTER_LOG_POS`) dưới dạng comment ở đầu file SQL để làm mốc bắt đầu cho PITR.""",
            },
            {
                "id": "4.2",
                "title": "Kiểm tra danh sách Binary Log & tọa độ GTID",
                "minutes": 5,
                "mission": (
                    "Chạy `SHOW BINARY LOGS;` và `SELECT @@gtid_current_pos;` trên **Primary**, "
                    "lưu kết quả vào `answers/04-02-binlog.txt`."
                ),
                "pass_when": "File `answers/04-02-binlog.txt` chứa tên tệp `mariadb-bin.` và chuỗi GTID hiện tại.",
                "check_cmd": "cat answers/04-02-binlog.txt",
                "hint": "Ghép 2 lệnh `m-pri -e ...` rồi redirect bằng `>` và `>>`.",
                "docs": [
                    {
                        "title": "SHOW BINARY LOGS",
                        "url": "https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/show/show-binary-logs",
                    }
                ],
                "solution": (
                    "m-pri -e 'SHOW BINARY LOGS;' > answers/04-02-binlog.txt && "
                    "m-pri -e 'SELECT @@gtid_current_pos AS gtid_pos;' >> answers/04-02-binlog.txt"
                ),
                "knowledge": """## Binary Log & PITR
Để thực hiện Point-in-Time Recovery, hệ thống cần 2 thứ:
1. Bản Full Backup tại mốc T0 (kèm vị trí Binlog/GTID).
2. Chuỗi tệp Binary Log liên tục từ mốc T0 đến ngay trước thời điểm xảy ra lệnh xóa nhầm.""",
            },
            {
                "id": "4.3",
                "title": "Khôi phục dữ liệu sau sự cố xóa nhầm vào DB đối chiếu",
                "minutes": 6,
                "mission": (
                    "Giả lập sự cố: chạy `DELETE FROM lab04_ops.oncall_schedule;` trên Primary (xóa nhầm toàn bộ lịch trực).\n\n"
                    "Khôi phục lại dữ liệu từ bản sao lưu `answers/04-01-backup.sql` vào một database riêng tên "
                    "`lab04_ops_restored` (hoặc khôi phục thẳng lại `lab04_ops`) sao cho `lab04_ops_restored.oncall_schedule` "
                    "có đủ **5 dòng** nguyên vẹn."
                ),
                "pass_when": "Bảng `lab04_ops_restored.oncall_schedule` tồn tại trên Primary và có đủ 5 dòng.",
                "check_cmd": "m-pri -e 'SELECT COUNT(*) FROM lab04_ops_restored.oncall_schedule;'",
                "hint": "Tạo DB `lab04_ops_restored`, thay tên DB trong file dump bằng `sed 's/lab04_ops/lab04_ops_restored/g'` rồi pipe vào `m-pri`.",
                "docs": [
                    {
                        "title": "Using mariadb-binlog for PITR",
                        "url": "https://mariadb.com/docs/server/clients-and-utilities/logging-tools/mariadb-binlog/using-mariadb-binlog",
                    }
                ],
                "solution": (
                    "m-pri -e 'DELETE FROM lab04_ops.oncall_schedule;' && "
                    "sed 's/`lab04_ops`/`lab04_ops_restored`/g' answers/04-01-backup.sql | m-pri"
                ),
                "knowledge": """## Thực hành an toàn khi khôi phục Production
Luôn ưu tiên restore vào một database hoặc instance tách biệt (`*_restored`) để kiểm tra đủ số dòng và toàn vẹn dữ liệu trước khi chuyển đổi hoặc đồng bộ ngược vào bảng chính.""",
            },
            {
                "id": "4.4",
                "title": "Kiểm tra chính sách lưu trữ Binary Log (Retention)",
                "minutes": 4,
                "mission": (
                    "Kiểm tra tham số `binlog_expire_logs_seconds` trên **Primary** và ghi giá trị đó vào "
                    "`answers/04-04-pitr.txt`."
                ),
                "pass_when": "File `answers/04-04-pitr.txt` chứa tên biến `binlog_expire_logs_seconds` và giá trị `604800` (7 ngày).",
                "check_cmd": "cat answers/04-04-pitr.txt",
                "hint": "Chạy `SHOW VARIABLES LIKE 'binlog_expire_logs_seconds';`.",
                "docs": [
                    {
                        "title": "binlog_expire_logs_seconds",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/standard-replication/replication-and-binary-log-system-variables#binlog_expire_logs_seconds",
                    }
                ],
                "solution": (
                    "m-pri -e \"SHOW VARIABLES LIKE 'binlog_expire_logs_seconds';\" > answers/04-04-pitr.txt"
                ),
                "knowledge": """## Lưu ý phiên bản MariaDB mới
Tham số `expire_logs_days` đã cũ; trên MariaDB 12.3 ưu tiên dùng `binlog_expire_logs_seconds` (ví dụ `604800` = 7 ngày). Đặt quá ngắn sẽ làm Replica ngoại tuyến bị gãy chuỗi đồng bộ và mất khả năng PITR.""",
            },
        ],
    },
    # ------------------------------------------------------------------
    # LAB 05: MariaDB Replication (Core Focus!)
    # ------------------------------------------------------------------
    {
        "id": 5,
        "title": "MariaDB Replication — GTID, Parallel & Delayed",
        "subtitle": "Trọng tâm: Dựng cụm Primary → Replica 1 (GTID + Parallel) & Replica 2 (Delayed DR)",
        "focus": "Trọng tâm",
        "exercises": [
            {
                "id": "5.1",
                "title": "Thiết lập GTID Replication (Primary → Replica 1)",
                "minutes": 8,
                "mission": (
                    "Tài khoản Replication `'repl_user'@'%'` (mật khẩu `'ReplSecret#2026'`) đã sẵn sàng trên **Primary**.\n\n"
                    "Trên **Replica 1** (`m-rep1`), cấu hình đồng bộ từ `mariadb-primary` bằng GTID (`MASTER_USE_GTID=slave_pos`) "
                    "và khởi chạy Replication (`START REPLICA;`)."
                ),
                "pass_when": "Trên `mariadb-replica1`, cả `Slave_IO_Running` và `Slave_SQL_Running` đều là `Yes`, `Using_Gtid = Slave_Pos`.",
                "check_cmd": "m-rep1 -e 'SHOW REPLICA STATUS\\G' | grep -E 'Master_Host|Running:|Using_Gtid|Seconds_Behind'",
                "hint": "Trên `m-rep1`: `STOP REPLICA; CHANGE MASTER TO MASTER_HOST='mariadb-primary', MASTER_USER='repl_user', MASTER_PASSWORD='ReplSecret#2026', MASTER_USE_GTID=slave_pos; START REPLICA;`.",
                "docs": [
                    {
                        "title": "Global Transaction ID (GTID)",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/standard-replication/gtid",
                    },
                    {
                        "title": "CHANGE MASTER TO",
                        "url": "https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/replication-statements/change-master-to",
                    },
                ],
                "solution": (
                    "m-rep1 <<'SQL'\n"
                    "STOP REPLICA;\n"
                    "RESET REPLICA ALL;\n"
                    "SET GLOBAL gtid_slave_pos = '';\n"
                    "CHANGE MASTER TO\n"
                    "  MASTER_HOST='mariadb-primary',\n"
                    "  MASTER_PORT=3306,\n"
                    "  MASTER_USER='repl_user',\n"
                    "  MASTER_PASSWORD='ReplSecret#2026',\n"
                    "  MASTER_USE_GTID=slave_pos;\n"
                    "START REPLICA;\n"
                    "SQL"
                ),
                "knowledge": """## Luồng 6 bước MariaDB Replication
```text
Primary: Commit (InnoDB) ─► Binary Log (GTID) ─► Binlog Dump Thread
                                                        │ (TCP/3306)
Replica: InnoDB ◄─ SQL / Parallel Workers ◄─ Relay Log ◄─ I/O Thread
```

## Cú pháp hiện đại trên MariaDB 12.3
- Khởi chạy / dừng: `START REPLICA;` / `STOP REPLICA;`
- Kiểm tra trạng thái: `SHOW REPLICA STATUS\\G`
- Kết nối bằng GTID: `MASTER_USE_GTID = slave_pos` (tự động bám theo vị trí giao dịch, không cần ghi nhớ tên file binlog và byte offset thủ công).""",
            },
            {
                "id": "5.2",
                "title": "Kiểm chứng luồng đồng bộ & cơ chế read_only=ON",
                "minutes": 6,
                "mission": (
                    "Trên **Primary** (`m-pri`), chèn 1 bản ghi SLO vào bảng `lab05_repl.slo_metrics` "
                    "(`service='checkout-api'`, `availability=99.95`).\n\n"
                    "Xác nhận bản ghi tự động xuất hiện trên **Replica 1** (`m-rep1`) và lưu kết quả kiểm tra "
                    "`@@read_only` của Replica 1 vào `answers/05-02-repl.txt`."
                ),
                "pass_when": "`checkout-api` xuất hiện trên cả Primary và Replica 1, đồng thời `answers/05-02-repl.txt` ghi nhận `read_only = 1`.",
                "check_cmd": "m-rep1 -e 'SELECT * FROM lab05_repl.slo_metrics; SELECT @@read_only;'",
                "hint": "Chèn dữ liệu trên `m-pri` (không chèn trên `m-rep1`), chờ ~1 giây rồi truy vấn `m-rep1`.",
                "docs": [
                    {
                        "title": "Standard Replication Overview",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/standard-replication",
                    }
                ],
                "solution": (
                    "m-pri -e \"INSERT INTO lab05_repl.slo_metrics (service, availability) VALUES ('checkout-api', 99.95);\" && "
                    "sleep 1 && "
                    "m-rep1 -e \"SELECT @@server_id AS id, @@read_only AS read_only; SELECT * FROM lab05_repl.slo_metrics;\" "
                    "> answers/05-02-repl.txt"
                ),
                "knowledge": """## Bảo vệ Replica khỏi Data Drift
- Mọi thao tác ghi từ ứng dụng chỉ đi vào **Primary**.
- Trên Replica luôn bật `read_only=ON` để chặn ghi nhầm từ user thông thường.
- Lưu ý: khi dùng `root` (có quyền `SUPER`) trên Replica vẫn ghi được — đó là lý do Production phải tách riêng tài khoản ứng dụng không có `SUPER`.""",
            },
            {
                "id": "5.3",
                "title": "Tinh chỉnh Parallel Replication (Optimistic)",
                "minutes": 6,
                "mission": (
                    "Để giảm Replication Lag khi Primary nhận nhiều giao dịch đồng thời, hãy cấu hình trực tuyến trên "
                    "**Replica 1** (`m-rep1`):\n"
                    "- `slave_parallel_threads = 4`\n"
                    "- `slave_parallel_mode = 'optimistic'`\n\n"
                    "Lưu ý: cần `STOP REPLICA` trước khi thay đổi `slave_parallel_threads`, sau đó `START REPLICA` lại."
                ),
                "pass_when": "Trên `mariadb-replica1`, `@@slave_parallel_threads = 4`, `@@slave_parallel_mode = 'optimistic'` và Replication đang chạy bình thường.",
                "check_cmd": "m-rep1 -e \"SELECT @@slave_parallel_threads, @@slave_parallel_mode;\"",
                "hint": "Chạy `STOP REPLICA; SET GLOBAL slave_parallel_threads=4; SET GLOBAL slave_parallel_mode='optimistic'; START REPLICA;`.",
                "docs": [
                    {
                        "title": "Parallel Replication",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/standard-replication/parallel-replication",
                    }
                ],
                "solution": (
                    "m-rep1 <<'SQL'\n"
                    "STOP REPLICA;\n"
                    "SET GLOBAL slave_parallel_threads = 4;\n"
                    "SET GLOBAL slave_parallel_mode = 'optimistic';\n"
                    "START REPLICA;\n"
                    "SQL"
                ),
                "knowledge": """## Chế độ Parallel Replication trong MariaDB
- `conservative`: chỉ chạy song song các giao dịch đã group-commit cùng lúc trên Primary.
- `optimistic` (khuyến nghị): mạnh dạn chạy song song nhiều giao dịch hơn trên Replica; nếu phát hiện xung đột khóa thì tự động rollback và chạy lại theo đúng thứ tự — giảm Lag rõ rệt.""",
            },
            {
                "id": "5.4",
                "title": "Cấu hình Delayed Replica (Guardrail chống xóa nhầm)",
                "minutes": 7,
                "mission": (
                    "Cấu hình **Replica 2** (`m-rep2`) làm **Delayed Replica** (Case Study SRE chống lỗi cronjob retention/xóa nhầm):\n"
                    "- Kết nối GTID tới `mariadb-primary` bằng `'repl_user'` / `'ReplSecret#2026'`\n"
                    "- Đặt độ trễ chủ đích `MASTER_DELAY = 300` (5 phút)\n"
                    "- Khởi chạy `START REPLICA;`"
                ),
                "pass_when": "Trên `mariadb-replica2`, `Slave_IO_Running=Yes`, `Slave_SQL_Running=Yes` và `SQL_Delay = 300`.",
                "check_cmd": "m-rep2 -e 'SHOW REPLICA STATUS\\G' | grep -E 'Running:|SQL_Delay|Using_Gtid'",
                "hint": "Thêm `MASTER_DELAY=300` vào câu lệnh `CHANGE MASTER TO ...` trên `m-rep2`.",
                "docs": [
                    {
                        "title": "Delayed Replication",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/standard-replication/delayed-replication",
                    }
                ],
                "solution": (
                    "m-rep2 <<'SQL'\n"
                    "STOP REPLICA;\n"
                    "RESET REPLICA ALL;\n"
                    "SET GLOBAL gtid_slave_pos = '';\n"
                    "CHANGE MASTER TO\n"
                    "  MASTER_HOST='mariadb-primary',\n"
                    "  MASTER_PORT=3306,\n"
                    "  MASTER_USER='repl_user',\n"
                    "  MASTER_PASSWORD='ReplSecret#2026',\n"
                    "  MASTER_USE_GTID=slave_pos,\n"
                    "  MASTER_DELAY=300;\n"
                    "START REPLICA;\n"
                    "SQL"
                ),
                "knowledge": """## Delayed Replica trong vận hành SRE
I/O Thread vẫn kéo Binary Log về Relay Log **tức thời**, chỉ có SQL Thread chờ đủ `MASTER_DELAY` giây mới áp dụng. Nếu có script xóa nhầm bảng trong cửa sổ đó, SRE chỉ cần `STOP REPLICA SQL_THREAD;` và chạy `START REPLICA UNTIL master_gtid_pos = '...'` ngay trước lệnh lỗi.""",
            },
        ],
    },
    # ------------------------------------------------------------------
    # LAB 06: SRE Monitoring, KPIs & Troubleshooting
    # ------------------------------------------------------------------
    {
        "id": 6,
        "title": "SRE Monitoring, KPIs & Xử lý sự cố Replication",
        "subtitle": "Đo Buffer Pool Hit Ratio, vá bảng thiếu Primary Key và khôi phục Replication bị lỗi",
        "focus": "SRE & Triage",
        "exercises": [
            {
                "id": "6.1",
                "title": "Thu thập bộ KPI sức khỏe InnoDB trên Primary",
                "minutes": 5,
                "mission": (
                    "Truy vấn các chỉ số sức khỏe cốt lõi trên **Primary** (`Threads_running`, `Threads_connected`, "
                    "`Innodb_buffer_pool_read_requests`, `Innodb_buffer_pool_reads`) và lưu vào `answers/06-01-kpis.txt`."
                ),
                "pass_when": "File `answers/06-01-kpis.txt` chứa đủ 4 biến status trên.",
                "check_cmd": "cat answers/06-01-kpis.txt",
                "hint": "Dùng `SHOW GLOBAL STATUS WHERE Variable_name IN (...)`.",
                "docs": [
                    {
                        "title": "Server Status Variables",
                        "url": "https://mariadb.com/docs/server/server-management/variables-and-modes/server-status-variables",
                    }
                ],
                "solution": (
                    "m-pri -e \"SHOW GLOBAL STATUS WHERE Variable_name IN "
                    "('Threads_running','Threads_connected','Innodb_buffer_pool_read_requests','Innodb_buffer_pool_reads');\" "
                    "> answers/06-01-kpis.txt"
                ),
                "knowledge": """## 4 KPI SRE cần đưa lên Grafana
1. **Buffer Pool Hit Ratio** = `1 - (Innodb_buffer_pool_reads / Innodb_buffer_pool_read_requests)` (mục tiêu > 99%).
2. **Threads_running**: tăng vọt là dấu hiệu nghẽn khóa hoặc thiếu index sớm hơn cả % CPU.
3. **Replication Lag** (`Seconds_Behind_Master`, `Slave_IO_Running`, `Slave_SQL_Running`).
4. **Slow Queries & Disk I/O wait**.""",
            },
            {
                "id": "6.2",
                "title": "Phát hiện & vá bảng thiếu Primary Key (Sát thủ gây Lag)",
                "minutes": 6,
                "mission": (
                    "Database `lab06_triage` có một bảng không có `PRIMARY KEY` — nguyên nhân số 1 gây Replication Lag dưới `ROW` format.\n\n"
                    "Hãy tìm bảng thiếu Primary Key trong `lab06_triage` và thêm cột `id BIGINT AUTO_INCREMENT PRIMARY KEY FIRST` cho bảng đó trên **Primary**."
                ),
                "pass_when": "Mọi bảng trong `lab06_triage` đều đã có `PRIMARY KEY` (không còn bảng nào thiếu PK).",
                "check_cmd": "m-pri -e \"SELECT t.TABLE_NAME FROM information_schema.TABLES t LEFT JOIN information_schema.TABLE_CONSTRAINTS c ON t.TABLE_SCHEMA=c.TABLE_SCHEMA AND t.TABLE_NAME=c.TABLE_NAME AND c.CONSTRAINT_TYPE='PRIMARY KEY' WHERE t.TABLE_SCHEMA='lab06_triage' AND c.CONSTRAINT_NAME IS NULL;\"",
                "hint": "Bảng bị thiếu PK là `lab06_triage.raw_webhook_logs`; dùng `ALTER TABLE ... ADD COLUMN id BIGINT AUTO_INCREMENT PRIMARY KEY FIRST;`.",
                "docs": [
                    {
                        "title": "Row-Based Replication & Missing Primary Key",
                        "url": "https://mariadb.com/docs/server/ha-and-performance/standard-replication/binary-log-formats",
                    }
                ],
                "solution": (
                    "m-pri -e \"ALTER TABLE lab06_triage.raw_webhook_logs ADD COLUMN id BIGINT AUTO_INCREMENT PRIMARY KEY FIRST;\""
                ),
                "knowledge": """## Truy vấn SRE kiểm toán bảng thiếu Primary Key
```sql
SELECT t.TABLE_SCHEMA, t.TABLE_NAME
FROM information_schema.TABLES t
LEFT JOIN information_schema.TABLE_CONSTRAINTS c
  ON t.TABLE_SCHEMA = c.TABLE_SCHEMA
 AND t.TABLE_NAME   = c.TABLE_NAME
 AND c.CONSTRAINT_TYPE = 'PRIMARY KEY'
WHERE t.TABLE_SCHEMA NOT IN ('mysql','information_schema','performance_schema','sys')
  AND t.TABLE_TYPE = 'BASE TABLE'
  AND c.CONSTRAINT_NAME IS NULL;
```""",
            },
            {
                "id": "6.3",
                "title": "Chẩn đoán & khôi phục Replica 1 bị dừng",
                "minutes": 7,
                "mission": (
                    "Khi khởi tạo Lab 06, **Replica 1** (`m-rep1`) đang bị dừng Replication (`Slave_IO_Running=No` / `Slave_SQL_Running=No`).\n\n"
                    "Kiểm tra `SHOW REPLICA STATUS\\G` trên `m-rep1`, khởi động lại Replication và xác nhận "
                    "dữ liệu mới nhất trong `lab06_triage.heartbeat` từ Primary đã đồng bộ sang Replica 1 với `Seconds_Behind_Master = 0`."
                ),
                "pass_when": "Trên `mariadb-replica1`, cả IO & SQL Thread đều `Yes`, `Seconds_Behind_Master = 0`, và bảng `lab06_triage.heartbeat` có đủ bản ghi từ Primary.",
                "check_cmd": "m-rep1 -e 'SHOW REPLICA STATUS\\G' | grep -E 'Running:|Seconds_Behind|Last_Error'",
                "hint": "Nếu `m-rep1` chưa trỏ về `mariadb-primary`, cấu hình lại `CHANGE MASTER TO ... MASTER_USE_GTID=slave_pos;` rồi `START REPLICA;`.",
                "docs": [
                    {
                        "title": "SHOW REPLICA STATUS",
                        "url": "https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/show/show-replica-status",
                    }
                ],
                "solution": (
                    "m-rep1 <<'SQL'\n"
                    "STOP REPLICA;\n"
                    "CHANGE MASTER TO\n"
                    "  MASTER_HOST='mariadb-primary',\n"
                    "  MASTER_PORT=3306,\n"
                    "  MASTER_USER='repl_user',\n"
                    "  MASTER_PASSWORD='ReplSecret#2026',\n"
                    "  MASTER_USE_GTID=slave_pos;\n"
                    "START REPLICA;\n"
                    "SQL"
                ),
                "knowledge": """## Quy trình Triage Replication bị ngắt
1. Luôn xem `SHOW REPLICA STATUS\\G` → đọc kỹ `Last_IO_Error` và `Last_SQL_Error`.
2. Nếu lỗi kết nối mạng / credential: kiểm tra firewall và tài khoản `repl_user`.
3. Nếu lỗi `Duplicate entry` do ghi nhầm lên Replica: kiểm tra `@@read_only` và ai có quyền `SUPER`, không bỏ qua lỗi mù quáng bằng `sql_slave_skip_counter` trên Production mà chưa đối chiếu dữ liệu.""",
            },
            {
                "id": "6.4",
                "title": "Xuất báo cáo chẩn đoán cụm (SRE Health Snapshot)",
                "minutes": 4,
                "mission": (
                    "Xuất ảnh chụp trạng thái sức khỏe trước khi kết thúc ca trực vào `answers/06-04-diag.txt`, bao gồm:\n"
                    "- Trạng thái 3 node (`m-status`)\n"
                    "- `SHOW REPLICA STATUS\\G` trên **Replica 1**"
                ),
                "pass_when": "File `answers/06-04-diag.txt` chứa thông tin `mariadb-primary`, `mariadb-replica1` và dòng `Slave_SQL_Running: Yes`.",
                "check_cmd": "head -n 20 answers/06-04-diag.txt",
                "hint": "Chạy `m-status > answers/06-04-diag.txt && m-rep1 -e 'SHOW REPLICA STATUS\\G' >> answers/06-04-diag.txt`.",
                "docs": [
                    {
                        "title": "Monitoring MariaDB",
                        "url": "https://mariadb.com/docs/server/server-management/server-monitoring-logs",
                    }
                ],
                "solution": (
                    "(m-status; m-rep1 -e 'SHOW REPLICA STATUS\\G') > answers/06-04-diag.txt"
                ),
                "knowledge": """## Nguyên tắc vàng khi trực sự cố (Incident Triage)
Luôn thu thập bằng chứng (`SHOW FULL PROCESSLIST`, `SHOW REPLICA STATUS\\G`, `SHOW ENGINE INNODB STATUS\\G`, error log) **trước khi** restart dịch vụ để bảo toàn dữ liệu phân tích nguyên nhân gốc (RCA).""",
            },
        ],
    },
]

LABS += OPS_LABS

MAX_LAB = len(LABS)


def get_lab(lab_id: int) -> dict[str, Any]:
    for lab in LABS:
        if lab["id"] == lab_id:
            return lab
    raise KeyError(f"Unknown lab {lab_id}")


def catalog_summary() -> dict[str, Any]:
    items = []
    total_exercises = 0
    for lab in LABS:
        ex_ids = [e["id"] for e in lab["exercises"]]
        total_exercises += len(ex_ids)
        items.append(
            {
                "id": lab["id"],
                "code": f"LAB {lab['id']:02d}",
                "title": lab["title"],
                "subtitle": lab["subtitle"],
                "focus": lab["focus"],
                "exerciseCount": len(ex_ids),
                "exerciseIds": ex_ids,
            }
        )
    return {
        "totalLabs": len(LABS),
        "totalExercises": total_exercises,
        "labs": items,
    }
