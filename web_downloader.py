"""
YT Downloader - Web Version (Zero Storage / Stream-to-Client)
Server TIDAK menyimpan file apapun ke disk.
Flow: Fetch info → GET /api/stream/... → FFmpeg pipe → browser download

Run: python web_downloader.py → http://localhost:5000
"""

from flask import Flask, render_template, request, jsonify, Response
import threading
import subprocess
import sys
import os
import re
import json
import time
import uuid
import queue

try:
    import yt_dlp
except ImportError:
    os.system("pip install yt-dlp")
    import yt_dlp

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.urandom(24)

DENO_EXE = os.path.join(os.path.expanduser("~"), ".deno", "bin", "deno.exe")

# Session store: hanya simpan metadata (tidak ada file)
sessions = {}


def get_session(sid):
    if sid not in sessions:
        sessions[sid] = {
            "id": sid,
            "videos": [],
            "format": "mp4",
            "created_at": time.time(),
        }
    return sessions[sid]


def video_state(v):
    return {
        "id": v["id"],
        "title": v["title"],
        "url": v["url"],
        "index": v["index"],
    }


# Cleanup sessions setelah 2 jam
def cleanup():
    while True:
        time.sleep(600)
        now = time.time()
        to_del = [s for s, d in sessions.items() if (now - d["created_at"]) > 7200]
        for sid in to_del:
            del sessions[sid]

threading.Thread(target=cleanup, daemon=True).start()


# ── Routes ──────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/session", methods=["POST"])
def create_session():
    sid = str(uuid.uuid4())[:12]
    get_session(sid)
    return jsonify({"session_id": sid})


