"""Content of the operations labs (07-10): incidents, backup & PITR, provisioning, on-call exam."""
from __future__ import annotations

_DOCS = "https://mariadb.com/docs/server/"


def _ex(ex_id, title, minutes, mission, pass_when, check_cmd, hint, docs, solution, knowledge):
    return {
        "id": ex_id, "title": title, "minutes": minutes, "mission": mission, "pass_when": pass_when,
        "check_cmd": check_cmd, "hint": hint, "docs": [{"title": t, "url": _DOCS + u} for t, u in docs],
        "solution": solution, "knowledge": knowledge,
    }


_SSH = """## Vào máy chủ
Mỗi node là một "máy chủ": `ssh-pri`, `ssh-rep1`, `ssh-rep2`. Trong đó dùng `mariadbctl start|stop|restart|status|log` (đóng vai trò `systemctl`/`journalctl`). Error log: `/var/log/mariadb/error.log`. Thư mục `/backup` dùng chung cho cả 3 node."""

_BACKUP_DOCS = [("mariadb-backup", "server-usage/backup-and-restore/mariadb-backup")]
_REPL_DOCS = [("Replication", "ha-and-performance/standard-replication")]

LAB07 = {
    "id": 7,
    "title": "Xử lý sự cố Production",
    "subtitle": "Replica vỡ, lock chờ, cạn kết nối, server không khởi động. Bấm Setup Lab để gài lỗi.",
    "focus": "Sự cố",
    "exercises": [
        _ex("7.1", "Replica vỡ vì lỗi 1062 (Duplicate entry)", 10,
            "Cảnh báo: **Replica 1** ngừng đồng bộ. Tìm nguyên nhân và đưa nó chạy lại **mà không mất đơn hàng nào**: "
            "bảng `lab07_shop.orders` trên replica phải giống hệt primary.",
            "Replica 1 có IO và SQL thread đều `Yes`, dữ liệu `orders` giống primary.",
            "m-rep1 -e 'SHOW REPLICA STATUS\\G' | grep -E 'Running:|Last_SQL_Err'",
            "Đọc `Last_SQL_Error`. Dòng đang gây trùng khóa là do ai ghi? So sánh `SELECT * FROM lab07_shop.orders` ở hai bên. `sql_slave_skip_counter` sẽ bỏ luôn đơn hàng thật.",
            _REPL_DOCS,
            r"""# 1. Xem lỗi trên replica1
m-rep1 -e 'SHOW REPLICA STATUS\G'

# 2. Mở MariaDB trên replica1
m-rep1

# 3. Xóa dòng rác (id = 3) mà không ghi vào binlog
STOP REPLICA;
SET SESSION sql_log_bin = 0;
DELETE FROM lab07_shop.orders WHERE id = 3;

# 4. Chạy lại replication
START REPLICA;
exit""",
            """## Lỗi 1062 trên replica
Replica nhận một `INSERT` mà khóa chính đã tồn tại. Nguyên nhân thường gặp: có người **ghi thẳng vào replica**.

1. Đọc `SHOW REPLICA STATUS\\G`: `Last_SQL_Errno`, `Last_SQL_Error`.
2. So dữ liệu hai bên trước khi sửa.
3. Xóa dòng rác trên replica (tắt `sql_log_bin` để không sinh transaction cục bộ), rồi `START REPLICA`.

Đừng vội dùng `SET GLOBAL sql_slave_skip_counter = 1`: nó bỏ qua giao dịch thật và làm dữ liệu lệch âm thầm."""),
        _ex("7.2", "Transaction treo đang giữ lock", 8,
            "Đội kho không cập nhật được tồn của `SKU-1` (lệnh đứng rồi báo lock wait timeout). "
            "Tìm phiên đang giữ lock, xử lý nó, rồi đặt `stock = 42` cho `SKU-1` trong `lab07_shop.inventory`.",
            "Không còn phiên `batch_job`, và `SKU-1` có `stock = 42`.",
            "m-pri -e 'SELECT ID, USER, TIME, STATE, INFO FROM information_schema.PROCESSLIST'",
            "Xem `information_schema.INNODB_TRX` để tìm transaction mở lâu nhất, lấy `trx_mysql_thread_id` rồi `KILL`.",
            [("KILL", "reference/sql-statements/administrative-sql-statements/kill"),
             ("InnoDB lock waits", "server-usage/storage-engines/innodb/innodb-lock-modes")],
            r'''# 1. Tìm phiên đang giữ lock: ghi lại ID của user batch_job
m-pri -e 'SHOW PROCESSLIST;'

# 2. Ngắt phiên đó
m-pri -e 'KILL <ID>;'

# 3. Cập nhật tồn kho
m-pri -e "UPDATE lab07_shop.inventory SET stock = 42 WHERE sku = 'SKU-1';"''',
            """## Ai đang giữ lock?
```sql
SELECT trx_mysql_thread_id, trx_started, trx_query FROM information_schema.INNODB_TRX ORDER BY trx_started;
SHOW ENGINE INNODB STATUS\\G
SHOW FULL PROCESSLIST;
```
Transaction chưa `COMMIT` vẫn giữ row lock dù trông như đang rảnh. `KILL <id>` sẽ rollback nó và nhả lock."""),
        _ex("7.3", "Cạn kết nối (Too many connections)", 8,
            "Ứng dụng `shop_app` rò rỉ kết nối và sắp làm đầy `max_connections` của primary. Hãy: (1) giải phóng các kết nối rảnh của nó, "
            "(2) giới hạn `shop_app` tối đa 10 kết nối đồng thời, (3) nâng `max_connections` lên 200.",
            "`max_connections` ≥ 150, `shop_app` có `MAX_USER_CONNECTIONS` từ 1 đến 20 và số phiên không vượt giới hạn đó.",
            "m-pri -e 'SHOW PROCESSLIST; SELECT @@max_connections'",
            "Sinh lệnh `KILL` hàng loạt bằng `SELECT CONCAT('KILL ', ID, ';')` từ PROCESSLIST. Giới hạn theo user nằm ở `ALTER USER ... WITH`.",
            [("ALTER USER", "reference/sql-statements/account-management-sql-statements/alter-user")],
            r"""# 1. Xem ai đang chiếm kết nối
m-pri -e 'SHOW PROCESSLIST;'

# 2. Ngắt toàn bộ kết nối của shop_app
m-pri -e "KILL USER 'shop_app'@'%';"

# 3. Giới hạn shop_app và nâng max_connections
m-pri -e "ALTER USER 'shop_app'@'%' WITH MAX_USER_CONNECTIONS 10;"
m-pri -e 'SET GLOBAL max_connections = 200;'""",
            """## Too many connections
`root` (quyền `CONNECTION ADMIN`) vẫn vào được thêm một kết nối để cứu. Xử lý theo thứ tự: cắt kết nối rác, **chặn thủ phạm** bằng `MAX_USER_CONNECTIONS`, rồi mới nâng `max_connections`. Chỉ nâng giới hạn thì rò rỉ sẽ lại làm đầy."""),
        _ex("7.4", "Server không khởi động được", 10,
            "**Replica 2** đã tắt sau một lần sửa cấu hình và không lên lại. SSH vào, đọc log, sửa lỗi và khởi động MariaDB.",
            "Replica 2 chạy và nhận kết nối.",
            "ssh-rep2 'mariadbctl status; mariadbctl log 15'",
            "Tìm dòng `[ERROR]` trong log, rồi xem các file trong `/etc/mysql/conf.d/`.",
            [("Option files", "server-management/install-and-upgrade-mariadb/configuring-mariadb/configuring-mariadb-with-option-files")],
            r"""# 1. Vào máy replica2
ssh-rep2

# 2. Xem log để biết lỗi
mariadbctl log 15

# 3. Xóa dòng cấu hình gõ sai
sed -i '/innodb_buffer_pool_sizee/d' /etc/mysql/conf.d/zz-app.cnf

# 4. Khởi động lại rồi thoát
mariadbctl start
exit""",
            _SSH + """

## Server không lên: đọc log trước
Một tên biến gõ sai trong file cấu hình đủ làm `mariadbd` thoát ngay (`unknown variable`). Kiểm tra trước khi restart: `mariadbd --help --verbose >/dev/null`."""),
    ],
}

