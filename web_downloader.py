"""
YT Playlist Downloader - Web Version (Per-Video Control)
Run: python web_downloader.py → http://localhost:5000
"""

from flask import Flask, render_template, request, jsonify, Response, send_file
import threading
import subprocess
import sys
import os
import re
import json
import time
import uuid
import shutil
import queue
import zipfile

try:
    import yt_dlp
except ImportError:
    os.system("pip install yt-dlp")
    import yt_dlp

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.urandom(24)

TEMP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp_downloads")
DENO_EXE = os.path.join(os.path.expanduser("~"), ".deno", "bin", "deno.exe")
os.makedirs(TEMP_DIR, exist_ok=True)

# ── Per-session state ───────────────────────────────────
sessions = {}


def get_session(sid):
    if sid not in sessions:
        dl_dir = os.path.join(TEMP_DIR, sid)
        os.makedirs(dl_dir, exist_ok=True)
        sessions[sid] = {
            "id": sid,
            "videos": [],       # [{id, title, url, status, progress, speed, filename, process}]
            "format": "mp4",
            "download_dir": dl_dir,
            "event_queue": queue.Queue(),
            "created_at": time.time(),
        }
    return sessions[sid]


def push_event(session, data):
    try:
        session["event_queue"].put_nowait(data)
    except queue.Full:
        pass


def video_state(v):
    """Serialize video state for frontend"""
    return {
        "id": v["id"],
        "title": v["title"],
        "status": v["status"],       # idle, downloading, paused, done, error, stopped
        "progress": v["progress"],
        "speed": v["speed"],
        "filename": v.get("filename", ""),
    }


