"""Banc du kit : le vérificateur voit-il chaque défaut connu ?

    uv run ... python banc_kit.py session-....zip

Rejoue la vérification sur le zip tel quel (attendu : vert), puis sur des copies abîmées
une par une (attendu : rouge à chaque fois). Code 0 seulement si tout est comme attendu.
"""

import hashlib
import io
import json
import sys
import tempfile
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

from enregistrer import verifier


def lire(archive: Path) -> dict:
    with zipfile.ZipFile(archive) as z:
        return {n: z.read(n) for n in z.namelist()}


def ecrire(fichiers: dict, chemin: Path, refaire_manifeste: bool) -> None:
    if refaire_manifeste:
        m = json.loads(fichiers["manifeste.json"])
        m["fichiers"] = {n: hashlib.sha256(d).hexdigest() for n, d in fichiers.items() if n != "manifeste.json"}
        fichiers = {**fichiers, "manifeste.json": json.dumps(m).encode()}
    with zipfile.ZipFile(chemin, "w") as z:
        for n, d in fichiers.items():
            z.writestr(n, d)


def retouche_reponse(f: dict) -> dict:
    """Une réponse du registre retouchée à la main dans ce que l'agent a reçu (un caractère)."""
    nom = "agent/scribe-2.jsonl"
    lignes, appels, fait = [], {}, False
    for ligne in f[nom].decode("utf-8").splitlines():
        lu = json.loads(ligne)
        for bloc in (lu.get("message") or {}).get("content") or []:
            if not isinstance(bloc, dict):
                continue
            if bloc.get("type") == "tool_use":
                appels[bloc["id"]] = bloc["name"]
            if not fait and bloc.get("type") == "tool_result" and appels.get(bloc.get("tool_use_id"), "").startswith("mcp__registre__"):
                contenu = bloc["content"]
                texte = contenu if isinstance(contenu, str) else contenu[0]["text"]
                try:  # Claude Code : {"result": "<texte du registre>"} ; on retouche le texte enveloppé
                    enveloppe = json.loads(texte)
                    assert isinstance(enveloppe, dict) and set(enveloppe) == {"result"}
                    texte = json.dumps({"result": enveloppe["result"].replace(": ", ":  ", 1)})
                except (ValueError, AssertionError):
                    texte = texte.replace(": ", ":  ", 1)
                if isinstance(contenu, str):
                    bloc["content"] = texte
                else:
                    contenu[0]["text"] = texte
                fait = True
        lignes.append(json.dumps(lu, ensure_ascii=False))
    assert fait, "aucune réponse du registre à retoucher"
    return {**f, nom: ("\n".join(lignes) + "\n").encode("utf-8")}


DEFAUTS = {
    "réponse du registre retouchée, manifeste refait": (retouche_reponse, True),
    "consigne envoyée changée d'un caractère, manifeste refait": (
        lambda f: {**f, "consignes/scribe-1.md": f["consignes/scribe-1.md"].replace(b"seul", b"seuls", 1)}, True),
    "fichier changé sans refaire le manifeste": (
        lambda f: {**f, "dossier/journal-dossier.jsonl": f["dossier/journal-dossier.jsonl"] + b"\n"}, False),
    "clé privée glissée dans le paquet": (
        lambda f: {**f, "mandant/cle.pem": b"-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----\n"}, True),
    "écoute du registre retirée": (
        lambda f: {k: v for k, v in f.items() if k != "registre/journal-registre-agent.jsonl"}, True),
}


def main() -> int:
    archive = Path(sys.argv[1])
    sortie = io.StringIO()
    with redirect_stdout(sortie):
        base = verifier(archive)
    resultats = [("zip tel quel", base == 0, "vert attendu")]
    fichiers = lire(archive)
    with tempfile.TemporaryDirectory() as d:
        for nom, (abimer, refaire) in DEFAUTS.items():
            copie = Path(d) / "abime.zip"
            ecrire(abimer(dict(fichiers)), copie, refaire)
            with redirect_stdout(io.StringIO()):
                code = verifier(copie)
            resultats.append((nom, code == 1, "rouge attendu"))
    for nom, ok, attendu in resultats:
        print(f"{'OK ' if ok else 'ÉCHEC'} {nom} ({attendu})")
    bons = sum(ok for _, ok, _ in resultats)
    print(f"{bons} sur {len(resultats)}")
    return 0 if bons == len(resultats) else 1


if __name__ == "__main__":
    sys.exit(main())