LAB08 = {
    "id": 8,
    "title": "Backup vật lý & khôi phục theo thời điểm",
    "subtitle": "mariadb-backup full/incremental và cứu bảng bị DROP bằng binary log",
    "focus": "Backup",
    "exercises": [
        _ex("8.1", "Full backup bằng mariadb-backup", 8,
            "Trên **Primary**, chụp full backup vật lý vào `/backup/full`.",
            "`/backup/full` là một full backup hợp lệ.",
            "ssh-pri 'cat /backup/full/mariadb_backup_checkpoints'",
            "`mariadb-backup --backup --target-dir=...` chạy ngay trên máy chủ database.",
            _BACKUP_DOCS,
            "ssh-pri 'mariadb-backup --backup --target-dir=/backup/full'",
            _SSH + """

## Logical và physical
`mariadb-dump` xuất câu SQL: dễ đọc, chậm với dữ liệu lớn. `mariadb-backup` chép thẳng file InnoDB khi server đang chạy: nhanh, khôi phục nhanh, và là cách dựng replica mới."""),
        _ex("8.2", "Incremental backup", 8,
            "Thêm đơn hàng `(6, 'gpu')` vào `lab08_shop.orders`, sau đó chụp incremental dựa trên full vào `/backup/inc1`.",
            "`/backup/inc1` là incremental dựa trên `/backup/full`, và đơn hàng số 6 tồn tại.",
            "ssh-pri 'cat /backup/inc1/mariadb_backup_checkpoints'",
            "Tham số trỏ tới bản gốc là `--incremental-basedir`.",
            _BACKUP_DOCS,
            r"""# 1. Thêm đơn hàng số 6
m-pri -e "INSERT INTO lab08_shop.orders VALUES (6,'gpu');"

# 2. Chụp incremental dựa trên bản full
ssh-pri 'mariadb-backup --backup --target-dir=/backup/inc1 --incremental-basedir=/backup/full'""",
            """## Incremental
Chỉ chép các trang InnoDB thay đổi sau mốc LSN của bản trước. Trong file `checkpoints`, `from_lsn` của incremental nối tiếp `to_lsn` của bản gốc."""),
        _ex("8.3", "Prepare và gộp incremental vào full", 8,
            "Chuẩn bị bản backup để sẵn sàng khôi phục: prepare `/backup/full`, rồi áp `/backup/inc1` vào đó.",
            "`/backup/full` đã prepare (`backup_type = log-applied`) và đã bao gồm incremental.",
            "ssh-pri 'grep -H . /backup/full/mariadb_backup_checkpoints /backup/inc1/mariadb_backup_checkpoints'",
            "Hai lệnh `--prepare`: lần đầu cho full, lần sau thêm `--incremental-dir`.",
            _BACKUP_DOCS,
            r"""# 1. Vào primary
ssh-pri

# 2. Prepare bản full
mariadb-backup --prepare --target-dir=/backup/full

# 3. Gộp incremental vào bản full, rồi thoát
mariadb-backup --prepare --target-dir=/backup/full --incremental-dir=/backup/inc1
exit""",
            """## Prepare
Bản backup lấy lúc server đang chạy nên chưa nhất quán. `--prepare` phát lại redo log cho nhất quán. Chưa prepare thì không được `--copy-back`."""),
        _ex("8.4", "Cứu bảng bị DROP (Point-in-Time Recovery)", 20,
            "Ai đó đã `DROP TABLE lab08_ledger.ledger`. Bạn có dump đêm qua `/backup/lab08-base.sql` (chụp **trước** các giao dịch 6, 7, 8) "
            "và binary log. Khôi phục bảng với **đủ 8 dòng**.",
            "`lab08_ledger.ledger` có đúng các id từ 1 đến 8.",
            "m-pri -e 'SELECT * FROM lab08_ledger.ledger'",
            "Đầu file dump có `MASTER_LOG_FILE` và `MASTER_LOG_POS`: phát lại binlog từ đó đến **ngay trước** sự kiện GTID của lệnh DROP. Xem bằng `mariadb-binlog`.",
            [("Using mariadb-binlog", "clients-and-utilities/logging-tools/mariadb-binlog/using-mariadb-binlog")],
            "@@PITR@@",
            """## Point-in-Time Recovery
Khôi phục = **bản backup gần nhất** + **phát lại binlog** tới ngay trước sự cố.

```bash
grep -m1 'CHANGE MASTER' /backup/lab08-base.sql      # điểm bắt đầu
cd /var/lib/mysql
mariadb-binlog --start-position=<pos> mariadb-bin.000001 | less   # tìm lệnh DROP
mariadb-binlog --start-position=<pos> --stop-position=<pos_truoc_DROP> mariadb-bin.000001 | mariadb
```
Vị trí dừng là dòng `# at N` của sự kiện **GTID** đứng ngay trước `DROP TABLE`.

Sự kiện phát lại mang GTID cũ nên `gtid_strict_mode` sẽ báo lỗi 1950: tắt tạm khi phát lại, xong thì bật lại. Cluster có replica thì kiểm tra replica sau khi khôi phục."""),
    ],
}

