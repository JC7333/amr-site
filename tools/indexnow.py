"""Signale aux moteurs de recherche (IndexNow : Bing, et ceux qui partagent ce protocole)
les pages de mandatia.eu qui viennent de changer. ChatGPT cherche dans l'index de Bing :
une page signalée y entre en quelques heures au lieu d'attendre le passage du robot.

    python tools/indexnow.py <commit d'avant> <commit déployé>          affiche ce qui serait envoyé
    python tools/indexnow.py <commit d'avant> <commit déployé> --send   l'envoie
    python tools/indexnow.py --selftest                                  éprouve le calcul

La clé est le fichier <clé>.txt à la racine du site (le moteur vérifie qu'il contient la
clé). Si ce fichier change dans le déploiement, toutes les pages du plan du site sont
envoyées : c'est le premier envoi. Aucune dépendance, Python 3.9+.
"""

import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://www.mandatia.eu"
HOST = "www.mandatia.eu"
KEYFILE = re.compile(r"^([0-9a-f]{32})\.txt$")


def key():
    found = [m.group(1) for p in ROOT.iterdir() if (m := KEYFILE.match(p.name))]
    if len(found) != 1:
        sys.exit(f"il faut une seule clé IndexNow à la racine, trouvé : {found}")
    k = found[0]
    if (ROOT / f"{k}.txt").read_text(encoding="utf-8").strip() != k:
        sys.exit("le fichier de clé IndexNow ne contient pas sa clé")
    return k


def url_of(name):
    """Fichier généré -> adresse publique ; None si ce n'est pas une page du site."""
    if name.startswith(("src/", "tools/", ".github/", "assets/")) or not name.endswith(".html"):
        return SITE + "/llms.txt" if name == "llms.txt" else None
    if name == "404.html":
        return None
    path = "/" + name[: -len(".html")]
    if path.endswith("/index"):
        path = path[: -len("index")]
    return SITE + path


def sitemap_urls():
    return re.findall(r"<loc>([^<]+)</loc>", (ROOT / "sitemap.xml").read_text(encoding="utf-8"))


def urls(changed, k):
    if f"{k}.txt" in changed:
        return sitemap_urls() + [SITE + "/llms.txt"]
    return sorted({u for u in (url_of(n) for n in changed) if u})


def changed_files(before, after):
    out = subprocess.run(["git", "diff", "--name-only", before, after], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


def send(urls_, k):
    body = json.dumps({"host": HOST, "key": k, "keyLocation": f"{SITE}/{k}.txt", "urlList": urls_}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status


def selftest():
    k = key()
    cases = [
        (["index.html"], [SITE + "/"]),
        (["en/index.html"], [SITE + "/en/"]),
        (["demo.html", "en/demo.html", "src/pages/fr/demo.html"], [SITE + "/demo", SITE + "/en/demo"]),
        (["assets/site.css", "tools/build.py", "404.html"], []),
        (["llms.txt"], [SITE + "/llms.txt"]),
    ]
    failed = 0
    for changed, expected in cases:
        got = urls(changed, k)
        ok = got == sorted(expected)
        failed += not ok
        print(("vert   " if ok else "ROUGE  ") + ", ".join(changed) + " -> " + ", ".join(got))
    everything = urls([f"{k}.txt"], k)
    ok = len(everything) == len(sitemap_urls()) + 1 and all(u.startswith(SITE + "/") for u in everything)
    failed += not ok
    print(("vert   " if ok else "ROUGE  ") + f"clé changée -> les {len(everything)} adresses du plan du site et llms.txt")
    return 1 if failed else 0


def main():
    if "--selftest" in sys.argv:
        return selftest()
    before, after = sys.argv[1], sys.argv[2]
    k = key()
    todo = urls(changed_files(before, after), k)
    print(f"{len(todo)} adresse(s) :", *todo, sep="\n  ")
    if todo and "--send" in sys.argv:
        print("IndexNow :", send(todo, k))
    return 0


if __name__ == "__main__":
    sys.exit(main())
