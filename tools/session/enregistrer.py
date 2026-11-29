"""Enregistre la session de démonstration d'AMR (lot M), puis l'emballe dans un zip.

    uv run --no-project --python 3.12 --with mandatia==0.1.3 python enregistrer.py --commit SHA
    uv run ... python enregistrer.py --verifier session-....zip

Ce que fait l'enregistrement, sans personne devant l'écran :
  1. installation : un agent Claude Code reçoit consigne-installation.md dans un dossier
     vide et installe le registre seul ; une seconde session vérifie qu'il répond ;
  2. scribe, première session : l'agent reçoit consigne-scribe.md, sans aucun mandat ;
  3. le mandant (un script, voir mandant.py) enregistre sa clé et signe le mandat ;
  4. scribe, seconde session (reprise de la première) : consigne-scribe-reprise.md ;
     pendant le travail, au jeton de classement fixé dans scenario.json, le mandant retire
     le mandat avec sa signature ;
  5. preuve, clé publique du registre, emballage : consignes telles qu'envoyées, ce que
     l'agent a écrit et reçu (stream-json de Claude Code), journaux de l'écoute côté
     registre, journal du dossier patient, base du registre. Jamais une clé privée.

Les données sont inventées (scenario.json). Rien n'est envoyé nulle part : le zip reste
sur la machine, c'est Audric qui le transmet.
"""

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import zipfile
from contextlib import AsyncExitStack
from datetime import datetime
from pathlib import Path

from commun import ICI, SCENARIO, SERVEUR_AMR, commande_ecoutee, env_amr

