#!/usr/bin/env python3
"""SignBridge Emergency Card — server proxy for Sign-Speak IRIS 5.

The Secret API key stays server-side (env SIGN_SPEAK_API_KEY), never in the page.
Verified 2026-12-29: base https://api.sign-speak.com/v1, Bearer auth,
POST /v1/files (purpose=input, then file) -> POST /v1/sign/translations {input:{file_id},model,language}
async, poll GET /v1/sign/translations/{id}. Docs: https://docs.sign-speak.com/
Verified live 2026-12-29: POST /v1/files needs multipart part purpose=input
BEFORE the file part (else 400); create job input is exactly {"file_id": id}
(no type field, else 400).
"""
import json, os, time, urllib.request, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

API = "https://api.sign-speak.com/v1"
KEY = os.environ.get("SIGN_SPEAK_API_KEY", "")
FIELD = os.environ.get("SIGN_SPEAK_UPLOAD_FIELD", "file")
ROOT = Path(__file__).parent

def call(method, path, body=None, ctype="application/json"):
    req = urllib.request.Request(API + path, method=method, data=body)
    req.add_header("Authorization", "Bearer " + KEY)
    if body: req.add_header("Content-Type", ctype)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read() or b"{}")

def translate(filename, data, mime):
    boundary = "----signbridge" + uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\ninput\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{FIELD}\"; "
            f"filename=\"{filename}\"\r\nContent-Type: {mime}\r\n\r\n").encode() \
        + data + f"\r\n--{boundary}--\r\n".encode()
    up = call("POST", "/files", body, f"multipart/form-data; boundary={boundary}")
    file_id = up.get("id") or up.get("file_id") or (up.get("file") or {}).get("id")
    if not file_id: raise RuntimeError(f"upload returned no file id: {list(up)[:8]}")
    for _ in range(30):  # file must finish processing before a job can use it (409 file_not_ready)
        f = call("GET", f"/files/{file_id}")
        if f.get("status") in ("ready", "completed", "succeeded", "done"): break
        if f.get("status") in ("failed", "error", "cancelled"): raise RuntimeError("file processing failed")
        time.sleep(2)
    job = call("POST", "/sign/translations", json.dumps({
        "input": {"file_id": file_id},
        "model": "iris.5.glance", "language": "en"}).encode())
    jid = job.get("id") or job.get("job_id")
    for _ in range(60):
        if job.get("status") in ("completed", "succeeded", "done", "failed", "error", "cancelled") or job.get("text"):
            break
        time.sleep(3)
        job = call("GET", f"/sign/translations/{jid}")
    text = job.get("text") or job.get("transcript") or ""
    if not text and job.get("segments"):
        text = " ".join(s.get("text", "") for s in job["segments"]).strip()
    return {"text": text, "raw_status": job.get("status")}

class H(BaseHTTPRequestHandler):
    def send_json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/api/health":
            return self.send_json(200, {"ok": True, "key_configured": bool(KEY)})
        p = ROOT / "index.html"
        b = p.read_bytes()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        if self.path != "/api/translate": return self.send_json(404, {"error": "not found"})
        if not KEY: return self.send_json(503, {"error": "SIGN_SPEAK_API_KEY not set on server"})
        try: length = int(self.headers.get("Content-Length", 0))
        except ValueError: return self.send_json(400, {"error": "bad content length"})
        if length <= 0 or length > 50 * 1024 * 1024:
            return self.send_json(413, {"error": "clip must be under 50 MB"})
        raw = self.rfile.read(length)
        # minimal multipart extraction: first file part
        ctype = self.headers.get("Content-Type", "")
        boundary = ctype.split("boundary=")[-1].encode()
        parts = [p for p in raw.split(b"--" + boundary) if b"filename=" in p]
        if not parts: return self.send_json(400, {"error": "no file part"})
        head, _, data = parts[0].partition(b"\r\n\r\n")
        if data.endswith(b"\r\n"): data = data[:-2]  # only the multipart delimiter CRLF
        name = head.split(b'filename="')[1].split(b'"')[0].decode(errors="ignore") or "clip.mp4"
        name = "".join(c for c in name if c.isalnum() or c in "._-")[-80:] or "clip.mp4"
        mime = "video/mp4"
        for line in head.split(b"\r\n"):
            if line.lower().startswith(b"content-type:"):
                cand = line.split(b":",1)[1].strip().decode(errors="ignore")
                if cand in ("video/mp4","video/quicktime","video/webm","video/avi","video/x-msvideo"): mime = cand
        try:
            self.send_json(200, translate(name, data, mime))
        except Exception as e:
            print("translate error:", type(e).__name__, str(e)[:200])
            self.send_json(502, {"error": "translation service error — tap a card below instead"})
    def log_message(self, *a): pass

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8791"))
    print(f"SignBridge on http://127.0.0.1:{port} key_configured={bool(KEY)}")
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