LAB09 = {
    "id": 9,
    "title": "Dựng node, cấu hình & hardening",
    "subtitle": "Dựng replica từ máy trắng, cấu hình bền vững và dọn tài khoản nguy hiểm",
    "focus": "Setup",
    "exercises": [
        _ex("9.1", "Dựng replica mới từ physical backup", 20,
            "**Replica 2** giờ là máy trắng (datadir rỗng, MariaDB đang tắt). Dùng `mariadb-backup` từ primary để dựng lại, "
            "rồi cho nó replicate từ primary bằng GTID (user `repl_user`, mật khẩu `ReplSecret#2026`).",
            "Replica 2 replicate bình thường và `lab09_app.customers` giống primary.",
            "m-rep2 -e 'SHOW REPLICA STATUS\\G' | grep -E 'Running:|Gtid'",
            "Thứ tự: backup, prepare, `--copy-back`, `chown -R mysql:mysql`, `mariadbctl start`, đặt `gtid_slave_pos` theo file `mariadb_backup_binlog_info`, `CHANGE MASTER`, `START REPLICA`.",
            _BACKUP_DOCS + [("Setting up a replica with mariadb-backup", "server-usage/backup-and-restore/mariadb-backup/setting-up-a-replica-with-mariadb-backup")],
            "@@SEED@@",
            _SSH + """

## Dựng replica không cần dừng primary
Backup mang theo tọa độ GTID tại thời điểm chụp (file `mariadb_backup_binlog_info`, cột thứ 3). Đặt `gtid_slave_pos` đúng giá trị đó thì replica nối tiếp chính xác."""),
        _ex("9.2", "Cấu hình bền vững bằng file drop-in", 10,
            "Trên **Primary**, đặt trong một file `/etc/mysql/conf.d/zz-*.cnf`: `max_connections=300`, `innodb_buffer_pool_size=256M`, "
            "`long_query_time=0.5`, `slow_query_log=ON`; rồi restart để áp dụng.",
            "Cả 4 giá trị đúng và được server đọc từ file `zz-*.cnf` (không chỉ `SET GLOBAL`).",
            "m-pri -e \"SELECT VARIABLE_NAME, GLOBAL_VALUE, GLOBAL_VALUE_PATH FROM information_schema.SYSTEM_VARIABLES WHERE VARIABLE_NAME IN ('MAX_CONNECTIONS','LONG_QUERY_TIME')\"",
            "File đọc theo thứ tự tên, file sau ghi đè file trước, nên đặt tên bắt đầu bằng `zz-`.",
            [("Option files", "server-management/install-and-upgrade-mariadb/configuring-mariadb/configuring-mariadb-with-option-files")],
            r"""# 1. Vào primary
ssh-pri

# 2. Tạo file cấu hình: gõ 5 dòng dưới, lưu bằng :wq
vim /etc/mysql/conf.d/zz-tuning.cnf
#   [mysqld]
#   max_connections=300
#   innodb_buffer_pool_size=256M
#   long_query_time=0.5
#   slow_query_log=ON

# 3. Restart để áp dụng rồi thoát
mariadbctl restart
exit""",
            """## SET GLOBAL và file cấu hình
`SET GLOBAL` mất sau khi restart. Muốn bền phải ghi vào option file. `information_schema.SYSTEM_VARIABLES` cho biết giá trị đang dùng đến từ đâu (`GLOBAL_VALUE_ORIGIN`, `GLOBAL_VALUE_PATH`)."""),
        _ex("9.3", "Hardening: dọn tài khoản và dữ liệu nguy hiểm", 10,
            "Kiểm toán **Primary** và xử lý: tài khoản ẩn danh, tài khoản không mật khẩu, database `test`, "
            "và `backup_admin` đang có toàn quyền (xóa nó hoặc thu hồi quyền).",
            "Không còn tài khoản ẩn danh hay không mật khẩu, không còn database `test`, `backup_admin` không còn SUPER.",
            "m-pri -e 'SELECT User, Host, Super_priv, authentication_string FROM mysql.user'",
            "Nhiệm vụ tương đương `mariadb-secure-installation`, làm bằng SQL.",
            [("mariadb-secure-installation", "clients-and-utilities/deployment-tools/mariadb-secure-installation")],
            r"""# 1. Xem các tài khoản đang có
m-pri -e 'SELECT User, Host, Super_priv, authentication_string FROM mysql.user;'

# 2. Xóa tài khoản ẩn danh, không mật khẩu và thừa quyền
m-pri -e "DROP USER ''@'%';"
m-pri -e "DROP USER 'legacy'@'%';"
m-pri -e "DROP USER 'backup_admin'@'%';"

# 3. Xóa database test
m-pri -e 'DROP DATABASE test;'""",
            """## Checklist sau cài đặt
- Không có tài khoản `''@host` và tài khoản không mật khẩu.
- Không có database `test`.
- Không cấp `ALL PRIVILEGES ON *.*` cho tài khoản dịch vụ."""),
        _ex("9.4", "Tài khoản backup đúng quyền tối thiểu", 10,
            "Tạo `'mariabackup'@'localhost'` (mật khẩu `BackupPass#2026`) chỉ với quyền cần để backup, rồi dùng chính nó chụp vào `/backup/leastpriv`.",
            "User có RELOAD, PROCESS, LOCK TABLES, BINLOG MONITOR (không SUPER/ALL) và đã dùng nó để backup thành công.",
            "m-pri -e \"SHOW GRANTS FOR 'mariabackup'@'localhost'\"",
            "Truyền `--user=mariabackup --password=...` cho `mariadb-backup`.",
            _BACKUP_DOCS,
            r'''# 1. Tạo user backup với quyền tối thiểu
m-pri
CREATE USER 'mariabackup'@'localhost' IDENTIFIED BY 'BackupPass#2026';
GRANT RELOAD, PROCESS, LOCK TABLES, BINLOG MONITOR ON *.* TO 'mariabackup'@'localhost';
exit

# 2. Backup bằng chính user đó
ssh-pri "mariadb-backup --backup --target-dir=/backup/leastpriv --user=mariabackup --password='BackupPass#2026'"''',
            """## Least privilege cho backup
Job backup chạy định kỳ không nên dùng `root`. Bộ quyền cơ bản: `RELOAD`, `PROCESS`, `LOCK TABLES`, `BINLOG MONITOR`."""),
    ],
}

