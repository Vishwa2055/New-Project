import os
os.environ.setdefault("OMP_NUM_THREADS","3")
os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from collections import OrderedDict
import json, re, secrets, shutil, subprocess, threading, time
from analysis import Vision, Clusters, decode, measure, jpeg, rank, FORMATS

ROOT = Path(__file__).resolve().parent
LOCK = threading.RLock()
WEIGHTS = [50,50,50,50]
KEY = secrets.token_urlsafe(32)


def folder(value):
    value = value.strip().strip('"')
    if re.match(r"^[A-Za-z]:[\\/]", value):
        value = "/mnt/"+value[0].lower()+value[2:].replace("\\","/")
    p = Path(value)
    if not p.is_absolute() or not p.is_dir():
        raise ValueError("Enter an existing absolute folder path.")
    return p.resolve()


def picker():
    script = """Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$d = New-Object System.Windows.Forms.FolderBrowserDialog
$d.Description = "Choose a local folder"
if ($d.ShowDialog() -eq 'OK') {Write-Output $d.SelectedPath}"""
    return subprocess.check_output(["powershell.exe","-NoProfile","-STA","-Command",script],
                                   encoding="utf-8").strip().lstrip("\ufeff")


# The worker publishes one row at a time. Keep full-resolution pixels
# out of the catalog and decode the selected preview on demand.
class Batch:
    def __init__(self, path=None):
        self.path = path
        self.rows, self.files, self.thumbs, self.vectors = [], [], {}, {}
        self.busy = bool(path)
        self.status = "Scanning…" if path else "No folder open"
        self.weights = WEIGHTS.copy()
        self.version = secrets.token_hex(8)
        self.stop = False
        self.previews = OrderedDict()
        self.preview_lock = threading.Lock()

    def checked_id(self, index):
        if type(index) is not int or not 0 <= index < len(self.rows):
            raise ValueError("Invalid photo selection.")
        if "cues" not in self.rows[index]:
            raise ValueError("Photo is unreadable.")
        return index

    def preview(self, index):
        # Serialize large decodes and retain only eight compressed previews.
        with self.preview_lock:
            path = self.files[self.checked_id(index)]
            if path.is_symlink() or not path.is_file():
                raise ValueError("Source unavailable.")
            stat = path.stat()
            key = (index, stat.st_ino, stat.st_size, stat.st_mtime_ns)
            if key not in self.previews:
                self.previews[key] = jpeg(decode(path)[0], 2000)
                if len(self.previews) > 8:
                    self.previews.popitem(last=False)
            self.previews.move_to_end(key)
            return self.previews[key]

    def scan(self):
        try:
            self.files = sorted((p for p in self.path.iterdir() if not p.is_symlink()
                                 and p.suffix.lower() in FORMATS and p.is_file()),
                                key=lambda p:p.name.casefold())
            clusters = Clusters(len(self.files))
            self.status = "Analyzing"
            last = time.monotonic()
            for i,p in enumerate(self.files):
                if self.stop:
                    break
                row = dict(id=i,name=p.name,decision="Undecided",bucket="Unreadable",score=-999)
                try:
                    im, size = decode(p)
                    cues, clipped = measure(im)
                    vec = vision.embed(im)
                    group = clusters.assign(im,vec,i)
                    self.thumbs[i] = jpeg(im,320)
                    self.vectors[i] = vec
                    row.update(size=size,cues=cues,clipped=clipped,group=group)
                except Exception as exc:
                    row["error"] = type(exc).__name__ + " · Cannot decode this file. It may be damaged or unsupported."
                with LOCK:
                    if "cues" in row:
                        row["bucket"]="Review"
                        row["score"]=sum(row["cues"])//3
                        row.update(tech=row["score"],delta=0,favorite=False)
                    self.rows.append(row)
                    if not i or time.monotonic()-last > 1:
                        rank(self.rows,self.vectors,self.weights)
                        last = time.monotonic()
            self.status = "Stopped" if self.stop else "Ready" if self.files else "No supported photos"
        except Exception as exc:
            self.status = "Scan failed · " + str(exc)
        finally:
            with LOCK:
                self.busy = False
                rank(self.rows,self.vectors,self.weights)

    def export(self, dest):
        """Exclusive creation protects existing files, including other exports."""
        if self.path == dest or self.path in dest.parents or dest in self.path.parents:
            raise ValueError("Choose a destination outside the source folder.")
        picks = [self.files[r["id"]] for r in self.rows if r["decision"] == "Picks"]
        copied = 0
        skipped = []
        for src in picks:
            try:
                if src.is_symlink() or not src.is_file() or (dest/src.name).is_symlink():
                    raise ValueError()
                with src.open("rb") as inp, (dest/src.name).open("xb") as out:
                    shutil.copyfileobj(inp,out)
                copied += 1
            except (OSError,ValueError):
                skipped.append(src.name)
        return f"Copied {copied} of {len(picks)} picks." + (
            " Existing names or copy errors (check for incomplete copies): "+", ".join(skipped) if skipped else "")


