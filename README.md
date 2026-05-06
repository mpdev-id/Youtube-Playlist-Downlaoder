# 🎬 YT Downloader — Zero Storage Web App

> Download YouTube video & playlist langsung ke browser. Server hanya jadi **jembatan streaming** — tidak ada file yang disimpan di server.

![Python](https://img.shields.io/badge/Python-3.9%2B-blue?logo=python) ![Flask](https://img.shields.io/badge/Flask-3.x-black?logo=flask) ![DaisyUI](https://img.shields.io/badge/DaisyUI-4.x-purple) ![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ Fitur

| Fitur | Keterangan |
|---|---|
| 🎬 Video MP4 | Download video kualitas terbaik |
| 🎵 Audio MP3 | Konversi audio langsung via FFmpeg |
| 📋 Playlist | Download satu per satu atau semua sekaligus |
| 🔗 Single Video | Dukung format `watch?v=` dan `youtu.be/` |
| ⚡ Zero Storage | Streaming langsung ke browser, server bersih |
| 📊 Admin Dashboard | Analytics kunjungan, fetch, download |
| 🔍 SEO Manager | Title, meta, OG, robots, Google Analytics |
| 📣 Ad Manager | Slot iklan atas/bawah/kiri/kanan |
| 🔒 Admin Panel | URL tersembunyi, login terproteksi |

---

## 🗂️ Struktur File

```
yt-downloader/
├── web_downloader.py       # Backend Flask (main)
├── data/
│   ├── analytics.json      # Data statistik (auto-created)
│   └── settings.json       # SEO & ad settings (auto-created)
├── templates/
│   ├── index.html          # Halaman client
│   ├── admin_base.html     # Base template admin
│   ├── admin_login.html    # Halaman login
│   ├── admin_dashboard.html
│   ├── admin_seo.html
│   ├── admin_ads.html
│   └── admin_settings.html
└── static/                 # Aset statis (jika ada)
```

---

## ⚙️ Persyaratan Sistem

| Komponen | Versi Minimum | Catatan |
|---|---|---|
| Python | 3.9+ | Wajib |
| FFmpeg | Latest | Wajib untuk mux video+audio HD |
| yt-dlp | Latest | Auto-install via pip |
| pip | 21+ | Untuk install dependencies |

---

## 🚀 Instalasi

### 1. Lokal / Windows / Mac / Linux Biasa

```bash
# 1. Clone atau download project
git clone https://github.com/username/yt-downloader.git
cd yt-downloader

# 2. Install Python dependencies
pip install flask yt-dlp

# 3. Install FFmpeg
# Windows: https://ffmpeg.org/download.html → tambahkan ke PATH
# Mac:     brew install ffmpeg
# Ubuntu:  sudo apt install ffmpeg -y

# 4. Jalankan
python web_downloader.py
```

Buka: `http://localhost:5000`  
Admin: `http://localhost:5000/dzakiaira`  
Login default: `admin` / `admin123`

---

### 2. VPS (Ubuntu/Debian) — Production dengan Gunicorn + Nginx

```bash
# ── Step 1: Update & install dependencies ──
sudo apt update && sudo apt upgrade -y
sudo apt install python3 python3-pip python3-venv nginx ffmpeg -y

# ── Step 2: Upload project ke VPS ──
# Via SCP:
scp -r ./yt-downloader user@IP_VPS:/var/www/yt-downloader
# Atau clone langsung:
cd /var/www
sudo git clone https://github.com/username/yt-downloader.git
cd yt-downloader

# ── Step 3: Virtual environment ──
python3 -m venv venv
source venv/bin/activate
pip install flask yt-dlp gunicorn

# ── Step 4: Install yt-dlp standalone (lebih stabil) ──
sudo curl -L https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp -o /usr/local/bin/yt-dlp
sudo chmod a+rx /usr/local/bin/yt-dlp

# ── Step 5: Test jalan ──
gunicorn -w 2 -b 0.0.0.0:5000 web_downloader:app

# ── Step 6: Buat systemd service (auto-start) ──
sudo nano /etc/systemd/system/ytdl.service
```

Isi file `ytdl.service`:
```ini
[Unit]
Description=YT Downloader Flask App
After=network.target

[Service]
User=www-data
WorkingDirectory=/var/www/yt-downloader
Environment="PATH=/var/www/yt-downloader/venv/bin"
ExecStart=/var/www/yt-downloader/venv/bin/gunicorn -w 2 -b 127.0.0.1:5000 web_downloader:app
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable ytdl
sudo systemctl start ytdl
sudo systemctl status ytdl
```

**Konfigurasi Nginx:**
```bash
sudo nano /etc/nginx/sites-available/ytdl
```

```nginx
server {
    listen 80;
    server_name yourdomain.com www.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_buffering off;
        proxy_read_timeout 300s;    # penting untuk streaming
        proxy_send_timeout 300s;
        client_max_body_size 0;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/ytdl /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# SSL gratis dengan Certbot
sudo apt install certbot python3-certbot-nginx -y
sudo certbot --nginx -d yourdomain.com
```

---

### 3. aaPanel (BT Panel)

> aaPanel adalah control panel berbasis web populer untuk VPS Linux.

```bash
# ── Step 1: Buka aaPanel → App Store ──
# Install: Python Manager, Nginx, FFmpeg (via terminal)

# ── Step 2: Install FFmpeg via terminal ──
sudo apt install ffmpeg -y    # Ubuntu/Debian
sudo yum install ffmpeg -y   # CentOS

# ── Step 3: Upload file project ──
# Buka aaPanel → Files Manager → /www/wwwroot/
# Upload & extract file project

# ── Step 4: Buat Python environment di aaPanel ──
# aaPanel → Python Manager → Create Project
# - Path: /www/wwwroot/yt-downloader
# - Python: 3.9+
# - Startup file: web_downloader.py
# - Startup: gunicorn -w 2 -b 0.0.0.0:5000 web_downloader:app

# ── Step 5: Install packages ──
pip install flask yt-dlp gunicorn

# ── Step 6: Konfigurasi website di aaPanel ──
# aaPanel → Website → Add Site
# - Domain: yourdomain.com
# - PHP: Pure Static (biarkan kosong)
# Setelah dibuat → klik site → Reverse Proxy
# - Target URL: http://127.0.0.1:5000
```

**Konfigurasi Proxy di aaPanel:**

Di Nginx config site tambahkan:
```nginx
location / {
    proxy_pass http://127.0.0.1:5000;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_buffering off;
    proxy_read_timeout 300s;
}
```

---

### 4. cPanel (Shared Hosting / VPS cPanel)

> ⚠️ cPanel shared hosting biasanya **sangat terbatas** — tidak bisa install FFmpeg, tidak bisa run background process. Disarankan gunakan **cPanel VPS** atau **CloudLinux** yang mendukung Python App.

```bash
# ── Metode: cPanel Python App (Setup App) ──

# Step 1: Login cPanel → Software → Setup Python App
# - Python version: 3.9 / 3.10 / 3.11
# - Application root: yt-downloader
# - Application URL: yourdomain.com
# - Application startup file: web_downloader.py
# - Application Entry point: app
# → CREATE

# Step 2: Install packages via Terminal (cPanel → Terminal)
cd ~/yt-downloader
source /home/username/virtualenv/yt-downloader/3.10/bin/activate
pip install flask yt-dlp

# Step 3: Install ffmpeg (jika diizinkan provider)
# Cek dulu: which ffmpeg
# Jika tidak ada, minta support hosting atau upgrade ke VPS

# Step 4: Upload project files
# cPanel → File Manager → /home/username/yt-downloader/
# Upload semua file (web_downloader.py, templates/, data/, static/)

# Step 5: Restart app di cPanel → Setup Python App → Restart
```

> **Catatan cPanel:** Jika FFmpeg tidak tersedia, download MP3 tidak akan berfungsi. Untuk solusi penuh, gunakan **VPS**.

---

### 5. Docker (Opsional)

```dockerfile
# Dockerfile
FROM python:3.11-slim

RUN apt-get update && apt-get install -y ffmpeg curl && \
    curl -L https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp \
         -o /usr/local/bin/yt-dlp && chmod a+rx /usr/local/bin/yt-dlp

WORKDIR /app
COPY . .
RUN pip install flask gunicorn

EXPOSE 5000
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5000", "web_downloader:app"]
```

```bash
docker build -t yt-downloader .
docker run -d -p 5000:5000 --name ytdl yt-downloader
```

---

## 🔒 Keamanan Production

```python
# Ganti admin URL default di web_downloader.py
# Sudah di-custom ke /dzakiaira — jangan share URL ini

# Wajib ganti password default setelah deploy:
# Buka http://yourdomain.com/dzakiaira/settings
```

| Checklist | Status |
|---|---|
| Ganti password `admin123` | ⬜ Lakukan sekarang |
| Pasang SSL (HTTPS) | ⬜ Wajib untuk production |
| Firewall (port 5000 tutup ke publik) | ⬜ Hanya expose via Nginx |
| Update yt-dlp rutin | ⬜ `pip install -U yt-dlp` |

---

## 🆙 Update yt-dlp

YouTube sering mengubah algoritma. Update rutin:

```bash
# Via pip
pip install -U yt-dlp

# Via binary
sudo yt-dlp -U
```

---

## 📋 URL Referensi

| URL | Keterangan |
|---|---|
| `/` | Halaman utama (client) |
| `/dzakiaira` | Admin dashboard |
| `/dzakiaira/login` | Login admin |
| `/dzakiaira/seo` | Pengaturan SEO |
| `/dzakiaira/ads` | Manajemen iklan |
| `/dzakiaira/settings` | Ganti password admin |
| `/api/fetch` | POST — ambil metadata video |
| `/api/stream/<sid>/<id>` | GET — streaming download |

---

## 🐛 Troubleshooting

| Masalah | Solusi |
|---|---|
| `ffmpeg not found` | Install FFmpeg dan pastikan ada di PATH |
| Video tidak bisa didownload | `pip install -U yt-dlp` |
| Streaming putus di tengah | Tambahkan `proxy_read_timeout 300s` di Nginx |
| Admin tidak bisa login | Cek `data/settings.json` — hapus file untuk reset ke default |
| Port 5000 tidak bisa diakses | Cek firewall: `sudo ufw allow 5000` |

---

## 📜 Lisensi

MIT License — bebas digunakan dan dimodifikasi.

---

*Made with ❤️ by @Mnprasetya*
