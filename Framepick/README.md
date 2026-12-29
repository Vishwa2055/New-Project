# Framepick

A local photo sorter for sports, landscapes and trips. The Windows launcher starts a Python process in Ubuntu WSL and opens a browser workspace on this computer.

## Windows desktop app

Use the Framepick shortcut from the desktop or Start menu on the configured PC. The local package includes Framepick.exe. Keep it with the other program files. The first launch may take a little while as WSL loads the model. Export your picks before closing the window. Closing the window stops the local engine for that session.

The Windows launcher uses Microsoft Edge in app mode with a separate profile under %LOCALAPPDATA%/Framepick/Window. Edge may retain ordinary profile data such as history. Photo responses use no-store. The desktop window requires Ubuntu in WSL and the same Python environment and model described below. To compile from source on Windows with .NET Framework 4.x, run build-desktop.cmd after closing Framepick. The local package includes an optional custom icon. The GitHub source builds with the default icon when Framepick.ico is absent.

## Browser launcher

Double-click **Framepick.cmd**. Leave the terminal running. If the browser doesn't open, copy the entire link printed by the terminal into a local browser. The temporary link is private. It changes at startup and disappears from the address bar when loaded. To refresh, use the terminal link again. End the server with Ctrl+C.

The installed copy uses the environment in the adjacent work directory. Keep those directories together. The portable source archive and GitHub checkout need a new environment as described below.

1. Click **Open folder**. Use Browse or paste a path such as `D:\Photos\Sports` or `/mnt/d/Photos/Sports`. Windows C: maps to /mnt/c. Select a local folder whose files are already on disk. Avoid network drives and cloud-synced destinations for private work.
2. Wait for Ready. One folder is scanned at a time, skipping subfolders and symbolic links. Supported extensions include NEF, NRW, JPEG, PNG, WebP, TIFF, BMP and AVIF. Decoder support varies. Unreadable files stay listed. Stop finishes the current image and leaves a partial review. Reopen to scan again.
3. Start with **Recommended**. Arrow keys move between shots. Click the enlarge icon to see a bigger preview. Escape closes it. Use C or a similar thumbnail for comparison. Pick and Pass apply to the left photo. Choose Review right photo to switch. The strip shows up to 30 neighbors including the favorite. All shots remain in the main grid.
4. Press **P** to pick or **X** to pass. Repeat to undo. Start with several examples of each. Reduce Learn from decisions to zero for technical ranking alone. The other sliders change relative weights. Reset restores equal weights without clearing votes.
5. Review **Picks**, then choose **Export picks** and a separate existing destination outside the source folder. Only explicit picks are copied, byte for byte, including original metadata. Existing names are skipped. Check any reported failures for partial files. Leave originals in place during review.
6. Export before changing folders or shutting down. There is no saved catalog. Opening another folder clears choices, weights and learned preferences. Closing just the browser leaves the local server running.

## Fresh setup in WSL

Tested with Ubuntu 24.04, Python 3.12 and x86-64. Run in the Framepick directory. These one-time installation commands need internet access and your approval. Use a Python installation with venv and pip, or use uv as described below. No login or API key is needed.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

For a compatible NVIDIA GPU with a Windows WSL driver and CUDA 12 support, use requirements-gpu.txt **instead** of requirements.txt in a fresh environment. It includes the larger NVIDIA libraries. Do not mix both ONNX Runtime packages. If venv lacks pip and uv is available, use these commands instead.

```bash
python3 -m venv --without-pip .venv
uv pip install --python .venv/bin/python -r requirements-gpu.txt
```

For a GitHub checkout only, download the model once if mobile.onnx is absent. The local package already includes it.

```bash
test -f mobile.onnx || curl -fL https://media.githubusercontent.com/media/onnx/models/main/validated/vision/classification/mobilenet/model/mobilenetv2-12.onnx -o mobile.onnx
bash run.sh
```

The launcher checks SHA-256 before startup. It prefers .venv, then the installed sibling environments. Use only trusted directories. On Windows with Ubuntu WSL you can also use Framepick.cmd. For a different distro run bash run.sh inside it. Set `CPU_ONLY=1 bash run.sh` to disable CUDA. The header shows the selected provider. A WSL display-device discovery warning occurred during testing even with successful CUDA inference.

## How it works

- **analysis.py** handles decoding, measurements, model inference, grouping and ranking. Pillow rotates common images using EXIF. rawpy uses LibRaw to develop a half-size RGB image with camera white balance. The large preview is capped at 2,000 pixels on its longest side. RAW brightness and color can differ from a camera JPEG. Some Nikon compression modes may fail.
- **Technical estimate** averages three equally weighted cues initially. On a grayscale image up to 960 pixels, the strongest edge gradients estimate detail. Near-black and near-white pixels plus extreme average brightness lower exposure scores. A high-pass filter in smoother patches estimates grain. The low-noise meter rises for cleaner images. These measures can misread snow, silhouettes, panning, intentional softness, texture or a sharp background behind an out-of-focus player.
- **Similarity** compares an 8 by 8 brightness layout and a normalized 1,000-value MobileNetV2 output from a center crop. A layout mean squared difference under 0.012 and cosine similarity above 0.86 to a group leader suggest related images. This can merge different scenes or split bursts. The star marks the highest estimated score within the group.
- **Taste** uses a local centroid classifier. It computes the mean feature vector for picks and passes separately. Similarity to picks minus similarity to passes times 0.3 times the learning slider gives a signed adjustment. Only available classes contribute. A vote also influences its own image. This estimates scene resemblance. It cannot reliably recognize an important goal, a good expression or personal meaning. Points can exceed 100 and are not probabilities.
- **Groups** use adjustable rankings and fixed starting thresholds. Under 48 points goes to Weaker. A group favorite with at least 70 goes to Recommended. Other readable photos go to Review. Decisions are independent and always control export.
- **app.py** serves static local assets and a session-protected loopback API. A background thread scans sequentially. Thumbnails, vectors and decisions use RAM. Large previews are decoded on request. **app.js** polls progress, sorts, filters and pages 60 images at a time. **index.html** and **style.css** define the workspace. Very large folders use more memory and comparisons can grow quadratically. Split large shoots into smaller folders if needed.
- No analytics, remote scripts, photo uploads, persistent credentials or automatic model downloads. The local server uses a temporary process key. Use a trusted browser without third-party extensions that read pages. The program does not modify or move originals.

## Models and dependencies

[ONNX Model Zoo MobileNetV2 opset 12](https://github.com/onnx/models/blob/main/validated/vision/classification/mobilenet/README.md) is an ImageNet classifier under Apache License 2.0. The included unmodified weights were renamed mobile.onnx. See MODEL-LICENSE.txt. The classifier was chosen for small size and CPU support. The centroid method has no additional pretrained weights. The quality measurements are hand-written heuristics.

ONNX Runtime uses MIT, NumPy uses BSD, Pillow uses the HPND license, rawpy uses MIT with LibRaw under LGPL or CDDL. NVIDIA runtime components have separate vendor terms. The CPU path requires no NVIDIA software.

## Synthetic checks

Run `.venv/bin/python -B test_local.py` after setup. For the installed workspace use `../work/env/bin/python -B test_local.py` or `../work/gpu/bin/python -B test_local.py`. The test generates artificial scenes, blurred copies, noise, a dark file and an invalid NEF in a temporary directory. It checks empty folders, decoding errors, sharpness, grain, grouping, vote effects, copy collisions and unchanged source hashes. No valid camera NEF or real photographs were used. Real-world ranking accuracy and camera compatibility remain unverified.