@app.route("/api/fetch", methods=["POST"])
def fetch_playlist():
    data = request.json
    sid = data.get("session_id", "")
    url = data.get("url", "").strip()
    fmt = data.get("format", "mp4")

    if not url:
        return jsonify({"error": "URL required"}), 400

    session = get_session(sid)
    session["format"] = fmt
    session["videos"] = []

    try:
        is_single = "watch?v=" in url or "youtu.be/" in url

        if is_single:
            opts = {"quiet": True, "no_playlist": True}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if info is None:
                return jsonify({"error": "Could not extract video info"}), 400
            if "entries" in info:
                info = list(info["entries"])[0]

            videos = [{
                "id": info.get("id", "0"),
                "title": info.get("title", "Video"),
                "url": url,
                "index": 0,
            }]
            playlist_title = info.get("title", "Single Video")

        else:
            opts = {"extract_flat": True, "quiet": True}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if info is None:
                return jsonify({"error": "Could not extract playlist info"}), 400

            if "entries" in info:
                entries = [e for e in info["entries"] if e]
                playlist_title = info.get("title", "Playlist")
            else:
                entries = [info]
                playlist_title = info.get("title", "Video")

            videos = []
            for i, e in enumerate(entries):
                vid_id = e.get("id", str(i))
                videos.append({
                    "id": vid_id,
                    "title": e.get("title") or f"Video {i+1}",
                    "url": e.get("webpage_url") or f"https://www.youtube.com/watch?v={vid_id}",
                    "index": i,
                })

        session["videos"] = videos
        return jsonify({
            "playlist_title": playlist_title,
            "count": len(videos),
            "videos": [video_state(v) for v in videos],
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/stream/<sid>/<video_id>")
def stream_video(sid, video_id):
    """
    Stream video/audio langsung dari YouTube ke browser.
    Tidak ada file disimpan di server.

    Cara kerja:
    - MP4: yt-dlp get best pre-muxed mp4 URL → proxy stream ke browser
    - MP4 HD: yt-dlp pipe video+audio → FFmpeg merge (stdout) → stream ke browser
    - MP3: yt-dlp pipe audio → FFmpeg convert (stdout) → stream ke browser
    """
    session = get_session(sid)
    fmt = request.args.get("fmt", session.get("format", "mp4"))

    # Find video
    video = next((v for v in session["videos"] if v["id"] == video_id), None)
    if not video:
        return jsonify({"error": "Video not found"}), 404

    video_url = video["url"]
    safe_title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', video["title"])[:80]

    # Build yt-dlp command for piped output (no file write)
    ydlp_base = [sys.executable, "-m", "yt_dlp", "--no-playlist"]
    if os.path.exists(DENO_EXE):
        ydlp_base += ["--js-runtimes", f"deno:{DENO_EXE}", "--remote-components", "ejs:github"]

    if fmt == "mp3":
        # yt-dlp → FFmpeg → MP3 stdout stream
        ydlp_cmd = ydlp_base + [
            "-f", "bestaudio/best",
            "-o", "-",           # output to stdout
            "--quiet",
            video_url,
        ]
        ffmpeg_cmd = [
            "ffmpeg", "-i", "pipe:0",
            "-vn",
            "-acodec", "libmp3lame", "-q:a", "0",
            "-f", "mp3",
            "pipe:1",
        ]
        content_type = "audio/mpeg"
        filename = f"{safe_title}.mp3"

        def generate():
            ydlp_proc = subprocess.Popen(
                ydlp_cmd,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            )
            ffmpeg_proc = subprocess.Popen(
                ffmpeg_cmd,
                stdin=ydlp_proc.stdout,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            )
            ydlp_proc.stdout.close()
            try:
                while True:
                    chunk = ffmpeg_proc.stdout.read(65536)
                    if not chunk:
                        break
                    yield chunk
            finally:
                ydlp_proc.terminate()
                ffmpeg_proc.terminate()

    else:
        # MP4: yt-dlp → FFmpeg merge (video+audio) → MP4 stdout stream
        ydlp_video_cmd = ydlp_base + [
            "-f", "bestvideo[ext=mp4]/bestvideo",
            "-o", "-",
            "--quiet",
            video_url,
        ]
        ydlp_audio_cmd = ydlp_base + [
            "-f", "bestaudio[ext=m4a]/bestaudio",
            "-o", "-",
            "--quiet",
            video_url,
        ]

        # Check if pre-muxed mp4 available (simpler - 1 stream)
        try:
            check_opts = {"quiet": True, "no_playlist": True, "simulate": True,
                         "format": "best[ext=mp4]"}
            with yt_dlp.YoutubeDL(check_opts) as ydl:
                check_info = ydl.extract_info(video_url, download=False)
            has_premuxed = check_info is not None
        except:
            has_premuxed = False

        if has_premuxed:
            # Single pre-muxed stream (simpler, no FFmpeg needed)
            ydlp_cmd = ydlp_base + [
                "-f", "best[ext=mp4]/best",
                "-o", "-",
                "--quiet",
                video_url,
            ]
            content_type = "video/mp4"
            filename = f"{safe_title}.mp4"

            def generate():
                proc = subprocess.Popen(
                    ydlp_cmd,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                try:
                    while True:
                        chunk = proc.stdout.read(65536)
                        if not chunk:
                            break
                        yield chunk
                finally:
                    proc.terminate()
        else:
            # Need FFmpeg to merge video+audio streams
            ydlp_cmd = ydlp_base + [
                "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio",
                "-o", "-",
                "--quiet",
                video_url,
            ]
            ffmpeg_merge_cmd = [
                "ffmpeg",
                "-i", "pipe:0",          # merged input from yt-dlp
                "-c:v", "copy",          # no re-encode
                "-c:a", "aac",
                "-f", "mp4",
                "-movflags", "frag_keyframe+empty_moov+faststart",  # streaming-friendly MP4
                "pipe:1",
            ]
            content_type = "video/mp4"
            filename = f"{safe_title}.mp4"

            def generate():
                ydlp_proc = subprocess.Popen(
                    ydlp_cmd,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                ffmpeg_proc = subprocess.Popen(
                    ffmpeg_merge_cmd,
                    stdin=ydlp_proc.stdout,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                ydlp_proc.stdout.close()
                try:
                    while True:
                        chunk = ffmpeg_proc.stdout.read(65536)
                        if not chunk:
                            break
                        yield chunk
                finally:
                    ydlp_proc.terminate()
                    ffmpeg_proc.terminate()

    # Stream response ke browser sebagai file download
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Accel-Buffering": "no",
        "Cache-Control": "no-cache",
    }
    return Response(generate(), mimetype=content_type, headers=headers)


if __name__ == "__main__":
    print("=" * 55)
    print("  YT Downloader - Zero Storage / Stream-to-Client")
    print("  Server tidak menyimpan file apapun ke disk!")
    print("  Open: http://localhost:5000")
    print("=" * 55)
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
