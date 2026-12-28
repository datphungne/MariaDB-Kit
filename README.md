# MariaDB-KIT (12.3 LTS Local Practice Console)

Bộ lab thực hành **MariaDB 12.3 LTS** cục bộ lấy cảm hứng từ **CKA-KIT**, thiết kế gọn nhẹ theo đúng trọng tâm vận hành thực tế (Core Admin, Security, Index/InnoDB, Backup/PITR, **MariaDB Replication**, và **SRE Monitoring & Incident Response**) với giao diện **Ocean Navy / Cerulean / Teal**.

## Kiến trúc 3-Node thực tế (Docker Compose)

```text
  Browser (http://127.0.0.1:8766)
        │
        ▼
  ┌───────────────────────────────┐
  │   console (FastAPI + PTY)     │  Web UI + xterm.js + Auto-Grader
  └───────┬───────────┬───────────┘
          │           │
     ┌────▼────┐ ┌────▼──────┐ ┌───────────┐
     │ primary │─▶ replica1  │ │ replica2  │
     │ id = 1  │─┼─────────────▶ id = 3    │
     │  (RW)   │ │ id = 2    │ │ Delayed   │
     └─────────┘ └───────────┘ └───────────┘
```

- **Khởi động nhanh (~10 giây, <1 GB RAM)**: không cần mount Docker socket, không cần VM nặng.
- **Cổng riêng `8766`**: chạy song song với `CKA-KIT` (`8765`) mà không xung đột.
- **Chấm điểm tự động (Auto-Grader)**: kiểm tra trực tiếp trạng thái SQL trên 3 node + file kết quả trong `answers/`.

## Khởi chạy nhanh (Quick Start)

```powershell
cd C:\Users\ADMIN\Desktop\Mariadb\mariadb-kit
docker compose up --build
```

Sau đó mở trình duyệt tại: **http://127.0.0.1:8766**

Dừng lab:

```powershell
docker compose down
```

Xóa sạch dữ liệu và làm lại từ đầu:

```powershell
docker compose down -v
```

## 6 Labs · 24 Bài tập tự động chấm điểm

| Lab | Chủ đề | Bài tập | Trọng tâm |
| :--- | :--- | :---: | :--- |
| **LAB 01** | Kiến trúc, Filesystem & Cấu hình 12.3 LTS | `1.1` – `1.4` | Inspect `datadir`, `server_id`, `gtid_domain_id`, Buffer Pool, Slow Query Log |
| **LAB 02** | Bảo mật, RBAC Roles & Nguyên tắc Tối thiểu | `2.1` – `2.4` | Tạo Role `app_readonly`, gán user `report_user`, khóa quyền ghi, kiểm tra `read_only` |
| **LAB 03** | Index B+Tree, EXPLAIN & InnoDB Transactions | `3.1` – `3.4` | Chẩn đoán Full Table Scan, tạo Composite Index, kiểm tra `EXPLAIN`, cô lập Transaction |
| **LAB 04** | Backup nhất quán & Point-in-Time Recovery | `4.1` – `4.4` | `mariadb-dump --single-transaction --gtid`, restore sang DB khác, trích xuất binlog PITR |
| **LAB 05** | **MariaDB Replication — GTID, Parallel & Delayed** ★ | `5.1` – `5.4` | Tạo user `repl_user`, dựng GTID Replication trên `replica1`, kiểm chứng Parallel/Read-Only, cấu hình Delayed Replica (`replica2`) |
| **LAB 06** | **SRE Monitoring, KPIs & Xử lý sự cố Replication** | `6.1` – `6.4` | Tính Buffer Pool Hit Ratio, phát hiện truy vấn chậm, giả lập & khắc phục lỗi Replication `1062` (Duplicate Key) chuẩn SRE |

## Lệnh viết tắt trong Terminal

Bên trong khung **Live Shell** của Web Console đã nạp sẵn các alias tiện dụng:

- `m-pri` — kết nối `mariadb` tới `mariadb-primary` (root)
- `m-rep1` — kết nối `mariadb` tới `mariadb-replica1` (root)
- `m-rep2` — kết nối `mariadb` tới `mariadb-replica2` (root)
- `m-dump` — chạy `mariadb-dump` trỏ sẵn về `mariadb-primary`
- `m-admin` — chạy `mariadb-admin` trỏ sẵn về `mariadb-primary`
- `m-status` — in nhanh trạng thái `server_id`, `read_only`, `gtid_current_pos` và `Seconds_Behind_Master` của cả 3 node

## Chạy bộ kiểm thử tự động

```powershell
python -m unittest discover -s tests -v
```
