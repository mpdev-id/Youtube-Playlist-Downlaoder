"""
YT Downloader - Web Version (Zero Storage + Admin Dashboard)
Run: python web_downloader.py → http://localhost:5000
Admin: http://localhost:5000/dzakiaira  (default: admin / admin123)
"""

from flask import Flask, render_template, request, jsonify, Response, session, redirect, url_for
import threading
import subprocess
import sys
import os
import re
import json
import time
import uuid
import queue
import hashlib
from datetime import datetime, timedelta
from functools import wraps
from collections import defaultdict

try:
    import yt_dlp
except ImportError:
    os.system("pip install yt-dlp")
    import yt_dlp

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = os.urandom(24)
app.config['TEMPLATES_AUTO_RELOAD'] = True  # always serve fresh templates

DENO_EXE = os.path.join(os.path.expanduser("~"), ".deno", "bin", "deno.exe")
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(DATA_DIR, exist_ok=True)

ANALYTICS_FILE = os.path.join(DATA_DIR, "analytics.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

# ── Default settings ────────────────────────────────────
DEFAULT_SETTINGS = {
    "admin": {
        "username": "admin",
        "password_hash": hashlib.sha256("admin123".encode()).hexdigest(),
    },
    "seo": {
        "site_title": "YT Downloader - Free YouTube Video & Playlist Downloader",
        "meta_description": "Download YouTube videos and playlists for free. Supports MP4 HD and MP3 audio. No signup required.",
        "meta_keywords": "youtube downloader, download youtube, playlist downloader, mp3 youtube, free video downloader",
        "og_title": "YT Downloader - Free YouTube Downloader",
        "og_description": "Download YouTube videos and playlists instantly. MP4 HD or MP3.",
        "og_image": "",
        "robots": "index, follow",
        "canonical_url": "",
        "google_analytics_id": "",
        "google_tag_id": "",
    },
    "ads": {
        "enabled": True,
        "left_ad_html": "",
        "right_ad_html": "",
        "bottom_ad_html": "",
        "top_ad_html": "",
        "adsense_publisher_id": "",
    }
}

# ── Analytics store ─────────────────────────────────────
analytics_lock = threading.Lock()

def load_settings():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE) as f:
                data = json.load(f)
            # Merge with defaults for missing keys
            for k, v in DEFAULT_SETTINGS.items():
                if k not in data:
                    data[k] = v
                elif isinstance(v, dict):
                    for kk, vv in v.items():
                        if kk not in data[k]:
                            data[k][kk] = vv
            return data
        except:
            pass
    return dict(DEFAULT_SETTINGS)

def save_settings(data):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(data, f, indent=2)

def load_analytics():
    if os.path.exists(ANALYTICS_FILE):
        try:
            with open(ANALYTICS_FILE) as f:
                return json.load(f)
        except:
            pass
    return {"daily": {}, "totals": {"visits": 0, "fetches": 0, "downloads": 0, "unique_ips": []}}

def save_analytics(data):
    with open(ANALYTICS_FILE, "w") as f:
        json.dump(data, f, indent=2)

def track(event, ip=None):
    """Track an analytics event"""
    with analytics_lock:
        data = load_analytics()
        today = datetime.now().strftime("%Y-%m-%d")
        if today not in data["daily"]:
            data["daily"][today] = {"visits": 0, "fetches": 0, "downloads": 0, "unique_ips": []}

        if event == "visit":
            data["daily"][today]["visits"] += 1
            data["totals"]["visits"] += 1
            if ip and ip not in data["daily"][today]["unique_ips"]:
                data["daily"][today]["unique_ips"].append(ip)
            if ip and ip not in data["totals"]["unique_ips"]:
                data["totals"]["unique_ips"].append(ip)
        elif event == "fetch":
            data["daily"][today]["fetches"] += 1
            data["totals"]["fetches"] += 1
        elif event == "download":
            data["daily"][today]["downloads"] += 1
            data["totals"]["downloads"] += 1

        save_analytics(data)

# ── Session store ────────────────────────────────────────
sessions = {}