_EXAM = """## Cách làm bài thi trực
Không có hướng dẫn từng bước. Thu thập bằng chứng trước (`m-status`, `SHOW REPLICA STATUS\\G`, `SHOW PROCESSLIST`, biến hệ thống, log), rồi mới sửa. Sau khi sửa, tự kiểm chứng từ phía người dùng."""

LAB11 = {
    "id": 11,
    "title": "Thi trực sự cố (tổng hợp)",
    "subtitle": "4 ticket không gợi ý sẵn nguyên nhân. Bấm Setup Lab để bắt đầu tính giờ.",
    "focus": "Capstone",
    "exercises": [
        _ex("11.1", "Ticket #1: Replica 1 không nhận dữ liệu mới", 10,
            "Đội đọc báo Replica 1 thiếu đơn hàng mới nhất. Khắc phục để nó đồng bộ lại.",
            "Replica 1 replicate và `lab11_shop.orders` giống primary.",
            "m-status", "Thread nào đang hỏng, IO hay SQL? Đọc lỗi của đúng thread đó.", _REPL_DOCS,
            r"""# 1. Xem lỗi trên replica1
m-rep1 -e 'SHOW REPLICA STATUS\G'

# 2. Sửa mật khẩu replication
m-rep1
STOP REPLICA;
CHANGE MASTER TO MASTER_PASSWORD='ReplSecret#2026';
START REPLICA;
exit""", _EXAM),
        _ex("11.2", "Ticket #2: Báo cáo trên Replica 2 ra số liệu cũ", 10,
            "Replica 2 báo IO và SQL đều `Yes` nhưng dữ liệu vẫn cũ. Tìm **tất cả** nguyên nhân và đưa nó về đồng bộ tức thời.",
            "Không còn delay hay filter, dữ liệu giống primary.",
            "m-rep2 -e 'SHOW REPLICA STATUS\\G' | grep -E 'Delay|Ignore|Running'",
            "Đọc kỹ toàn bộ `SHOW REPLICA STATUS`, không chỉ hai dòng Running. Có hơn một nguyên nhân.", _REPL_DOCS,
            r"""# 1. Xem delay và filter trên replica2
m-rep2 -e 'SHOW REPLICA STATUS\G'

# 2. Bỏ filter và delay
m-rep2
STOP REPLICA;
SET GLOBAL replicate_ignore_db = '';
CHANGE MASTER TO MASTER_DELAY = 0;
START REPLICA;
exit""", _EXAM),
        _ex("11.3", "Ticket #3: Ứng dụng không ghi được đơn hàng", 8,
            "`shop_app` (mật khẩu `ShopPass#2026`) báo lỗi khi `INSERT` vào `lab11_shop.orders` trên primary. Khắc phục.",
            "`shop_app` ghi được vào primary.",
            "mariadb -h mariadb-primary -ushop_app -p'ShopPass#2026' -e \"INSERT INTO lab11_shop.orders (item) VALUES ('test')\"",
            "Đọc nguyên văn thông báo lỗi, nó nói tên thiết lập gây ra.", _REPL_DOCS,
            "m-pri -e 'SET GLOBAL read_only = OFF;'", _EXAM),
        _ex("11.4", "Ticket #4: Dịch vụ báo cáo bị Access denied", 8,
            "Dịch vụ báo cáo chạy ở **máy khác**, đăng nhập bằng `report` / `ReportPass#2026` thì bị `Access denied`. "
            "Cho nó đọc được `lab11_shop`, và chỉ đọc.",
            "`report` kết nối được từ xa, SELECT được, không có quyền ghi.",
            "mariadb -h mariadb-primary -ureport -p'ReportPass#2026' -e 'SELECT * FROM lab11_shop.orders'",
            "Tài khoản MariaDB gồm cả `user` và `host`.",
            [("GRANT", "reference/sql-statements/account-management-sql-statements/grant")],
            r'''# 1. Tạo tài khoản cho phép đăng nhập từ máy khác
m-pri -e "CREATE USER 'report'@'%' IDENTIFIED BY 'ReportPass#2026';"

# 2. Chỉ cấp quyền đọc
m-pri -e "GRANT SELECT ON lab11_shop.* TO 'report'@'%';"''', _EXAM),
    ],
}