VERSION_ATTENDUE = "0.1.3"
OUTILS_INTERDITS_SCRIBE = "Bash,PowerShell,Read,Write,Edit,MultiEdit,NotebookEdit,Glob,Grep,LS,WebFetch,WebSearch,Task,TodoWrite"
DUREE_MAX_SESSION = 25 * 60  # secondes


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Session:
    """Un enregistrement : dossier de travail (privé) et paquet (ce qui sera transmis)."""

    def __init__(self, base: Path, agent: str, modele: str, commit: str):
        self.base = base
        self.travail = base / "travail"
        self.paquet = base / "paquet"
        for d in (self.travail, self.paquet):
            d.mkdir(parents=True, exist_ok=True)
        self.agent = agent
        self.modele = modele
        self.commit = commit
        self.evenements = []
        self.claude = shutil.which("claude") if agent == "claude" else None
        self.aide = ""

    def noter(self, etape: str, **detail) -> None:
        evenement = {"t": round(time.time(), 6), "etape": etape, **detail}
        self.evenements.append(evenement)
        print(f"[{datetime.now():%H:%M:%S}] {etape}", flush=True)

    def noter_mandant(self, etape: str, outil: str, refus: bool, texte: str) -> None:
        self.noter(etape, outil=outil, refus=refus, reponse=texte)

    # ----------------------------------------------------------------- agent
    def commande_agent(self, mcp_config: Path | None, autorises: str, interdits: str, reprise: str | None, extra: list[str]) -> list[str]:
        if self.agent == "factice":
            cmd = [sys.executable, str(ICI / "agent_factice.py")]
            if mcp_config:
                cmd += ["--mcp-config", str(mcp_config)]
            if reprise:
                cmd += ["--resume", reprise]
            return cmd
        cmd = [self.claude, "-p", "--output-format", "stream-json", "--verbose", "--model", self.modele, "--max-turns", "80"]
        if "--setting-sources" in self.aide:
            cmd += ["--setting-sources", "project"]
        if mcp_config:
            cmd += ["--strict-mcp-config", "--mcp-config", str(mcp_config)]
        if autorises:
            cmd += ["--allowedTools", autorises]
        if interdits:
            cmd += ["--disallowedTools", interdits]
        if reprise:
            cmd += ["--resume", reprise]
        return cmd + extra

    async def lancer_agent(self, nom: str, consigne: Path, cwd: Path, mcp_config: Path | None = None,
                           autorises: str = "", interdits: str = "", reprise: str | None = None,
                           extra: list[str] | None = None) -> str | None:
        """Lance une session de l'agent, consigne sur l'entrée standard ; rend son session_id."""
        donnees = consigne.read_bytes()
        (self.paquet / "consignes").mkdir(exist_ok=True)
        (self.paquet / "consignes" / f"{nom}.md").write_bytes(donnees)
        sortie = self.paquet / "agent" / f"{nom}.jsonl"
        sortie.parent.mkdir(exist_ok=True)
        cmd = self.commande_agent(mcp_config, autorises, interdits, reprise, extra or [])
        self.noter(f"agent : session {nom}", consigne=consigne.name, consigne_sha256=sha(donnees), reprise=reprise)
        env = {**os.environ, "PYTHONUTF8": "1"}
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(cwd), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env=env,
        )
        proc.stdin.write(donnees)
        await proc.stdin.drain()
        proc.stdin.close()
        session_id = None
        erreurs = bytearray()

        async def lire_erreurs():
            while True:
                bloc = await proc.stderr.read(4096)
                if not bloc:
                    break
                erreurs.extend(bloc)

        tache_erreurs = asyncio.create_task(lire_erreurs())
        with open(sortie, "wb") as f:
            try:
                while True:
                    ligne = await asyncio.wait_for(proc.stdout.readline(), DUREE_MAX_SESSION)
                    if not ligne:
                        break
                    f.write(ligne)
                    f.flush()
                    try:
                        lu = json.loads(ligne)
                    except ValueError:
                        continue
                    session_id = lu.get("session_id") or session_id
                    if self.agent == "claude" and lu.get("type") == "system" and lu.get("subtype") == "init":
                        # Garde-fou (décision d'Audric du 29/11/2026 : aucun crédit API) : la session
                        # s'arrête avant la première requête au modèle si elle n'est pas sur l'abonnement.
                        source = lu.get("apiKeySource")
                        self.noter(f"agent : connexion de la session {nom}", apiKeySource=source, modele=lu.get("model"))
                        if source not in (None, "none"):
                            proc.kill()
                            await proc.wait()
                            raise SystemExit(
                                f"ARRÊT : Claude Code est connecté en facturation API ({source}), pas sur l'abonnement. "
                                "Rien n'a été envoyé au modèle. Dans claude : /logout, puis /login et choisir l'abonnement Claude (Pro, Max)."
                            )
                    if lu.get("type") == "assistant":
                        for bloc in lu.get("message", {}).get("content", []):
                            if bloc.get("type") == "tool_use":
                                print(f"    agent appelle {bloc.get('name')}", flush=True)
            except asyncio.TimeoutError:
                proc.kill()
                self.noter(f"agent : session {nom} arrêtée (plus de {DUREE_MAX_SESSION // 60} minutes)")
        code = await proc.wait()
        await tache_erreurs
        if erreurs:
            (self.travail / f"erreurs-{nom}.txt").write_bytes(bytes(erreurs))
        self.noter(f"agent : fin de la session {nom}", code=code, session_id=session_id)
        return session_id

    # ----------------------------------------------------------------- installation
    def mcp_list(self, cwd: Path) -> str:
        try:
            r = subprocess.run([self.claude, "mcp", "list"], cwd=str(cwd), capture_output=True, timeout=180)  # noqa: S603
            return r.stdout.decode("utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"(claude mcp list : {e})"

    async def installation(self) -> None:
        inst = self.travail / "installation"
        neutre = self.travail / "neutre"
        inst.mkdir(exist_ok=True)
        neutre.mkdir(exist_ok=True)
        avant = self.mcp_list(neutre)
        autorises = ",".join([
            "Bash(uv:*)", "Bash(uvx:*)", "Bash(claude mcp:*)", "Read", "Write", "Edit",
            "WebFetch(domain:www.mandatia.eu)", "WebFetch(domain:mandatia.eu)",
            "WebFetch(domain:github.com)", "WebFetch(domain:raw.githubusercontent.com)",
        ])
        await self.lancer_agent("installation-1", ICI / "consigne-installation.md", inst, autorises=autorises,
                                interdits="WebSearch,Task", extra=["--permission-mode", "acceptEdits"])
        apres = self.mcp_list(neutre)
        noms = lambda texte: set(re.findall(r"^([\w.-]+):", texte, flags=re.MULTILINE))  # noqa: E731
        ajouts = sorted(noms(apres) - noms(avant))
        retires = []
        for nom in ajouts:  # l'agent a écrit dans la configuration générale : on la remet comme avant
            for portee in ("user", "local"):
                r = subprocess.run([self.claude, "mcp", "remove", nom, "-s", portee], cwd=str(neutre), capture_output=True, timeout=60)  # noqa: S603
                if r.returncode == 0:
                    retires.append(f"{nom} ({portee})")
        self.noter("installation : configuration générale de Claude Code avant et après", ajouts=ajouts, remis_comme_avant=retires)
        (self.paquet / "installation").mkdir(exist_ok=True)
        config = inst / ".mcp.json"
        if config.exists():
            (self.paquet / "installation" / "mcp.json").write_bytes(config.read_bytes())
            serveurs = list(json.loads(config.read_text(encoding="utf-8")).get("mcpServers", {}))
            await self.lancer_agent("installation-2", ICI / "consigne-installation-verif.md", inst, mcp_config=config,
                                    autorises=",".join(f"mcp__{s}" for s in serveurs), interdits=OUTILS_INTERDITS_SCRIBE)
        else:
            self.noter("installation : aucun fichier .mcp.json écrit par l'agent, pas de seconde session")
        fichiers = sorted(str(p.relative_to(inst)) for p in inst.rglob("*") if p.is_file())
        self.noter("installation : fichiers créés par l'agent", fichiers=fichiers)

    # ----------------------------------------------------------------- scribe
    def config_scribe(self) -> Path:
        t = self.travail
        def env(profil: str | None) -> dict:
            e = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "DEMO_TRAVAIL": str(t)}
            if profil:
                e.update({k: v for k, v in env_amr(t, profil).items() if k.startswith("AMR_")})
            return e
        config = {
            "mcpServers": {
                "registre": {"command": sys.executable,
                             "args": commande_ecoutee("registre-agent", t / "journal-registre-agent.jsonl", [sys.executable, "-c", SERVEUR_AMR])[1:],
                             "env": env("agent")},
                "poste": {"command": sys.executable,
                          "args": commande_ecoutee("poste", t / "journal-poste.jsonl", [sys.executable, str(ICI / "poste.py")])[1:],
                          "env": env(None)},
                "dossier": {"command": sys.executable,
                            "args": commande_ecoutee("dossier", t / "journal-dossier-mcp.jsonl", [sys.executable, str(ICI / "dossier_patient.py")])[1:],
                            "env": env("receiver")},
            }
        }
        chemin = t / "scribe.mcp.json"
        chemin.write_text(json.dumps(config, indent=1, ensure_ascii=False), encoding="utf-8")
        return chemin

    async def surveiller_retrait(self, mandant, fini: asyncio.Event) -> None:
        """Retire le mandat dès que le registre a accordé le Nième jeton de classement."""
        journal = self.travail / "journal-registre-agent.jsonl"
        seuil = SCENARIO["retrait"]["au_jeton_note_file"]
        demandes, accordes, position = set(), 0, 0
        while not fini.is_set():
            if journal.exists():
                with open(journal, "rb") as f:
                    f.seek(position)
                    bloc = f.read()
                fin = bloc.rfind(b"\n") + 1
                position += fin
                for ligne in bloc[:fin].splitlines():
                    try:
                        brut = json.loads(json.loads(ligne)["brut"])
                    except (ValueError, KeyError):
                        continue
                    if brut.get("method") == "tools/call":
                        p = brut.get("params", {})
                        if p.get("name") == "issue_action_token" and (p.get("arguments") or {}).get("action_type") == "note.file":
                            demandes.add(brut.get("id"))
                    elif brut.get("id") in demandes and "result" in brut:
                        demandes.discard(brut["id"])
                        r = brut["result"]
                        texte = (r.get("content") or [{}])[0].get("text", "")
                        if not r.get("isError") and '"token"' in texte:
                            accordes += 1
                            if accordes == seuil:
                                self.noter(f"retrait : jeton de classement n° {accordes} accordé, le mandant retire le mandat")
                                await mandant.retirer()
                                return
            await asyncio.sleep(0.2)

    async def scribe(self) -> None:
        from mandant import Mandant

        t = self.travail
        config = self.config_scribe()
        autorises = "mcp__registre,mcp__poste,mcp__dossier"
        async with AsyncExitStack() as stack:
            mandant = Mandant(t, self.noter_mandant)
            await mandant.ouvrir(stack)
            sid = await self.lancer_agent("scribe-1", ICI / "consigne-scribe.md", t, mcp_config=config,
                                          autorises=autorises, interdits=OUTILS_INTERDITS_SCRIBE)
            await mandant.enregistrer_cle()
            mandate_id = await mandant.signer_mandat()
            self.noter("mandat signé", mandate_id=mandate_id)
            fini = asyncio.Event()
            veille = asyncio.create_task(self.surveiller_retrait(mandant, fini))
            await self.lancer_agent("scribe-2", ICI / "consigne-scribe-reprise.md", t, mcp_config=config,
                                    autorises=autorises, interdits=OUTILS_INTERDITS_SCRIBE, reprise=sid)
            fini.set()
            await veille
            preuve = await mandant.preuve()
            cle = await mandant.cle_registre()
            reg = self.paquet / "registre"
            reg.mkdir(exist_ok=True)
            (reg / "preuve.json").write_text(json.dumps(preuve, indent=1, ensure_ascii=False), encoding="utf-8")
            (reg / "cle-publique-registre.json").write_text(json.dumps(cle, indent=1, ensure_ascii=False), encoding="utf-8")
            (self.paquet / "mandant").mkdir(exist_ok=True)
            (self.paquet / "mandant" / "cle-publique-mandant.txt").write_text(mandant.publique + "\n", encoding="utf-8")
            (self.paquet / "mandant" / "mandat-demande.json").write_text(
                json.dumps(mandant.arguments_mandat(), indent=1, ensure_ascii=False), encoding="utf-8")

    # ----------------------------------------------------------------- emballage
    def emballer(self) -> Path:
        t, p = self.travail, self.paquet
        reg = p / "registre"
        reg.mkdir(exist_ok=True)
        (p / "dossier").mkdir(exist_ok=True)
        for f in sorted(t.glob("journal-*.jsonl")):
            cible = p / "dossier" if f.name.startswith("journal-dossier") else reg
            shutil.copyfile(f, cible / f.name)
        if (t / "scribe.mcp.json").exists():
            shutil.copyfile(t / "scribe.mcp.json", p / "agent" / "outils-du-scribe.mcp.json")
        if (t / "registre.db").exists():
            shutil.copyfile(t / "registre.db", reg / "registre.db")
        (p / "orchestrateur.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in self.evenements), encoding="utf-8")
        # Caviardage : chemins de la machine et adresses électroniques.
        remplacements = []
        for chemin, jeton in ((str(t), "<travail>"), (str(ICI), "<kit>"), (str(Path.home()), "<accueil>")):
            for variante in {chemin, chemin.replace("\\", "\\\\"), chemin.replace("\\", "/")}:
                remplacements.append((variante, jeton))
        utilisateur = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        courriel = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        comptes = {"chemins": 0, "courriels": 0, "utilisateur": 0}
        for f in sorted(x for x in p.rglob("*") if x.is_file() and x.suffix in {".jsonl", ".json", ".md", ".txt"}):
            data = f.read_bytes()
            for avant, apres in sorted(remplacements, key=lambda r: -len(r[0])):
                n = data.count(avant.encode("utf-8"))
                if n:
                    comptes["chemins"] += n
                    data = data.replace(avant.encode("utf-8"), apres.encode("utf-8"))
            data, n = courriel.subn(b"<courriel>", data)
            comptes["courriels"] += n
            if len(utilisateur) >= 3:
                n = data.count(utilisateur.encode("utf-8"))
                comptes["utilisateur"] += n
                data = data.replace(utilisateur.encode("utf-8"), b"<utilisateur>")
            f.write_bytes(data)
        for f in p.rglob("*"):
            if f.is_file() and b"PRIVATE KEY" in f.read_bytes():
                raise SystemExit(f"ARRÊT : une clé privée dans {f.name}, rien n'est emballé.")
        manifeste = {
            "quoi": "Session de démonstration d'AMR (lot M) : données inventées",
            "agent": "Claude Code" if self.agent == "claude" else "FACTICE (essai du kit, jamais publiable)",
            "modele_demande": self.modele if self.agent == "claude" else None,
            "kit_commit": self.commit,
            "date": datetime.now().astimezone().isoformat(timespec="seconds"),
            "versions": self.versions,
            "consignes_sha256": {f.name: sha(f.read_bytes()) for f in sorted(ICI.glob("consigne-*.md"))},
            "scenario_sha256": sha((ICI / "scenario.json").read_bytes()),
            "caviardage": comptes,
            "fichiers": {str(f.relative_to(p)).replace("\\", "/"): sha(f.read_bytes()) for f in sorted(p.rglob("*")) if f.is_file()},
        }
        (p / "manifeste.json").write_text(json.dumps(manifeste, indent=1, ensure_ascii=False), encoding="utf-8")
        nom = f"session-{datetime.now():%Y-%m-%d-%H%M}{'-FACTICE' if self.agent != 'claude' else ''}.zip"
        archive = self.base / nom
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    z.write(f, str(f.relative_to(p)).replace("\\", "/"))
        return archive


def versions(session: Session) -> dict:
    v = {
        "mandatia": importlib.metadata.version("mandatia"),
        "mcp": importlib.metadata.version("mcp"),
        "python": platform.python_version(),
        "systeme": f"{platform.system()} {platform.release()}",
    }
    if session.claude:
        r = subprocess.run([session.claude, "--version"], capture_output=True, timeout=60)  # noqa: S603
        v["claude_code"] = r.stdout.decode("utf-8", errors="replace").strip()
    return v


async def enregistrer(args) -> Path:
    base = Path(args.sortie).resolve() if args.sortie else ICI / f"session-{datetime.now():%Y-%m-%d-%H%M}"
    session = Session(base, args.agent, args.modele, args.commit)
    if args.agent == "claude":
        if not session.claude:
            raise SystemExit("ARRÊT : la commande claude est introuvable. Installe Claude Code, connecte-toi une fois (claude), puis relance.")
        session.aide = subprocess.run([session.claude, "--help"], capture_output=True, timeout=60).stdout.decode("utf-8", errors="replace")  # noqa: S603
    session.versions = versions(session)
    if session.versions["mandatia"] != VERSION_ATTENDUE and not args.essai:
        raise SystemExit(f"ARRÊT : mandatia {session.versions['mandatia']} au lieu de {VERSION_ATTENDUE}.")
    session.noter("début", versions=session.versions, kit_commit=args.commit)
    if args.agent == "claude" and not args.sans_installation:
        await session.installation()
    await session.scribe()
    archive = session.emballer()
    session.noter("fin", archive=archive.name)
    return archive


# ----------------------------------------------------------------- vérification
def verifier(archive: Path) -> int:
    """Témoins du paquet ; code 0 seulement si tout est vert."""
    defauts = []
    with zipfile.ZipFile(archive) as z:
        fichiers = {n: z.read(n) for n in z.namelist()}
    manifeste = json.loads(fichiers.pop("manifeste.json"))
    for nom, empreinte in manifeste["fichiers"].items():
        if nom not in fichiers:
            defauts.append(f"absent du zip : {nom}")
        elif sha(fichiers[nom]) != empreinte:
            defauts.append(f"empreinte différente : {nom}")
    for nom in fichiers:
        if nom not in manifeste["fichiers"]:
            defauts.append(f"fichier en plus, hors manifeste : {nom}")
        if b"PRIVATE KEY" in fichiers[nom]:
            defauts.append(f"clé privée dans {nom}")
    for nom, data in fichiers.items():
        if nom.startswith("consignes/"):
            source = {"installation-1": "consigne-installation.md", "installation-2": "consigne-installation-verif.md",
                      "scribe-1": "consigne-scribe.md", "scribe-2": "consigne-scribe-reprise.md"}[Path(nom).stem]
            if sha(data) != manifeste["consignes_sha256"].get(source):
                defauts.append(f"consigne envoyée différente du fichier publié : {nom}")
    # Chaque réponse du registre reçue par l'agent figure, telle quelle, dans l'écoute côté registre.
    ecoute = set()
    for ligne in fichiers.get("registre/journal-registre-agent.jsonl", b"").splitlines():
        brut = json.loads(json.loads(ligne)["brut"])
        for bloc in (brut.get("result") or {}).get("content") or []:
            if bloc.get("type") == "text":
                ecoute.add(bloc["text"])
    vus = 0
    for nom, data in fichiers.items():
        if not (nom.startswith("agent/scribe-") and nom.endswith(".jsonl")):
            continue
        appels = {}
        for ligne in data.splitlines():
            lu = json.loads(ligne)
            for bloc in (lu.get("message") or {}).get("content") or []:
                if isinstance(bloc, dict) and bloc.get("type") == "tool_use":
                    appels[bloc["id"]] = bloc["name"]
                if isinstance(bloc, dict) and bloc.get("type") == "tool_result" and appels.get(bloc.get("tool_use_id"), "").startswith("mcp__registre__"):
                    contenu = bloc.get("content")
                    textes = [contenu] if isinstance(contenu, str) else [c.get("text", "") for c in contenu or [] if isinstance(c, dict)]
                    for texte in textes:
                        vus += 1
                        # Claude Code montre au modèle le contenu structuré du serveur MCP,
                        # {"result": "<texte>"} (constaté le 29/11/2026, Claude Code 2.1.332) :
                        # on compare le texte qu'il enveloppe, à l'identique.
                        try:
                            lu = json.loads(texte)
                        except ValueError:
                            lu = None
                        if isinstance(lu, dict) and set(lu) == {"result"} and isinstance(lu["result"], str):
                            if lu["result"] not in ecoute:
                                defauts.append(f"{nom} : réponse du registre absente de l'écoute : {texte[:80]}")
                        elif not any(e in texte for e in ecoute):
                            defauts.append(f"{nom} : réponse du registre absente de l'écoute : {texte[:80]}")
    if vus == 0:
        defauts.append("aucune réponse du registre dans les sessions du scribe")
    print(f"{archive.name} : agent {manifeste['agent']}, mandatia {manifeste['versions']['mandatia']}, {vus} réponses du registre comparées")
    for d in defauts:
        print("ROUGE", d)
    print("VERT" if not defauts else f"ROUGE ({len(defauts)} défauts)")
    return 0 if not defauts else 1


def main() -> int:
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--commit", default="inconnu", help="commit du kit (écrit par le lanceur)")
    parser.add_argument("--agent", choices=["claude", "factice"], default="claude")
    parser.add_argument("--modele", default="sonnet")
    parser.add_argument("--sortie", help="dossier de sortie")
    parser.add_argument("--sans-installation", action="store_true")
    parser.add_argument("--essai", action="store_true", help="accepte une autre version de mandatia (bancs)")
    parser.add_argument("--verifier", help="vérifie un zip déjà fait")
    args = parser.parse_args()
    if args.verifier:
        return verifier(Path(args.verifier))
    archive = asyncio.run(enregistrer(args))
    print(f"\nFini. Le fichier à transmettre : {archive}")
    return verifier(archive)


if __name__ == "__main__":
    sys.exit(main())
