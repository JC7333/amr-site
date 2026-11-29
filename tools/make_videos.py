"""Fabrique les deux vidéos de la démonstration à partir de la session rejouée.

Chaque scène de tools/film/scenes.json est dessinée par tools/film/film.html (servie en
local), photographiée par Playwright, puis ffmpeg met les images bout à bout. Les textes
des scènes deviennent les sous-titres français et anglais (WebVTT). Sans voix, la vidéo
se lit avec les sous-titres ; quand la voix d'Audric existera, la durée de chaque scène
suivra sa prise (à faire alors : --voix).

    python tools/make_videos.py

Demande Playwright (Chromium) et ffmpeg. Le site lui-même n'en dépend pas : les
fichiers produits sont dans assets/video/, et python tools/build.py les affiche s'ils
existent.
"""

import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "video"
SCENES = json.loads((ROOT / "tools" / "film" / "scenes.json").read_text(encoding="utf-8"))["videos"]
CARTON = {"fr": "Session réelle, enregistrée puis rejouée. L'hôpital, le médecin et le dossier patient sont inventés.",
          "en": "Real session, recorded and then replayed. The hospital, the physician and the patient record are invented."}
READ = 14.0  # caractères lus par seconde, sous-titres seuls
POSTER = {"video-a-quoi-ca-sert": 0, "video-installation": 2}  # scène montrée avant la lecture


def duration(scene):
    text = scene.get("fr") or CARTON["fr"]
    return round(max(4.5, len(text) / READ + 1.5), 1)


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.?!])\s+", text) if s.strip()]


def stamp(t):
    h, rest = divmod(t, 3600)
    m, s = divmod(rest, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def vtt(scenes, lang):
    cues, t = [], 0.0
    for scene in scenes:
        d = duration(scene)
        parts = sentences(scene.get(lang) or CARTON[lang])
        total = sum(len(p) for p in parts)
        start = t
        for p in parts:
            length = d * len(p) / total
            cues.append(f"{stamp(start)} --> {stamp(start + length - 0.05)}\n{p}")
            start += length
        t += d
    return "WEBVTT\n\n" + "\n\n".join(cues) + "\n", t


def serve():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    proc = subprocess.Popen([sys.executable, str(ROOT / "tools" / "serve.py"), str(port)], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close(); break
        except OSError:
            time.sleep(0.1)
    return proc, f"http://127.0.0.1:{port}"


def verify_frame(browser, base, path):
    """La scène « Vérifiez-le » montre le vrai résultat du bouton, pas une imitation."""
    from PIL import Image
    page = browser.new_context(viewport={"width": 760, "height": 900}, device_scale_factor=2,
                               reduced_motion="reduce").new_page()
    page.goto(base + "/demo#verifier-session", wait_until="networkidle")
    page.click("#session-run")
    for _ in range(150):
        time.sleep(0.1)
        if page.locator("#session-outcome .step-idle").count():
            break
    assert page.locator("#session-outcome .step-ok").count() == 4, "la vérification n'est pas au vert"
    shot = path.with_suffix(".raw.png")
    page.locator("#session-check").screenshot(path=str(shot))
    page.context.close()
    img = Image.open(shot).convert("RGB")
    scale = min(1180 / img.width, 660 / img.height)
    img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    frame = Image.new("RGB", (1280, 720), (242, 246, 245))
    frame.paste(img, ((1280 - img.width) // 2, (720 - img.height) // 2))
    frame.save(path)
    shot.unlink()


def main():
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    proc, base = serve()
    work = Path(tempfile.mkdtemp(prefix="film-"))
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for name, scenes in SCENES.items():
                frames = []
                for n, scene in enumerate(scenes):
                    png = work / f"{name}-{n:02d}.png"
                    if scene["kind"] == "verify":
                        verify_frame(browser, base, png)
                    else:
                        page = browser.new_context(viewport={"width": 1280, "height": 720}).new_page()
                        page.goto(f"{base}/tools/film/film.html?video={name}&n={n}", wait_until="networkidle")
                        page.wait_for_selector("body[data-ready='1']", timeout=10000)
                        # Témoin : rien ne dépasse dans la bande du bas, réservée aux sous-titres.
                        bottom = page.locator("#scene > *").last.bounding_box()
                        assert bottom["y"] + bottom["height"] <= 530, f"{name} scène {n} : texte sous la ligne 530"
                        page.screenshot(path=str(png))
                        page.context.close()
                    frames.append((png, duration(scene)))
                listing = work / f"{name}.txt"
                listing.write_text("".join(f"file '{f}'\nduration {d}\n" for f, d in frames) + f"file '{frames[-1][0]}'\n",
                                   encoding="utf-8")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                                "-vf", "fps=25,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
                                "-crf", "26", "-movflags", "+faststart", str(OUT / f"{name}.mp4")], check=True)
                for lang in ("fr", "en"):
                    text, total = vtt(scenes, lang)
                    (OUT / f"{name}.{lang}.vtt").write_text(text, encoding="utf-8")
                from PIL import Image
                Image.open(frames[POSTER.get(name, 0)][0]).convert("RGB").save(OUT / f"{name}.jpg", quality=85)
                print(f"{name} : {len(frames)} scènes, {total:.0f} s, {(OUT / f'{name}.mp4').stat().st_size // 1024} Ko")
            browser.close()
    finally:
        proc.terminate()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