_RESTORE = r"""# 1. Vào máy replica2 (đóng vai server DR)
ssh-rep2

# 2. Dừng MariaDB và làm rỗng datadir
mariadbctl stop
find /var/lib/mysql -mindepth 1 -delete

# 3. Chép bản backup về, trả quyền cho user mysql
mariadb-backup --copy-back --target-dir=/backup/full
chown -R mysql:mysql /var/lib/mysql

# 4. Khởi động rồi thoát
mariadbctl start
exit"""

_STREAM = r"""# 1. Vào primary
ssh-pri
mkdir -p /backup/stream/restore

# 2. Backup thành một file nén
mariadb-backup --backup --stream=xbstream | gzip > /backup/stream/full.xb.gz

# 3. Giải nén ra thư mục
gunzip -c /backup/stream/full.xb.gz | mbstream -x -C /backup/stream/restore

# 4. Prepare rồi thoát
mariadb-backup --prepare --target-dir=/backup/stream/restore
exit"""

_TABLE = r"""# 1. Vào primary, xuất thông tin bảng từ bản backup
ssh-pri
mariadb-backup --prepare --export --target-dir=/backup/stream/restore

# 2. Tạo bảng rỗng cùng cấu trúc rồi gỡ file dữ liệu của nó
mariadb -e 'CREATE TABLE lab08_shop.orders_restored LIKE lab08_shop.orders'
mariadb -e 'ALTER TABLE lab08_shop.orders_restored DISCARD TABLESPACE'

# 3. Chép 2 file từ bản backup vào
cp /backup/stream/restore/lab08_shop/orders.ibd /var/lib/mysql/lab08_shop/orders_restored.ibd
cp /backup/stream/restore/lab08_shop/orders.cfg /var/lib/mysql/lab08_shop/orders_restored.cfg
chown mysql:mysql /var/lib/mysql/lab08_shop/orders_restored.*

# 4. Nhận dữ liệu vào bảng rồi thoát
mariadb -e 'ALTER TABLE lab08_shop.orders_restored IMPORT TABLESPACE'
exit"""

