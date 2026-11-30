"""Banc de la page Démo (lot M) : vérifications nommées dans un vrai navigateur, puis défauts réintroduits.

    python tools/banc_demo.py .                       13 vérifications sur le site tel quel
    python tools/banc_demo.py . captures/             idem, et captures à 360, 390 et 1280 px
    python tools/banc_demo.py . --mutants             9 défauts, chacun dans sa copie, doivent être vus

Demande Playwright (Chromium), pour ce banc seulement ; le site n'en dépend pas.
Résultat du 29/11/2026 : 13 sur 13, puis 9 défauts sur 9 vus.
"""
import json, shutil, subprocess, sys, tempfile, time, socket
from pathlib import Path
from playwright.sync_api import sync_playwright

SITE = Path(sys.argv[1]).resolve()
# Version publiée lue dans facts.json (un chiffre, une source), jamais écrite ici.
PYPI = json.loads((Path(__file__).resolve().parent.parent / "src" / "data" / "facts.json").read_text(encoding="utf-8"))["pypi_version"]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def serve(root):
    port = free_port()
    proc = subprocess.Popen([sys.executable, str(root / "tools/serve.py"), str(port)], cwd=root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close(); break
        except OSError:
            time.sleep(0.1)
    return proc, f"http://127.0.0.1:{port}"


def checks(root, shots=None):
    proc, base = serve(root)
    res = {}
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1280, "height": 900})
            page = ctx.new_page()
            errors = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            r = page.goto(base + "/demo", wait_until="networkidle")
            res["V1 page /demo servie, 24 lignes, 5 chapitres"] = (
                r.status == 200 and page.locator(".ev").count() == 24 and page.locator(".chapter").count() == 5)
            n_case = lambda k: page.locator(f'.ev[data-case="{k}"]').count()
            def shown():
                return page.locator(".ev:visible").count()
            page.click('button[data-show="none"]'); time.sleep(0.2)
            vis_ch = [page.locator(".chapter:visible").nth(i).get_attribute("data-chapter") for i in range(page.locator(".chapter:visible").count())]
            res["V3 bouton « Pas de mandat » : ses 3 lignes seules"] = shown() == n_case("none") == 3 and vis_ch == ["none"]
            page.click('button[data-show="out"]'); time.sleep(0.2)
            res["V4 bouton « Action hors mandat » : 2 refus"] = shown() == n_case("out") == 2
            page.click('button[data-show="revoked"]'); time.sleep(0.2)
            res["V5 bouton « Mandat retiré » : 5 lignes"] = shown() == n_case("revoked") == 5
            page.click('button[data-show="all"]'); time.sleep(23)
            res["V6 « Toute la session » : 24 lignes, toutes jouées"] = (
                shown() == 24 and page.locator(".ev.pending").count() == 0 and page.locator(".chapter:visible").count() == 5)
            page.click("#session-run")
            page.wait_for_selector("#session-outcome .step-idle", timeout=15000)
            ok, no = page.locator("#session-outcome .step-ok").count(), page.locator("#session-outcome .step-no").count()
            txt = page.inner_text("#session-outcome")
            res["V7 Vérifier : empreinte, mandat, retrait, 4 jetons au vert"] = ok == 4 and no == 0 and "4 autorisations" in txt
            if shots:
                page.screenshot(path=str(shots / "demo-verifier-1280.png"), full_page=False)
            page.check("#session-tamper")
            for _ in range(150):
                time.sleep(0.1)
                if page.locator("#session-outcome .step-idle").count() == 1 and page.locator("#session-outcome .step").count() >= 5:
                    break
            time.sleep(0.3)
            ok, no = page.locator("#session-outcome .step-ok").count(), page.locator("#session-outcome .step-no").count()
            res["V8 défaut simulé : empreinte et mandat rouges, le reste vert"] = ok == 2 and no == 2
            res["V2 aucune erreur dans la console (politique de sécurité comprise)"] = not errors
            # Anglais
            page.goto(base + "/en/demo", wait_until="networkidle")
            page.click("#session-run"); page.wait_for_selector("#session-outcome .step-idle", timeout=15000)
            res["V11 page anglaise : 24 lignes, Vérifier au vert en anglais"] = (
                page.locator(".ev").count() == 24 and page.locator("#session-outcome .step-ok").count() == 4
                and "authorizations signed" in page.inner_text("#session-outcome"))
            # Accueil et Installer
            page.goto(base + "/", wait_until="networkidle")
            res["V10 accueil : rejeu en tête avec lien /demo, plus de cinq actions"] = (
                page.locator(".hero .teaser li").count() == 5 and page.locator('.hero a[href="/demo"]').count() == 1
                and page.locator(".hero .tries").count() == 0 and page.locator("#session").count() == 1)
            page.goto(base + "/installer", wait_until="networkidle")
            res["V13 Installer : les cinq actions y sont, version publiée de facts.json"] = (
                page.locator("#cinq-actions + p + .gate .try").count() == 5 and f"version {PYPI}" in page.inner_text("main"))
            # Sans JavaScript
            nojs = b.new_context(java_script_enabled=False).new_page()
            nojs.goto(base + "/demo")
            res["V9 sans JavaScript : tout est lisible, message à la place du bouton"] = (
                (nojs.locator(".ev:visible").count() == 24 and nojs.locator("#session-nojs:visible").count() == 1
                 and nojs.locator("#cases:visible").count() == 0))
            # Mouvement réduit
            still = b.new_context(reduced_motion="reduce").new_page()
            still.goto(base + "/demo", wait_until="networkidle")
            res["V12 mouvement réduit : rien de caché ni d'animé"] = still.locator(".ev.pending").count() == 0 and \
                still.locator(".ev:visible").count() == 24
            if shots:
                for w in (360, 390, 1280):
                    for path, name in (("/demo", "demo"), ("/", "accueil"), ("/installer", "installer"), ("/en/demo", "en-demo")):
                        c = b.new_context(viewport={"width": w, "height": 800}, reduced_motion="reduce").new_page()
                        c.goto(base + path, wait_until="networkidle")
                        c.screenshot(path=str(shots / f"{name}-{w}.png"), full_page=True)
                        c.context.close()
            b.close()
    finally:
        proc.terminate()
    return res


