# MariaDB-KIT (12.3 LTS Local Practice Console)

Bộ lab thực hành **MariaDB 12.3 LTS** cục bộ lấy cảm hứng từ **CKA-KIT**, thiết kế gọn nhẹ theo đúng trọng tâm vận hành thực tế (Core Admin, Security, Index/InnoDB, **Backup & Restore**, **MariaDB Replication** là hai mảng đi sâu nhất; Monitoring, xử lý sự cố và setup ở mức làm quen) với giao diện **Ocean Navy / Cerulean / Teal**.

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

Mỗi node là một "máy chủ": vào bằng `ssh-pri` / `ssh-rep1` / `ssh-rep2`, điều khiển MariaDB bằng `mariadbctl start|stop|restart|status|log`. Cả 3 node và console dùng chung thư mục `/backup`.

- **Khởi động nhanh (~10 giây, <1 GB RAM)**: không cần mount Docker socket, không cần VM nặng.
- **Cổng riêng `8766`**: chạy song song với `CKA-KIT` (`8765`) mà không xung đột.
- **Chấm điểm tự động (Auto-Grader)**: kiểm tra trực tiếp trạng thái SQL trên 3 node + file kết quả trong `answers/`.

## Khởi chạy nhanh (Quick Start)

```powershell
git clone https://github.com/datphungne/MariaDB-Kit.git
cd MariaDB-Kit
docker compose up -d --build
```

Sau đó mở trình duyệt tại: **http://127.0.0.1:8766**

Làm xong một lab, bấm **Kết thúc Lab** trên web để xóa dữ liệu lab, file backup, phiên treo và đưa 3 node về sạch.

Tắt để trả lại RAM (giữ dữ liệu):

```powershell
docker compose stop
```

Xóa sạch dữ liệu và làm lại từ đầu:

```powershell
docker compose down -v
```

> **Lưu ý:** bấm **Setup Lab** hoặc **Kết thúc Lab** của bất kỳ lab nào đều xóa toàn bộ database, tài khoản và replication của các lab trước. Tiến độ PASS vẫn được giữ.

## 11 Labs · 47 Bài tập tự động chấm điểm

| Lab | Chủ đề | Bài tập | Trọng tâm |
| :--- | :--- | :---: | :--- |
| 01 | Kiến trúc & cấu hình | 4 | `datadir`, `server_id`, InnoDB, metadata |
| 02 | Bảo mật & RBAC | 4 | Role, quyền tối thiểu, kiểm toán SUPER |
| 03 | Index & Transaction | 4 | `EXPLAIN`, composite index, rollback, `ALGORITHM=INSTANT` |
| 04 | Backup logic | 4 | `mariadb-dump`, restore sang DB khác, binary log |
| 05 | **Replication cơ bản** | 4 | GTID, read-only, parallel, delayed replica |
| 06 | Monitoring & triage | 4 | KPI, bảng thiếu primary key, replica bị dừng |
| 07 | Sự cố production | 4 | Lỗi 1062, lock treo, cạn kết nối, server không khởi động |
| 08 | **Backup vật lý & Restore** | 7 | `mariadb-backup` full/incremental/stream, PITR, restore lên DR, restore một bảng |
| 09 | Setup & hardening | 4 | Dựng replica từ máy trắng, file cấu hình, dọn tài khoản, quyền backup |
| 10 | **Replication nâng cao** | 4 | Semi-sync, sửa lệch dữ liệu, failover, đưa primary cũ quay lại |
| 11 | Thi trực sự cố | 4 | 4 ticket không gợi ý sẵn nguyên nhân |

## Lệnh viết tắt trong Terminal

Bên trong khung **Live Shell** của Web Console đã nạp sẵn các alias tiện dụng:

- `m-pri` — kết nối `mariadb` tới `mariadb-primary` (root)
- `m-rep1` — kết nối `mariadb` tới `mariadb-replica1` (root)
- `m-rep2` — kết nối `mariadb` tới `mariadb-replica2` (root)
- `m-dump` — chạy `mariadb-dump` trỏ sẵn về `mariadb-primary`
- `m-admin` — chạy `mariadb-admin` trỏ sẵn về `mariadb-primary`
- `ssh-pri` / `ssh-rep1` / `ssh-rep2` — vào hệ điều hành của từng node
- `m-status` — in nhanh trạng thái `server_id`, `read_only`, `gtid_current_pos` và `Seconds_Behind_Master` của cả 3 node

## Chạy bộ kiểm thử tự động

```powershell
python -m unittest discover -s tests -v
```