LAB08["exercises"] += [
    _ex("8.5", "Restore physical toàn phần lên server DR", 15,
        "Diễn tập thảm họa: dùng `/backup/full` (đã prepare ở bài 8.3) khôi phục **toàn bộ** dữ liệu lên **Replica 2**, đang đóng vai server DR.",
        "Replica 2 chạy và có đủ đơn hàng 1 đến 6 trong `lab08_shop.orders`.",
        "m-rep2 -e 'SELECT * FROM lab08_shop.orders'",
        "Thứ tự: dừng server, làm rỗng datadir, `--copy-back`, trả quyền cho `mysql`, khởi động.",
        _BACKUP_DOCS, _RESTORE,
        """## Restore physical
1. `mariadbctl stop` (không restore đè lên server đang chạy).
2. Datadir phải **rỗng**. Ở production hãy đổi tên thư mục cũ thay vì xóa, cho tới khi xác nhận bản restore tốt.
3. `mariadb-backup --copy-back --target-dir=...` (hoặc `--move-back`).
4. `chown -R mysql:mysql /var/lib/mysql`, rồi start.

Đo thời gian thực hiện: đó chính là RTO thật của bạn. Backup chưa từng restore thử thì chưa gọi là backup."""),
    _ex("8.6", "Backup dạng stream, nén, rồi giải ra kiểm tra", 12,
        "Chụp backup thành một file nén `/backup/stream/full.xb.gz`, giải vào `/backup/stream/restore` và prepare.",
        "Có file `.xb.gz`, và `/backup/stream/restore` là full backup đã prepare.",
        "ssh-pri 'ls -lh /backup/stream; cat /backup/stream/restore/mariadb_backup_checkpoints'",
        "`--stream=xbstream` ghi ra stdout; giải bằng `mbstream -x -C <thư mục>`.",
        _BACKUP_DOCS, _STREAM,
        """## Stream và nén
`--stream=xbstream` cho phép nén hoặc đẩy thẳng sang máy khác mà không cần dung lượng tạm:

```bash
mariadb-backup --backup --stream=xbstream | gzip | ssh backup-host 'cat > full.xb.gz'
```
Luôn kiểm tra exit code của **cả pipeline** (`set -o pipefail`) trong script backup, nếu không file hỏng vẫn bị coi là thành công."""),
    _ex("8.7", "Lấy lại một bảng từ backup physical", 15,
        "Không muốn restore cả server chỉ vì một bảng. Từ `/backup/stream/restore`, đưa bảng `orders` vào primary "
        "dưới tên `lab08_shop.orders_restored`.",
        "`lab08_shop.orders_restored` có đủ 6 đơn hàng.",
        "m-pri -e 'SELECT * FROM lab08_shop.orders_restored'",
        "Transportable tablespace: `--prepare --export`, tạo bảng cùng cấu trúc, `DISCARD TABLESPACE`, chép `.ibd` và `.cfg`, `IMPORT TABLESPACE`.",
        _BACKUP_DOCS + [("InnoDB file-per-table tablespaces", "server-usage/storage-engines/innodb/innodb-tablespaces/innodb-file-per-table-tablespaces")],
        _TABLE,
        """## Restore một bảng
Cần `innodb_file_per_table=ON` (mỗi bảng một file `.ibd`).

1. `--prepare --export` sinh thêm file `.cfg` mô tả bảng.
2. Tạo bảng rỗng cùng cấu trúc, `ALTER TABLE ... DISCARD TABLESPACE`.
3. Chép `.ibd`, `.cfg` vào thư mục database, `chown mysql:mysql`.
4. `ALTER TABLE ... IMPORT TABLESPACE`.

Restore ra tên khác rồi so sánh, sau đó mới `INSERT ... SELECT` phần cần lấy lại."""),
]