def mutate(name, fn):
    tmp = Path(tempfile.mkdtemp(prefix="mutant-"))
    dst = tmp / "site"
    shutil.copytree(SITE, dst, ignore=shutil.ignore_patterns(".git"))
    fn(dst)
    return dst


def edit(path, old, new):
    s = path.read_text(encoding="utf-8"); assert s.count(old) >= 1, (path, old[:40]); path.write_text(s.replace(old, new, 1), encoding="utf-8")


MUTANTS = [
    ("zip servi abîmé d'un octet", "V7", lambda d: (lambda z: z.write_bytes(z.read_bytes()[:200] + bytes([z.read_bytes()[200] ^ 1]) + z.read_bytes()[201:])
                                                   )(d / "assets/demo/session/session-2-2026-11-29-1822.zip")),
    ("filtre des boutons cassé (tout reste affiché)", "V3", lambda d: edit(d / "assets/replay.js", "ev.hidden = !keep;", "ev.hidden = false;")),
    ("signature toujours acceptée", "V8", lambda d: edit(d / "assets/replay.js", "return crypto.subtle.verify(", "return true || crypto.subtle.verify(")),
    ("une ligne du rejeu retirée de la page", "V1", lambda d: (lambda p: p.write_text(
        __import__("re").sub(r'<li class="ev[^"]*" id="e3".*?</li>', "", p.read_text(encoding="utf-8"), count=1, flags=__import__("re").S), encoding="utf-8"))(d / "demo.html")),
    ("script en ligne ajouté (bloqué par la politique)", "V2", lambda d: edit(d / "demo.html", "</main>", "<script>console.log(1)</script></main>")),
    ("lignes cachées sans JavaScript", "V9", lambda d: edit(d / "assets/site.css", ".ev.pending {", ".ev { display: none; }\n.ev.pending {")),
    ("jetons non lus dans le zip", "V7", lambda d: edit(d / "assets/replay.js", "tokens.push(JSON.parse(c.text).token);", "void 0;")),
    ("animation qui ignore le mouvement réduit", "V12", lambda d: edit(d / "assets/replay.js", "if (!still && !location.hash) show", "if (!location.hash) show")),
    ("cinq actions laissées sur l'accueil", "V10", lambda d: edit(d / "index.html", '<ul class="ticks teaser">', '<ul class="tries"></ul><ul class="ticks teaser">')),
]

if __name__ == "__main__":
    if "--mutants" in sys.argv:
        seen = 0
        for name, target, fn in MUTANTS:
            d = mutate(name, fn)
            r = checks(d)
            hit = [k for k, v in r.items() if not v]
            good = any(k.startswith(target + " ") for k in hit)
            seen += good
            print(("vu      " if good else "NON VU  ") + name + "  ->  rouges : " + ", ".join(k.split(" ")[0] for k in hit))
            shutil.rmtree(d.parent)
        print(f"{seen} défauts sur {len(MUTANTS)} vus")
    else:
        shots = Path(sys.argv[2]) if len(sys.argv) > 2 else None
        if shots: shots.mkdir(parents=True, exist_ok=True)
        r = checks(SITE, shots)
        for k, v in sorted(r.items(), key=lambda kv: int(kv[0].split(" ")[0][1:])):
            print(("VERT  " if v else "ROUGE ") + k)
        print(f"{sum(r.values())} sur {len(r)}")
