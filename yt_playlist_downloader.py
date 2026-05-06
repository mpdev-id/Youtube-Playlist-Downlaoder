"""
YouTube Playlist Downloader - Minimalist GUI
Features: Pause, Resume, Skip, Stop controls
Requirements: pip install yt-dlp customtkinter
"""

import customtkinter as ctk
import threading
import subprocess
import os
import sys
import signal
import re
import json
from pathlib import Path

try:
    import yt_dlp
except ImportError:
    os.system("pip install yt-dlp")
    import yt_dlp

# Theme
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("YT Playlist Downloader")
        self.geometry("650x560")
        self.resizable(False, False)
        
        self.total_videos = 0
        self.current_video = 0
        self.is_downloading = False
        self.is_paused = False
        self.skip_current = False
        self.stop_all = False
        self.current_process = None
        self.download_thread = None
        self.playlist_entries = []

        # Header
        ctk.CTkLabel(self, text="YT Playlist Downloader",
                     font=("Segoe UI", 22, "bold")).pack(pady=(15, 3))
        ctk.CTkLabel(self, text="Paste playlist or video URL",
                     font=("Segoe UI", 12), text_color="gray").pack(pady=(0, 8))

        # URL Input
        self.url_entry = ctk.CTkEntry(self, width=580, height=40,
                                       placeholder_text="https://youtube.com/playlist?list=...")
        self.url_entry.pack(pady=6)

        # Output folder
        folder_frame = ctk.CTkFrame(self, fg_color="transparent")
        folder_frame.pack(pady=4)
        self.folder_var = ctk.StringVar(value=str(Path.home() / "Downloads"))
        ctk.CTkEntry(folder_frame, width=440, height=35, textvariable=self.folder_var).pack(side="left", padx=5)
        ctk.CTkButton(folder_frame, text="Browse", width=80, height=35,
                      command=self.browse_folder).pack(side="left")

        # Format selection
        format_frame = ctk.CTkFrame(self, fg_color="transparent")
        format_frame.pack(pady=6)
        self.format_var = ctk.StringVar(value="mp4")
        ctk.CTkRadioButton(format_frame, text="Video (MP4)", variable=self.format_var,
                           value="mp4").pack(side="left", padx=20)
        ctk.CTkRadioButton(format_frame, text="Audio (MP3)", variable=self.format_var,
                           value="mp3").pack(side="left", padx=20)

        # Control buttons
        ctrl_frame = ctk.CTkFrame(self, fg_color="transparent")
        ctrl_frame.pack(pady=8)

        self.btn_start = ctk.CTkButton(ctrl_frame, text="⬇ Download", width=120, height=40,
                                        font=("Segoe UI", 13, "bold"),
                                        fg_color="#2563eb", hover_color="#1d4ed8",
                                        command=self.start_download)
        self.btn_start.pack(side="left", padx=4)

        self.btn_pause = ctk.CTkButton(ctrl_frame, text="⏸ Pause", width=100, height=40,
                                        fg_color="#f59e0b", hover_color="#d97706",
                                        command=self.toggle_pause, state="disabled")
        self.btn_pause.pack(side="left", padx=4)

        self.btn_skip = ctk.CTkButton(ctrl_frame, text="⏭ Skip", width=100, height=40,
                                       fg_color="#8b5cf6", hover_color="#7c3aed",
                                       command=self.skip_video, state="disabled")
        self.btn_skip.pack(side="left", padx=4)

        self.btn_stop = ctk.CTkButton(ctrl_frame, text="⏹ Stop", width=100, height=40,
                                       fg_color="#ef4444", hover_color="#dc2626",
                                       command=self.stop_download, state="disabled")
        self.btn_stop.pack(side="left", padx=4)

        # Progress
        self.progress = ctk.CTkProgressBar(self, width=580)
        self.progress.pack(pady=5)
        self.progress.set(0)

        self.status_label = ctk.CTkLabel(self, text="Ready", font=("Segoe UI", 11), text_color="gray")
        self.status_label.pack(pady=2)

        # Log
        self.log_box = ctk.CTkTextbox(self, width=580, height=150, font=("Consolas", 10))
        self.log_box.pack(pady=6)

        self.log(f"yt-dlp version: {yt_dlp.version.__version__}")
        self.log("Controls: Pause/Resume, Skip current, Stop all")

    def browse_folder(self):
        from tkinter import filedialog
        folder = filedialog.askdirectory()
        if folder:
            self.folder_var.set(folder)

    def log(self, msg):
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")

    def set_controls(self, downloading=False):
        """Enable/disable controls based on state"""
        if downloading:
            self.btn_start.configure(state="disabled")
            self.btn_pause.configure(state="normal")
            self.btn_skip.configure(state="normal")
            self.btn_stop.configure(state="normal")
            self.url_entry.configure(state="disabled")
        else:
            self.btn_start.configure(state="normal")
            self.btn_pause.configure(state="disabled", text="⏸ Pause")
            self.btn_skip.configure(state="disabled")
            self.btn_stop.configure(state="disabled")
            self.url_entry.configure(state="normal")

    def toggle_pause(self):
        if not self.is_downloading:
            return
        if self.is_paused:
            # Resume
            self.is_paused = False
            self.btn_pause.configure(text="⏸ Pause", fg_color="#f59e0b", hover_color="#d97706")
            self.status_label.configure(text=f"Downloading {self.current_video}/{self.total_videos}...", text_color="cyan")
            self.log("▶ Resumed")
            # Resume subprocess
            if self.current_process and self.current_process.poll() is None:
                try:
                    import ctypes
                    kernel32 = ctypes.windll.kernel32
                    handle = kernel32.OpenThread(0x0002, False, self.current_process.pid)
                    # Can't reliably resume thread on Windows, use event instead
                except:
                    pass
        else:
            # Pause
            self.is_paused = True
            self.btn_pause.configure(text="▶ Resume", fg_color="#22c55e", hover_color="#16a34a")
            self.status_label.configure(text="⏸ Paused", text_color="yellow")
            self.log("⏸ Paused - click Resume to continue")

    def skip_video(self):
        if not self.is_downloading:
            return
        self.skip_current = True
        self.is_paused = False
        self.btn_pause.configure(text="⏸ Pause", fg_color="#f59e0b", hover_color="#d97706")
        self.log(f"⏭ Skipping current video...")
        # Kill current download process
        if self.current_process and self.current_process.poll() is None:
            self.current_process.terminate()

    def stop_download(self):
        if not self.is_downloading:
            return
        self.stop_all = True
        self.is_paused = False
        self.log("⏹ Stopping all downloads...")
        self.status_label.configure(text="Stopping...", text_color="orange")
        # Kill current process
        if self.current_process and self.current_process.poll() is None:
            self.current_process.terminate()

    def start_download(self):
        url = self.url_entry.get().strip()
        if not url:
            self.status_label.configure(text="Enter a URL first", text_color="orange")
            return

        # Reset state
        self.is_downloading = True
        self.is_paused = False
        self.skip_current = False
        self.stop_all = False
        self.current_video = 0
        self.progress.set(0)
        self.log_box.delete("1.0", "end")
        self.set_controls(downloading=True)
        self.status_label.configure(text="Fetching playlist info...", text_color="cyan")

        self.download_thread = threading.Thread(target=self.download_playlist, args=(url,), daemon=True)
        self.download_thread.start()

    def download_playlist(self, url):
        output_path = self.folder_var.get()
        fmt = self.format_var.get()

        # First extract playlist/video info
        try:
            is_single = 'watch?v=' in url or 'youtu.be/' in url

            if is_single:
                # Single video: fetch full metadata
                opts = {'quiet': True, 'no_playlist': True}
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)

                if info is None:
                    self.after(0, lambda: self.log("ERROR: Could not extract video info"))
                    self.after(0, lambda: self.finish_download())
                    return

                if 'entries' in info:
                    info = list(info['entries'])[0]

                self.playlist_entries = [info]
                self.total_videos = 1
                title = info.get('title', 'Video')
            else:
                # Playlist: extract_flat for fast listing
                opts = {'extract_flat': True, 'quiet': True}
                with yt_dlp.YoutubeDL(opts) as ydl:
                    info = ydl.extract_info(url, download=False)

                if info is None:
                    self.after(0, lambda: self.log("ERROR: Could not extract info"))
                    self.after(0, lambda: self.finish_download())
                    return

                if 'entries' in info:
                    self.playlist_entries = [e for e in info['entries'] if e]
                    self.total_videos = len(self.playlist_entries)
                    title = info.get('title', 'Playlist')
                else:
                    self.playlist_entries = [info]
                    self.total_videos = 1
                    title = info.get('title', 'Video')

            self.after(0, lambda: self.log(f"Playlist: {title} ({self.total_videos} videos)"))

        except Exception as e:
            self.after(0, lambda: self.log(f"Error: {e}"))
            self.after(0, lambda: self.finish_download())
            return

        # Download each video one by one
        for i, entry in enumerate(self.playlist_entries):
            if self.stop_all:
                break

            # Wait while paused
            while self.is_paused and not self.stop_all:
                import time
                time.sleep(0.3)

            if self.stop_all:
                break

            self.skip_current = False
            self.current_video = i + 1
            video_url = entry.get('url') or entry.get('webpage_url') or f"https://www.youtube.com/watch?v={entry.get('id')}"
            video_title = entry.get('title', f'Video {i+1}')

            self.after(0, lambda t=video_title, n=self.current_video: self.log(f"\n[{n}/{self.total_videos}] {t}"))
            self.after(0, lambda n=self.current_video: self.status_label.configure(
                text=f"Downloading {n}/{self.total_videos}...", text_color="cyan"))
            self.after(0, lambda: self.progress.set(0))

            # Build yt-dlp command
            deno_path = r"C:\Users\mnpra\.deno\bin"
            cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist",
                   "--js-runtimes", f"deno:{deno_path}\\deno.exe",
                   "--remote-components", "ejs:github"]

            if fmt == "mp3":
                cmd += ["-f", "bestaudio/best",
                        "-x", "--audio-format", "mp3", "--audio-quality", "0"]
            else:
                # H264 video + AAC audio = native MP4 (compatible with all players)
                # This ensures audio works (no Opus/VP9 in MP4 container issues)
                cmd += ["-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                        "--merge-output-format", "mp4"]

            idx = str(i + 1).zfill(2)
            cmd += ["-o", os.path.join(output_path, f"{idx} - %(title)s.%(ext)s")]
            cmd += ["--newline"]  # Progress on new lines
            cmd += [video_url]

            # Run download subprocess
            success = self.run_download_process(cmd)

            if self.stop_all:
                break

            if self.skip_current:
                self.after(0, lambda t=video_title: self.log(f"  ⏭ Skipped: {t}"))
                continue

            if success:
                self.after(0, lambda t=video_title: self.log(f"  Done: {t}"))
            else:
                self.after(0, lambda t=video_title: self.log(f"  Failed: {t}"))

            # Update overall progress
            pct = self.current_video / self.total_videos
            self.after(0, lambda p=pct: self.progress.set(p))

        # Finished
        self.after(0, self.finish_download)

    def run_download_process(self, cmd):
        """Run yt-dlp as subprocess with pause/skip/stop support"""
        try:
            self.current_process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding='utf-8',
                errors='replace',
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )

            while True:
                # Check stop/skip
                if self.stop_all or self.skip_current:
                    self.current_process.terminate()
                    try:
                        self.current_process.wait(timeout=5)
                    except:
                        self.current_process.kill()
                    return False

                # Wait while paused
                while self.is_paused and not self.stop_all and not self.skip_current:
                    import time
                    time.sleep(0.3)

                # Read output
                line = self.current_process.stdout.readline()
                if not line and self.current_process.poll() is not None:
                    break

                line = line.strip()
                if not line:
                    continue

                # Parse progress
                if '[download]' in line and '%' in line:
                    match = re.search(r'(\d+\.?\d*)%', line)
                    if match:
                        pct = float(match.group(1)) / 100
                        self.after(0, lambda p=pct: self.progress.set(p))

                    # Extract speed
                    speed_match = re.search(r'at\s+([\d.]+\w+/s)', line)
                    if speed_match:
                        speed = speed_match.group(1)
                        self.after(0, lambda s=speed, n=self.current_video:
                                   self.status_label.configure(
                                       text=f"Downloading {n}/{self.total_videos} | {s}"))
                elif '[download]' in line and 'Destination' in line:
                    pass  # Skip destination lines
                elif 'ERROR' in line:
                    self.after(0, lambda l=line: self.log(f"  ! {l}"))

            return self.current_process.returncode == 0

        except Exception as e:
            self.after(0, lambda: self.log(f"  Process error: {e}"))
            return False
        finally:
            self.current_process = None

    def finish_download(self):
        self.is_downloading = False
        self.is_paused = False
        self.set_controls(downloading=False)

        if self.stop_all:
            self.status_label.configure(text=f"Stopped. {self.current_video-1}/{self.total_videos} downloaded", text_color="orange")
            self.log(f"\nStopped by user. Files in: {self.folder_var.get()}")
        else:
            self.progress.set(1)
            self.status_label.configure(text=f"Done! {self.total_videos} videos", text_color="green")
            self.log(f"\nAll done! Files in: {self.folder_var.get()}")


if __name__ == "__main__":
    app = App()
    app.mainloop()