LAB10 = {
    "id": 10,
    "title": "Replication nâng cao & Failover",
    "subtitle": "Semi-sync, sửa lệch dữ liệu, đưa replica lên làm primary và nhận primary cũ quay lại",
    "focus": "Replication",
    "exercises": [
        _ex("10.1", "Bật semi-synchronous replication", 10,
            "Cả hai replica đang chạy async. Bật **semi-sync** để primary chờ ít nhất một replica xác nhận trước khi báo commit thành công.",
            "Primary có `Rpl_semi_sync_master_status = ON` và ít nhất 1 semi-sync client.",
            "m-pri -e \"SHOW GLOBAL STATUS LIKE 'Rpl_semi_sync_master%'\"",
            "Bật biến ở cả hai phía, rồi khởi động lại IO thread trên replica để nó đăng ký lại.",
            [("Semisynchronous replication", "ha-and-performance/standard-replication/semisynchronous-replication")],
            r'''# 1. Bật semi-sync trên primary
m-pri -e 'SET GLOBAL rpl_semi_sync_master_enabled = ON;'

# 2. Bật trên replica1 và khởi động lại IO thread
m-rep1
SET GLOBAL rpl_semi_sync_slave_enabled = ON;
STOP REPLICA IO_THREAD;
START REPLICA IO_THREAD;
exit

# 3. Kiểm tra
m-pri -e "SHOW GLOBAL STATUS LIKE 'Rpl_semi_sync_master%';"''',
            """## Async và semi-sync
- **Async** (mặc định): primary commit xong là trả lời ngay. Primary chết có thể mất giao dịch chưa kịp sang replica.
- **Semi-sync**: primary chờ một replica xác nhận đã **nhận** sự kiện (chưa chắc đã áp dụng). Đổi lại mỗi commit thêm độ trễ mạng.

Nếu chờ quá `rpl_semi_sync_master_timeout`, primary tự rơi về async: phải giám sát `Rpl_semi_sync_master_status`.

Muốn bền sau restart thì ghi các biến này vào option file."""),
        _ex("10.2", "Phát hiện và sửa replica bị lệch dữ liệu", 12,
            "Replica 2 báo `Yes/Yes` nhưng kế toán thấy số liệu `lab10_repl.events` trên đó khác primary. "
            "Xác định chỗ lệch và đồng bộ lại, replication phải tiếp tục chạy.",
            "Replica 2 replicate và `events` giống hệt nguồn của nó.",
            "m-pri -e 'CHECKSUM TABLE lab10_repl.events'; m-rep2 -e 'CHECKSUM TABLE lab10_repl.events'",
            "Dừng replica, nạp lại đúng bảng đó từ primary với `sql_log_bin=0`, rồi chạy tiếp.",
            _REPL_DOCS,
            r"""# 1. Dừng replica2
m-rep2 -e 'STOP REPLICA;'

# 2. Xuất bảng đúng từ primary ra file
m-dump --single-transaction lab10_repl events > answers/events.sql

# 3. Nạp vào replica2 mà không ghi binlog
m-rep2 lab10_repl
SET SESSION sql_log_bin = 0;
source answers/events.sql
exit

# 4. Chạy lại replication
m-rep2 -e 'START REPLICA;'""",
            """## Replica lệch âm thầm
`Yes/Yes` chỉ nói là đang chạy, **không** nói dữ liệu đúng. Kiểm bằng `CHECKSUM TABLE` (khi không có ghi) hoặc công cụ so theo khối như `pt-table-checksum`.

Nguyên nhân hay gặp: ghi thẳng vào replica, filter, `sql_slave_skip_counter`. Sửa xong hãy giữ `read_only=ON` và thu hồi quyền `READ ONLY ADMIN` của tài khoản ứng dụng."""),
        _ex("10.3", "Failover: primary chết, đưa Replica 1 lên thay", 15,
            "Giả lập primary chết (`ssh-pri 'mariadbctl stop'`). Đưa **Replica 1** lên làm primary, trỏ **Replica 2** sang nó, "
            "rồi ghi một dòng `name = 'after-failover'` vào `lab10_repl.events` trên primary mới.",
            "Replica 1 ghi được và không còn là replica; Replica 2 replicate từ Replica 1 và đã nhận dòng mới.",
            "m-rep1 -e 'SELECT @@read_only'; m-rep2 -e 'SHOW REPLICA STATUS\\G' | grep -E 'Master_Host|Running:'",
            "Trên replica1: `STOP REPLICA; RESET REPLICA ALL;` rồi tắt `read_only`. Với GTID, replica2 chỉ cần đổi `MASTER_HOST`.",
            _REPL_DOCS,
            r'''# 1. Giả lập primary chết
ssh-pri 'mariadbctl stop'

# 2. Đưa replica1 lên làm primary
m-rep1 -e 'STOP REPLICA; RESET REPLICA ALL; SET GLOBAL read_only = OFF;'

# 3. Trỏ replica2 sang replica1
m-rep2 -e "STOP REPLICA; CHANGE MASTER TO MASTER_HOST='mariadb-replica1'; START REPLICA;"

# 4. Ghi thử trên primary mới
m-rep1 -e "INSERT INTO lab10_repl.events (name) VALUES ('after-failover');"''',
            """## Quy trình failover thủ công
1. Chắc chắn primary cũ đã chết hoặc bị cô lập (tránh **split-brain**: hai nơi cùng nhận ghi).
2. Chọn replica có `gtid_slave_pos` mới nhất, chờ nó áp hết relay log.
3. `STOP REPLICA; RESET REPLICA ALL; SET GLOBAL read_only = OFF;`
4. Trỏ các replica còn lại sang primary mới. GTID tự tìm đúng vị trí.
5. Đổi địa chỉ ghi của ứng dụng.

Replica được chọn phải có `log_bin` và `log_slave_updates` để làm nguồn cho node khác."""),
        _ex("10.4", "Đưa primary cũ quay lại làm replica", 12,
            "Khởi động lại primary cũ và cho nó replicate từ **Replica 1** (primary mới). Nó phải ở chế độ chỉ đọc.",
            "Node primary cũ replicate từ replica1, `read_only=ON`, dữ liệu giống nhau.",
            "m-pri -e 'SHOW REPLICA STATUS\\G' | grep -E 'Master_Host|Running:'",
            "Bật `read_only` ngay, đặt `gtid_slave_pos` bằng vị trí binlog cuối của chính nó rồi mới `CHANGE MASTER`.",
            _REPL_DOCS,
            r"""# 1. Khởi động lại primary cũ
ssh-pri 'mariadbctl start'

# 2. Chặn ghi ngay
m-pri
SET GLOBAL read_only = ON;

# 3. Nối nó vào primary mới (replica1)
SET GLOBAL gtid_slave_pos = @@gtid_binlog_pos;
CHANGE MASTER TO MASTER_HOST='mariadb-replica1', MASTER_USER='repl_user', MASTER_PASSWORD='ReplSecret#2026', MASTER_USE_GTID=slave_pos;
START REPLICA;
exit""",
            """## Rejoin
Primary cũ sống lại vẫn nghĩ mình là primary: phải chặn ghi trước khi nối lại.

Nếu nó có giao dịch **chưa** kịp sang primary mới, GTID sẽ lệch nhánh và replication báo lỗi. Khi đó đừng ép bỏ qua: cứu dữ liệu thừa bằng `mariadb-binlog`, rồi dựng lại node từ backup (bài 9.1)."""),
    ],
}

