# Bot Discord Chia Đội ARAM & Phát Nhạc

Bot Discord gọn nhẹ dùng lệnh Slash (`/`) để chia đội ARAM / nội chiến, lưu tạm người ngoài Discord, và phát nhạc rõ nét vào kênh thoại.

## Tính năng
### ⚔️ Chia đội & Random người chơi
* **`/chia_doi`** — Tự lấy toàn bộ người đang ở kênh thoại + **người ngoài Discord đang lưu tạm** chia thành 2 đội Xanh/Đỏ, có nút **🔄 Chia lại đội** và **🗑️ Xóa DS người ngoài**.
* **`/them_nguoi`** — Lưu tạm tên người ngoài Discord (bỏ trống để xem danh sách đang lưu).
* **`/xoa_nguoi`** — Xóa 1 hoặc nhiều người khỏi danh sách lưu tạm (bỏ trống để xóa sạch toàn bộ).
* **`/random_nguoi`** — Bốc thăm ngẫu nhiên 1 hoặc nhiều người chơi (Voice + người ngoài đã lưu tạm).

### 🎵 Phát nhạc trong kênh thoại *(lệnh tiếng Việt, không trùng bot khác)*
* **`/nhac`** — Nhập tên bài hát (tự tìm YouTube) hoặc dán link YouTube/SoundCloud để phát ngay (có hàng đợi & nút điều khiển **⏯️ Dừng/Tiếp**, **⏭️ Qua bài**, **⏹️ Tắt nhạc**).
* **`/qua_bai`** — Chuyển sang bài tiếp theo.
* **`/tam_dung`** — Tạm dừng / phát tiếp.
* **`/hang_doi`** — Xem hàng đợi bài hát.
* **`/am_luong`** — Chỉnh âm lượng từ `10%` đến `150%` (mặc định `70%`).
* **`/tat_nhac`** — Dừng nhạc, xóa hàng đợi và rời kênh thoại.

### 🎮 Mini-game
* **`/oantuti`** — Chơi Oẳn Tù Tì 1v1 bí mật bằng nút bấm **✊ Búa / ✋ Bao / ✌️ Kéo** với bạn bè (tag `doi_thu`, thêm nội dung `keo` tùy chọn) hoặc đấu trực tiếp với Bot, có nút **🔄 Tái đấu**.

---

## Cách chạy Bot
1. Tạo file `.env` cùng thư mục với `bot.py` và điền:
   ```env
   DISCORD_TOKEN=your_discord_bot_token_here
   ```
2. **Windows:** Cài Python 3.10+ rồi nhấp đúp **`Chay_Bot.bat`** (tự cài đầy đủ `discord.py[voice]`, `yt-dlp`, `FFmpeg` đóng gói sẵn).
3. **Linux / VPS:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python3 bot.py
   ```

### Quyền Bot cần khi mời vào Server (OAuth2)
* **Scopes:** `bot`, `applications.commands`
* **Bot Permissions:** `View Channels`, `Send Messages`, `Embed Links`, `Connect`, `Speak`
