from pathlib import Path
from io import BytesIO
import os
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
import rawpy

FORMATS = ".nef .nrw .jpg .jpeg .tif .tiff .webp .png .bmp .avif".split()
MODEL = Path(__file__).with_name("mobile.onnx")


class Vision:
    def __init__(self):
        providers = ["CPUExecutionProvider"]
        if "CUDAExecutionProvider" in ort.get_available_providers() and not os.getenv("CPU_ONLY"):
            try:
                ort.preload_dlls(directory="")
                providers.insert(0, "CUDAExecutionProvider")
            except Exception as exc:
                print("GPU unavailable", exc)
        try:
            self.session = ort.InferenceSession(str(MODEL), providers=providers)
        except Exception:
            self.session = ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])
        self.device = self.session.get_providers()[0].split("Execution")[0]

    def embed(self, image):
        crop = ImageOps.fit(image, (224, 224))
        x = np.asarray(crop, dtype=np.float32) / 255
        x = (x - [.485, .456, .406]) / [.229, .224, .225]
        feed = {self.session.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype("f")}
        try:
            y = self.session.run(None, feed)[0].flatten()
        except Exception:
            self.session.set_providers(["CPUExecutionProvider"])
            self.device = "CPU"
            y = self.session.run(None, feed)[0].flatten()
        y -= y.mean()
        return y / max(np.linalg.norm(y), 1e-8)


def decode(path):
    if path.suffix.lower() in (".nef", ".nrw"):
        # Buffer each NEF to avoid thousands of tiny cross-WSL reads on SD cards.
        with rawpy.imread(BytesIO(path.read_bytes())) as raw:
            return Image.fromarray(raw.postprocess(half_size=True, use_camera_wb=True,
                                                   no_auto_bright=True)), "RAW · half size"
    with Image.open(path) as src:
        size = "%d × %d" % src.size
        src.draft("RGB", (1600, 1000))
        return ImageOps.exif_transpose(src).convert("RGB"), size


def jpeg(image, size):
    image.thumbnail((size, size))
    buf = BytesIO()
    image.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def measure(image):
    gray = image.convert("L")
    gray.thumbnail((960, 960))
    a = np.asarray(gray, dtype="f")
    if min(a.shape) < 5:
        raise ValueError("Too small")
    # Estimate noise on the least textured quarter of 16px tiles.
    residual = abs(4*a[1:-1,1:-1] - a[:-2,1:-1] - a[2:,1:-1]
                   - a[1:-1,2:] - a[1:-1,:-2])
    h, w = (n//16 for n in residual.shape)
    tiles = residual[:16*h,:16*w].reshape(h,16,w,16).mean((1,3)) if h*w else residual
    grain = np.percentile(tiles, 25)/3.57
    edge = np.percentile(abs(np.diff(a, axis=1)), 99.7) + np.percentile(abs(np.diff(a, axis=0)), 99.7)
    detail = (edge - 10*grain)/115
    clipped = np.mean((a < 6) | (a > 249))
    exposure = 1 - clipped*2 - max(0, abs(a.mean()-127)-65)/80
    cues = np.clip([detail, exposure, 1-grain/10], 0, 1)
    return (cues*100).round().astype(int).tolist(), round(float(clipped)*100, 1)


class Clusters:
    def __init__(self, total):
        self.centers = np.empty((total, 64), "f")
        self.groups = []

    def assign(self, image, vector, index):
        tiny = np.asarray(image.convert("L").resize((8,8)), "f").flatten()/255
        # Check nearest layouts against the semantic model to avoid chaining.
        distances = ((self.centers[:len(self.groups)]-tiny)**2).mean(1)
        for j in np.flatnonzero(distances < .012):
            leader, feature = self.groups[j]
            if feature @ vector > .86:
                return leader
        self.centers[len(self.groups)] = tiny
        self.groups.append((index, vector))
        return index


def rank(rows, vectors, weights):
    valid = [r for r in rows if "cues" in r]
    if not valid:
        return
    # Two class centroids, or one-sided affinity when only one class exists.
    centers = {}
    for label in ("Picks", "Passed"):
        examples = [vectors[r["id"]] for r in valid if r["decision"] == label]
        if examples:
            centers[label] = np.mean(examples, axis=0)
    best = {}
    for r in valid:
        v = vectors[r["id"]]
        affinity = sum(sign * float(v @ centers[k]) for k, sign in
                       (("Picks",1), ("Passed",-1)) if k in centers)
        tech = np.dot(r["cues"], weights[:3])/max(1,sum(weights[:3]))
        delta = round(affinity*weights[3]*.3)
        r.update(tech=round(float(tech)), delta=delta, score=round(float(tech))+delta)
        g = r["group"]
        if g not in best or best[g]["score"] < r["score"]:
            best[g] = r
    for r in valid:
        r["favorite"] = best[r["group"]] is r
        r["bucket"] = ("Weaker" if r["score"] < 48 else "Recommended"
                       if r["favorite"] and r["score"] >= 70 else "Review")

