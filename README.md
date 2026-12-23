# Bot Discord Chia Đội & Random Người Chơi (ARAM / Nội Chiến)

Bot Discord gọn nhẹ dùng lệnh Slash (`/`) để tự động chia 2 đội **🔵 Xanh** vs **🔴 Đỏ** hoặc bốc thăm ngẫu nhiên người chơi từ **Kênh thoại (Voice Channel)** hoặc danh sách nhập tay.

## Tính năng
* **`/chia_doi`** — Tự lấy toàn bộ người đang ở kênh thoại (bỏ qua bot) chia thành 2 đội Xanh/Đỏ, có nút **🔄 Chia lại đội**, hỗ trợ `bo_qua` (loại người ngồi nghe/AFK) và `danh_sach` (nhập tay).
* **`/random_nguoi`** — Bốc thăm ngẫu nhiên 1 hoặc nhiều người chơi, có nút **🎲 Bốc thăm lại**.

---

## Cách host Bot (cho bạn bè)

### 1. Chuẩn bị file `.env`
* Copy file `.env.example` và đổi tên thành `.env`.
* Mở `.env` và điền `DISCORD_TOKEN` của bot vào sau dấu `=`:
  ```env
  DISCORD_TOKEN=your_discord_bot_token_here
  ```
* *(Nếu host trên VPS/Cloud như PebbleHost, Railway, Render... thì thêm biến môi trường `DISCORD_TOKEN` trong phần Environment Variables là được, không cần file `.env`.)*

### 2. Chạy trên Windows (1 cú nhấp chuột)
1. Cài **Python 3.10+** (khi cài nhớ tích **Add Python to PATH**).
2. Nhấp đúp vào **`Chay_Bot.bat`** — script sẽ tự tạo môi trường ảo, cài thư viện và khởi động bot!

### 3. Chạy trên Linux / VPS / Cloud Host
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 bot.py
```

### Quyền Bot cần khi mời vào Server (Discord Developer Portal → OAuth2)
* **Scopes:** `bot`, `applications.commands`
* **Bot Permissions:** `View Channels`, `Send Messages`, `Embed Links`