# ── Cleanup ─────────────────────────────────────────────
def cleanup():
    while True:
        time.sleep(600)
        now = time.time()
        to_del = [s for s, d in sessions.items() if (now - d["created_at"]) > 7200]
        for sid in to_del:
            d = sessions[sid]["download_dir"]
            if os.path.exists(d):
                shutil.rmtree(d, ignore_errors=True)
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
    """Fetch playlist info and return video list"""
    data = request.json
    sid = data.get("session_id", "")
    url = data.get("url", "").strip()
    fmt = data.get("format", "mp4")

    if not url:
        return jsonify({"error": "URL required"}), 400

    session = get_session(sid)
    session["format"] = fmt

    # Clean old
    session["videos"] = []
    dl_dir = session["download_dir"]
    if os.path.exists(dl_dir):
        shutil.rmtree(dl_dir, ignore_errors=True)
    os.makedirs(dl_dir, exist_ok=True)

    try:
        # Detect if single video or playlist
        is_playlist = "list=" in url and "watch?v=" not in url
        is_single = "watch?v=" in url or "youtu.be/" in url

        if is_single:
            # Single video: fetch full metadata (no extract_flat)
            opts = {"quiet": True, "no_playlist": True}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if info is None:
                return jsonify({"error": "Could not extract video info"}), 400

            # Handle case where it still returns entries (shouldn't, but safe)
            if "entries" in info:
                info = list(info["entries"])[0]

            video_id = info.get("id", "0")
            videos = [{
                "id": video_id,
                "title": info.get("title", "Video"),
                "url": url,
                "index": 0,
                "status": "idle",
                "progress": 0,
                "speed": "",
                "filename": "",
                "process": None,
                "paused": False,
            }]
            playlist_title = info.get("title", "Single Video")

        else:
            # Playlist: use extract_flat for fast listing
            opts = {"extract_flat": True, "quiet": True}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)

            if info is None:
                return jsonify({"error": "Could not extract playlist info"}), 400

            if "entries" in info:
                entries = [e for e in info["entries"] if e]
                playlist_title = info.get("title", "Playlist")
            else:
                # Single video returned from playlist URL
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
                    "status": "idle",
                    "progress": 0,
                    "speed": "",
                    "filename": "",
                    "process": None,
                    "paused": False,
                })

        session["videos"] = videos

        return jsonify({
            "playlist_title": playlist_title,
            "count": len(videos),
            "videos": [video_state(v) for v in videos],
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/download-video", methods=["POST"])
def download_video():
    """Start downloading a single video"""
    data = request.json
    sid = data.get("session_id", "")
    video_id = data.get("video_id", "")

    session = get_session(sid)
    video = next((v for v in session["videos"] if v["id"] == video_id), None)
    if not video:
        return jsonify({"error": "Video not found"}), 404

    if video["status"] == "downloading":
        return jsonify({"error": "Already downloading"}), 400

    video["status"] = "downloading"
    video["progress"] = 0
    video["speed"] = ""
    video["paused"] = False

    thread = threading.Thread(target=do_download, args=(session, video), daemon=True)
    thread.start()

    return jsonify({"ok": True})


@app.route("/api/download-all-videos", methods=["POST"])
def download_all_videos():
    """Start downloading all idle videos"""
    data = request.json
    sid = data.get("session_id", "")
    session = get_session(sid)

    started = 0
    for video in session["videos"]:
        if video["status"] == "idle":
            video["status"] = "queued"
            started += 1

    if started > 0:
        thread = threading.Thread(target=do_download_queue, args=(session,), daemon=True)
        thread.start()

    return jsonify({"ok": True, "started": started})


@app.route("/api/pause-video", methods=["POST"])
def pause_video():
    data = request.json
    sid = data.get("session_id", "")
    video_id = data.get("video_id", "")
    session = get_session(sid)
    video = next((v for v in session["videos"] if v["id"] == video_id), None)
    if not video:
        return jsonify({"error": "Not found"}), 404
    video["paused"] = True
    video["status"] = "paused"
    push_event(session, {"type": "update", "video": video_state(video)})
    return jsonify({"ok": True})


@app.route("/api/resume-video", methods=["POST"])
def resume_video():
    data = request.json
    sid = data.get("session_id", "")
    video_id = data.get("video_id", "")
    session = get_session(sid)
    video = next((v for v in session["videos"] if v["id"] == video_id), None)
    if not video:
        return jsonify({"error": "Not found"}), 404
    video["paused"] = False
    video["status"] = "downloading"
    push_event(session, {"type": "update", "video": video_state(video)})
    return jsonify({"ok": True})


@app.route("/api/stop-video", methods=["POST"])
def stop_video():
    data = request.json
    sid = data.get("session_id", "")
    video_id = data.get("video_id", "")
    session = get_session(sid)
    video = next((v for v in session["videos"] if v["id"] == video_id), None)
    if not video:
        return jsonify({"error": "Not found"}), 404
    video["status"] = "stopped"
    video["paused"] = False
    proc = video.get("process")
    if proc and proc.poll() is None:
        proc.terminate()
    push_event(session, {"type": "update", "video": video_state(video)})
    return jsonify({"ok": True})


@app.route("/api/stop-all", methods=["POST"])
def stop_all():
    data = request.json
    sid = data.get("session_id", "")
    session = get_session(sid)
    for v in session["videos"]:
        if v["status"] in ("downloading", "paused", "queued"):
            v["status"] = "stopped"
            v["paused"] = False
            proc = v.get("process")
            if proc and proc.poll() is None:
                proc.terminate()
    push_event(session, {"type": "refresh", "videos": [video_state(v) for v in session["videos"]]})
    return jsonify({"ok": True})


@app.route("/api/state")
def get_state():
    sid = request.args.get("session_id", "")
    session = get_session(sid)
    return jsonify({"videos": [video_state(v) for v in session["videos"]]})


@app.route("/api/events")
def events():
    sid = request.args.get("session_id", "")
    session = get_session(sid)

    def stream():
        while True:
            try:
                evt = session["event_queue"].get(timeout=25)
                yield f"data: {json.dumps(evt)}\n\n"
            except queue.Empty:
                yield f"data: {json.dumps({'type':'ping'})}\n\n"

    return Response(stream(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.route("/api/file/<sid>/<filename>")
def serve_file(sid, filename):
    session = get_session(sid)
    path = os.path.join(session["download_dir"], filename)
    if not os.path.exists(path):
        return jsonify({"error": "File not found"}), 404
    return send_file(path, as_attachment=True, download_name=filename)


@app.route("/api/download-zip/<sid>")
def download_zip(sid):
    session = get_session(sid)
    done_files = [v for v in session["videos"] if v["status"] == "done" and v.get("filename")]
    if not done_files:
        return jsonify({"error": "No files"}), 404

    zip_path = os.path.join(session["download_dir"], "playlist.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for v in done_files:
            fpath = os.path.join(session["download_dir"], v["filename"])
            if os.path.exists(fpath):
                zf.write(fpath, v["filename"])

    return send_file(zip_path, as_attachment=True, download_name="playlist.zip")


# ── Download logic ──────────────────────────────────────
def do_download_queue(session):
    """Download queued videos sequentially"""
    for video in session["videos"]:
        if video["status"] == "queued":
            video["status"] = "downloading"
            push_event(session, {"type": "update", "video": video_state(video)})
            do_download(session, video)
            if video["status"] == "stopped":
                # Stop remaining queued
                for v in session["videos"]:
                    if v["status"] == "queued":
                        v["status"] = "idle"
                        push_event(session, {"type": "update", "video": video_state(v)})
                break


def do_download(session, video):
    fmt = session["format"]
    dl_dir = session["download_dir"]
    idx = str(video["index"] + 1).zfill(2)

    cmd = [sys.executable, "-m", "yt_dlp", "--no-playlist"]

    if os.path.exists(DENO_EXE):
        cmd += ["--js-runtimes", f"deno:{DENO_EXE}", "--remote-components", "ejs:github"]

    if fmt == "mp3":
        cmd += ["-f", "bestaudio/best", "-x", "--audio-format", "mp3", "--audio-quality", "0"]
    else:
        cmd += ["-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "--merge-output-format", "mp4"]

    safe_title = re.sub(r'[<>:"/\\|?*]', '_', video["title"])[:80]
    cmd += ["-o", os.path.join(dl_dir, f"{idx} - {safe_title}.%(ext)s")]
    cmd += ["--newline", video["url"]]

    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        )
        video["process"] = proc

        while True:
            # Stopped?
            if video["status"] == "stopped":
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except:
                    proc.kill()
                push_event(session, {"type": "update", "video": video_state(video)})
                return

            # Paused?
            while video.get("paused") and video["status"] != "stopped":
                time.sleep(0.3)

            if video["status"] == "stopped":
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except:
                    proc.kill()
                push_event(session, {"type": "update", "video": video_state(video)})
                return

            line = proc.stdout.readline()
            if not line and proc.poll() is not None:
                break

            line = line.strip()
            if not line:
                continue

            if "[download]" in line and "%" in line:
                match = re.search(r"(\d+\.?\d*)%", line)
                if match:
                    video["progress"] = float(match.group(1))
                speed_match = re.search(r"at\s+([\d.]+\w+/s)", line)
                if speed_match:
                    video["speed"] = speed_match.group(1)
                push_event(session, {"type": "update", "video": video_state(video)})

        if proc.returncode == 0:
            video["status"] = "done"
            video["progress"] = 100
            # Find downloaded file
            for f in os.listdir(dl_dir):
                if f.startswith(idx) and not f.endswith(".zip") and os.path.isfile(os.path.join(dl_dir, f)):
                    video["filename"] = f
                    break
        else:
            video["status"] = "error"

    except Exception as e:
        video["status"] = "error"
    finally:
        video["process"] = None
        push_event(session, {"type": "update", "video": video_state(video)})


if __name__ == "__main__":
    print("=" * 50)
    print("  YT Playlist Downloader - Web Version")
    print("  Open: http://localhost:5000")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
