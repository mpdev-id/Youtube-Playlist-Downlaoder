# YT Playlist Downloader

Download YouTube playlists & videos dengan GUI minimalis. Support HD/1080p, kontrol Pause/Resume/Skip/Stop.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Platform](https://img.shields.io/badge/Platform-Windows-green)

---

## Features

- 🎬 Download playlist atau single video
- 🎵 Format: Video (MP4 H264+AAC) atau Audio (MP3 320kbps)
- 📺 Kualitas terbaik otomatis (sampai 1080p)
- ⏸ Pause / ▶ Resume download
- ⏭ Skip video saat ini
- ⏹ Stop semua download
- 📊 Progress bar + speed real-time
- 🌙 Dark mode UI

---

## Requirements

| Software | Fungsi | Download |
|----------|--------|----------|
| **Python 3.10+** | Runtime | https://python.org/downloads |
| **FFmpeg** | Merge video+audio | https://www.gyan.dev/ffmpeg/builds/ |
| **Deno** | YouTube signature decryption (HD) | Otomatis via script |

---

## Instalasi

### 1. Install Python

Download dari https://python.org/downloads

> ⚠️ **PENTING:** Centang "Add Python to PATH" saat install!

### 2. Install FFmpeg

1. Download dari https://www.gyan.dev/ffmpeg/builds/ (pilih `ffmpeg-release-essentials.zip`)
2. Extract ke folder (misal `C:\ffmpeg`)
3. Tambahkan `C:\ffmpeg\bin` ke System PATH:
   - Buka **Settings** → Search "Environment Variables"
   - Edit **Path** → Add `C:\ffmpeg\bin`
4. Verifikasi: buka CMD/PowerShell, ketik:
   ```
   ffmpeg -version
   ```

### 3. Install Deno (untuk HD/1080p)

Buka PowerShell, jalankan:

```powershell
# Download & install Deno
Invoke-WebRequest -Uri "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip" -OutFile "$env:TEMP\deno.zip"
Expand-Archive -Path "$env:TEMP\deno.zip" -DestinationPath "$env:USERPROFILE\.deno\bin" -Force
Remove-Item "$env:TEMP\deno.zip"
```

Tambahkan ke PATH (jika belum):
```powershell
$denoPath = "$env:USERPROFILE\.deno\bin"
$currentPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($currentPath -notlike "*$denoPath*") {
    [Environment]::SetEnvironmentVariable("Path", "$currentPath;$denoPath", "User")
}
```

Verifikasi:
```
deno --version
```

### 4. Install Python Dependencies

```bash
pip install yt-dlp customtkinter
```

### 5. (Opsional) Update yt-dlp

YouTube sering berubah, update berkala:
```bash
pip install -U yt-dlp
```

---

## Cara Pakai

### Jalankan App

```bash
python yt_playlist_downloader.py
```

### Langkah Download

1. **Paste URL** — playlist atau single video YouTube
2. **Pilih folder** output (default: Downloads)
3. **Pilih format** — Video (MP4) atau Audio (MP3)
4. **Klik Download** ⬇

### Kontrol Download

| Tombol | Fungsi |
|--------|--------|
| ⏸ **Pause** | Pause download saat ini |
| ▶ **Resume** | Lanjutkan download yang di-pause |
| ⏭ **Skip** | Skip video saat ini, lanjut ke berikutnya |
| ⏹ **Stop** | Hentikan semua download |

---

## Troubleshooting

### ❌ "No supported JavaScript runtime"
→ Deno belum terinstall. Ikuti langkah 3 di atas.

### ❌ Audio tidak ada / "unsupported"
→ Pastikan format `bestvideo[ext=mp4]+bestaudio[ext=m4a]` digunakan (sudah default).
→ Pastikan FFmpeg terinstall dan ada di PATH.

### ❌ "Could not copy Chrome cookie database"
→ Jangan centang "Use browser cookies", atau tutup browser dulu sebelum download.

### ❌ Download gagal / 0 video
→ Update yt-dlp: `pip install -U yt-dlp`
→ Cek apakah playlist public (bukan private).

### ❌ Kualitas rendah (360p)
→ Deno belum terinstall atau tidak di PATH. Tanpa Deno, hanya format 360p yang tersedia.

---

## Struktur File

```
idm/
├── yt_playlist_downloader.py   # Main app
└── README.md                   # Dokumentasi ini
```

---

## Tech Stack

- **GUI**: CustomTkinter (dark mode)
- **Downloader**: yt-dlp (subprocess per video)
- **Merger**: FFmpeg (H264+AAC → MP4)
- **JS Runtime**: Deno (YouTube signature decryption)

---

## License

Free for personal use.