def get_dl_session(sid):
    if sid not in sessions:
        sessions[sid] = {
            "id": sid,
            "videos": [],
            "format": "mp4",
            "created_at": time.time(),
        }
    return sessions[sid]

def video_state(v):
    return {"id": v["id"], "title": v["title"], "url": v["url"], "index": v["index"]}

# Cleanup
def cleanup():
    while True:
        time.sleep(600)
        now = time.time()
        to_del = [s for s, d in sessions.items() if (now - d["created_at"]) > 7200]
        for sid in to_del:
            del sessions[sid]

threading.Thread(target=cleanup, daemon=True).start()

# ── Admin auth ───────────────────────────────────────────
def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated

# ── Client Routes ────────────────────────────────────────
@app.route("/")
def index():
    track("visit", request.remote_addr)
    settings = load_settings()
    return render_template("index.html", seo=settings["seo"], ads=settings["ads"])

@app.route("/api/session", methods=["POST"])
def create_session():
    sid = str(uuid.uuid4())[:12]
    get_dl_session(sid)
    return jsonify({"session_id": sid})

@app.route("/api/fetch", methods=["POST"])
def fetch_playlist():
    track("fetch", request.remote_addr)
    data = request.json
    sid = data.get("session_id", "")
    url = data.get("url", "").strip()
    fmt = data.get("format", "mp4")

    if not url:
        return jsonify({"error": "URL required"}), 400

    dl_session = get_dl_session(sid)
    dl_session["format"] = fmt
    dl_session["videos"] = []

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
            videos = [{"id": info.get("id", "0"), "title": info.get("title", "Video"),
                       "url": url, "index": 0}]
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
                videos.append({"id": vid_id, "title": e.get("title") or f"Video {i+1}",
                                "url": e.get("webpage_url") or f"https://www.youtube.com/watch?v={vid_id}",
                                "index": i})

        dl_session["videos"] = videos
        return jsonify({"playlist_title": playlist_title, "count": len(videos),
                        "videos": [video_state(v) for v in videos]})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/stream/<sid>/<video_id>")
