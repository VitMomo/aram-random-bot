# Hướng dẫn chạy Bot Discord Chia Đội ARAM & Phát Nhạc

## Bước 1: Tạo Bot & lấy Token
1. Vào https://discord.com/developers/applications → **New Application** → **Create**.
2. Cột trái chọn **Bot** → **Reset Token** → **Copy**.

## Bước 2: Mời Bot vào Server Discord
1. Cột trái chọn **OAuth2** → **OAuth2 URL Generator**.
2. **SCOPES:** tích `bot` và `applications.commands`.
3. **BOT PERMISSIONS:** tích `View Channels`, `Send Messages`, `Embed Links`, `Connect` *(Kết nối)* và `Speak` *(Nói)*.
4. Copy **Generated URL** → dán lên trình duyệt → chọn server → **Phê duyệt**.

## Bước 3: Dán Token & chạy Bot
1. Mở `E:\lol-random-bot\.env`, dán Token sau `DISCORD_TOKEN=` rồi lưu lại.
2. Nhấp đúp `E:\lol-random-bot\Chay_Bot.bat` để bật Bot!

---

## Các lệnh trên Discord
* **Chia đội:** `/chia_doi`, `/random_nguoi`, `/them_nguoi`, `/xoa_nguoi`
* **Phát nhạc:** `/nhac`, `/qua_bai`, `/tam_dung`, `/hang_doi`, `/am_luong`, `/tat_nhac`
* **Mini-game:** `/oantuti` *(Oẳn tù tì 1v1 với bạn bè hoặc Bot)*