batch = Batch()


def action(data):
    global batch
    cmd = data["cmd"]
    if cmd == "browse":
        return dict(path=picker())
    with LOCK:
        b = batch
        if cmd == "open":
            if b.busy:
                raise ValueError("Stop analysis first.")
            batch = b = Batch(folder(data["path"]))
            threading.Thread(target=b.scan,daemon=True).start()
        elif cmd != "state" and data.get("version") != b.version:
            raise ValueError("Folder changed. Refresh the page.")
        if cmd == "stop":
            b.stop = True
        if cmd == "vote":
            r = b.rows[b.checked_id(data["id"])]
            if data["vote"] in ("Picks","Passed","Undecided") and "cues" in r:
                r["decision"] = data["vote"]
        if cmd == "weights":
            w = data["weights"]
            if len(w)!=4 or not all(type(x) is int and 0<=x<=100 for x in w) or not sum(w[:3]):
                raise ValueError("Keep at least one technical weight above zero.")
            b.weights = w
        if cmd in ("vote","weights"):
            rank(b.rows,b.vectors,b.weights)
        if cmd == "export":
            return dict(message=b.export(folder(data["path"])))
        return dict(version=b.version, rows=[r.copy() for r in b.rows], weights=b.weights,
                    status=b.status, busy=b.busy, total=len(b.files),
                    folder=b.path.name if b.path else "", device=vision.device)


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def send(self,body,mime="application/json",code=200):
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        return self.headers.get("Host")==host and self.headers.get("Origin",origin)==origin and self.client_address[0] in ("127.0.0.1", "::1")

    def do_GET(self):
        assets = {"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript"),
                  "/style.css":("style.css","text/css"),
                  "/Framepick.svg":("Framepick.svg","image/svg+xml"),
                  "/favicon.ico":("Framepick.ico","image/x-icon")}
        if self.allowed() and self.path in assets:
            name,mime = assets[self.path]
            return self.send((ROOT/name).read_bytes(),mime)
        self.send(b"",code=404)

    def do_POST(self):
        if not self.allowed() or not secrets.compare_digest(self.headers.get("X-Session","").encode(),KEY.encode()):
            return self.send(b"",code=403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 16384:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(length))
            if data["cmd"] in ("thumb","preview"):
                b = batch
                if data["version"] != b.version:
                    raise ValueError("Folder changed")
                i = b.checked_id(data["id"])
                result = b.thumbs[i] if data["cmd"]=="thumb" else b.preview(i)
                return self.send(result,"image/jpeg")
            self.send(json.dumps(action(data)).encode())
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception as exc:
            self.send(json.dumps(dict(error=str(exc))).encode(),code=400)


if __name__=="__main__":
    vision = Vision()
    server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    host = "127.0.0.1:"+str(server.server_port)
    origin = "http://"+host
    url = origin+"/#"+KEY
    print("Framepick",vision.device,url,flush=True)
    if not os.getenv("NO_BROWSER"):
        try:
            subprocess.run(["explorer.exe",url])
        except OSError:
            pass
    if os.getenv("FRAMEPICK_DESKTOP"):
        # The Windows launcher owns the pipe for the lifetime of its window.
        def watch_launcher():
            import sys
            sys.stdin.buffer.read(1)
            server.shutdown()
        threading.Thread(target=watch_launcher, daemon=True).start()
    server.serve_forever()