_PITR = r"""# 1. Vào primary
ssh-pri

# 2. Xem file dump bắt đầu từ vị trí binlog nào: MASTER_LOG_POS chính là <START>
grep -m1 'CHANGE MASTER' /backup/lab08-base.sql

# 3. Tìm lệnh DROP (bấm / rồi gõ DROP, q để thoát). <STOP> là số "# at" của dòng GTID ngay trên nó
mariadb-binlog --start-position=<START> /var/lib/mysql/mariadb-bin.000001 | less

# 4. Nạp lại bản dump
mariadb < /backup/lab08-base.sql

# 5. Phát lại binlog đến ngay trước lệnh DROP (tắt strict mode trong lúc phát lại)
mariadb -e 'SET GLOBAL gtid_strict_mode = OFF'
mariadb-binlog --start-position=<START> --stop-position=<STOP> /var/lib/mysql/mariadb-bin.000001 | mariadb
mariadb -e 'SET GLOBAL gtid_strict_mode = ON'
exit"""

_SEED = r"""# 1. Chụp và prepare bản backup trên primary
ssh-pri 'mariadb-backup --backup --target-dir=/backup/seed'
ssh-pri 'mariadb-backup --prepare --target-dir=/backup/seed'

# 2. Vào replica2, chép dữ liệu về rồi khởi động
ssh-rep2
mariadb-backup --copy-back --target-dir=/backup/seed
chown -R mysql:mysql /var/lib/mysql
mariadbctl start

# 3. Xem vị trí GTID lúc backup: cột thứ 3 chính là <GTID>
cat /backup/seed/mariadb_backup_binlog_info
exit

# 4. Nối replica2 vào primary
m-rep2
SET GLOBAL gtid_slave_pos = '<GTID>';
CHANGE MASTER TO MASTER_HOST='mariadb-primary', MASTER_USER='repl_user', MASTER_PASSWORD='ReplSecret#2026', MASTER_USE_GTID=slave_pos;
START REPLICA;
exit"""

LAB08["exercises"][3]["solution"] = _PITR
LAB09["exercises"][0]["solution"] = _SEED

OPS_LABS = [LAB07, LAB08, LAB09, LAB10, LAB11]