def stream_video(sid, video_id):
    track("download", request.remote_addr)
    dl_session = get_dl_session(sid)
    fmt = request.args.get("fmt", dl_session.get("format", "mp4"))
    video = next((v for v in dl_session["videos"] if v["id"] == video_id), None)
    if not video:
        return jsonify({"error": "Video not found"}), 404

    video_url = video["url"]
    safe_title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', video["title"])[:80]

    ydlp_base = [sys.executable, "-m", "yt_dlp", "--no-playlist"]
    if os.path.exists(DENO_EXE):
        ydlp_base += ["--js-runtimes", f"deno:{DENO_EXE}", "--remote-components", "ejs:github"]

    if fmt == "mp3":
        cmd = ydlp_base + ["-f", "bestaudio/best", "-o", "-", "--quiet", video_url]
        ffcmd = ["ffmpeg", "-i", "pipe:0", "-vn", "-acodec", "libmp3lame",
                 "-q:a", "0", "-f", "mp3", "pipe:1"]
        content_type, filename = "audio/mpeg", f"{safe_title}.mp3"
        def generate():
            p1 = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            p2 = subprocess.Popen(ffcmd, stdin=p1.stdout, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            p1.stdout.close()
            try:
                while chunk := p2.stdout.read(65536):
                    yield chunk
            finally:
                p1.terminate(); p2.terminate()
    else:
        # Try pre-muxed first
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_playlist": True, "simulate": True,
                                    "format": "best[ext=mp4]"}) as ydl:
                ydl.extract_info(video_url, download=False)
            has_premuxed = True
        except:
            has_premuxed = False

        content_type, filename = "video/mp4", f"{safe_title}.mp4"
        if has_premuxed:
            cmd = ydlp_base + ["-f", "best[ext=mp4]/best", "-o", "-", "--quiet", video_url]
            def generate():
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                try:
                    while chunk := p.stdout.read(65536):
                        yield chunk
                finally:
                    p.terminate()
        else:
            cmd = ydlp_base + ["-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio",
                                "-o", "-", "--quiet", video_url]
            ffcmd = ["ffmpeg", "-i", "pipe:0", "-c:v", "copy", "-c:a", "aac", "-f", "mp4",
                     "-movflags", "frag_keyframe+empty_moov+faststart", "pipe:1"]
            def generate():
                p1 = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                p2 = subprocess.Popen(ffcmd, stdin=p1.stdout, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL,
                                      creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                p1.stdout.close()
                try:
                    while chunk := p2.stdout.read(65536):
                        yield chunk
                finally:
                    p1.terminate(); p2.terminate()

    return Response(generate(), mimetype=content_type, headers={
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Accel-Buffering": "no", "Cache-Control": "no-cache"})

# ── Admin Routes ─────────────────────────────────────────
@app.route("/dzakiaira/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        settings = load_settings()
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        pw_hash = hashlib.sha256(password.encode()).hexdigest()
        if username == settings["admin"]["username"] and pw_hash == settings["admin"]["password_hash"]:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        error = "Username atau password salah"
    return render_template("admin_login.html", error=error)

@app.route("/dzakiaira/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin_login"))

@app.route("/dzakiaira")
@app.route("/dzakiaira/dashboard")
@admin_required
def admin_dashboard():
    analytics = load_analytics()
    # Build last 14 days chart data
    chart_labels, chart_visits, chart_fetches, chart_downloads = [], [], [], []
    for i in range(13, -1, -1):
        day = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        d = analytics["daily"].get(day, {})
        chart_labels.append((datetime.now() - timedelta(days=i)).strftime("%d %b"))
        chart_visits.append(d.get("visits", 0))
        chart_fetches.append(d.get("fetches", 0))
        chart_downloads.append(d.get("downloads", 0))

    totals = analytics["totals"]
    today_key = datetime.now().strftime("%Y-%m-%d")
    today = analytics["daily"].get(today_key, {})

    return render_template("admin_dashboard.html",
        totals=totals,
        today=today,
        chart_labels=json.dumps(chart_labels),
        chart_visits=json.dumps(chart_visits),
        chart_fetches=json.dumps(chart_fetches),
        chart_downloads=json.dumps(chart_downloads),
    )

@app.route("/dzakiaira/seo", methods=["GET", "POST"])
@admin_required
def admin_seo():
    settings = load_settings()
    msg = None
    if request.method == "POST":
        for key in settings["seo"]:
            settings["seo"][key] = request.form.get(key, settings["seo"][key])
        save_settings(settings)
        msg = "✅ SEO settings saved"
    return render_template("admin_seo.html", seo=settings["seo"], msg=msg)

@app.route("/dzakiaira/ads", methods=["GET", "POST"])
@admin_required
def admin_ads():
    settings = load_settings()
    msg = None
    if request.method == "POST":
        settings["ads"]["enabled"] = "enabled" in request.form
        for key in ["left_ad_html", "right_ad_html", "bottom_ad_html", "top_ad_html", "adsense_publisher_id"]:
            settings["ads"][key] = request.form.get(key, "")
        save_settings(settings)
        msg = "✅ Ad settings saved"
    return render_template("admin_ads.html", ads=settings["ads"], msg=msg)

@app.route("/dzakiaira/settings", methods=["GET", "POST"])
@admin_required
def admin_settings():
    settings = load_settings()
    msg = None
    if request.method == "POST":
        new_user = request.form.get("username", "").strip()
        new_pw = request.form.get("password", "").strip()
        if new_user:
            settings["admin"]["username"] = new_user
        if new_pw:
            settings["admin"]["password_hash"] = hashlib.sha256(new_pw.encode()).hexdigest()
        save_settings(settings)
        msg = "✅ Settings saved"
    return render_template("admin_settings.html", settings=settings, msg=msg)

@app.route("/dzakiaira/api/analytics")
@admin_required
def api_analytics():
    return jsonify(load_analytics())

if __name__ == "__main__":
    # Init default settings if not exists
    if not os.path.exists(SETTINGS_FILE):
        save_settings(DEFAULT_SETTINGS)
    print("=" * 55)
    print("  YT Downloader")
    print("  Client: http://localhost:5000")
    print("  Admin:  http://localhost:5000/dzakiaira")
    print("  Login:  admin / admin123")
    print("=" * 55)
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)

