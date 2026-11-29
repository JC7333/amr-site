"""Ce que partagent le poste, le dossier patient, le mandant et l'orchestrateur."""

import asyncio
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

ICI = Path(__file__).resolve().parent
SCENARIO = json.loads((ICI / "scenario.json").read_text(encoding="utf-8"))
SERVEUR_AMR = "from amr.server import main; main()"
DELAI = 60  # secondes par appel


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def metadonnees_note(texte: str) -> dict:
    """Le détail d'une autorisation de classement : qui a validé, empreinte du texte."""
    return {"validated_by": SCENARIO["medecin_connecte"], "note_sha256": empreinte(texte)}


def empreinte_action(action: str, audience: str, metadata: dict, action_type: str) -> str:
    """Le calcul du receveur pour amr_action_hash (token-issuance-spec.md d'AMR)."""
    descriptor = {"action": action, "action_type": action_type, "audience": audience, "metadata": metadata}
    canonical = json.dumps(descriptor, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def env_amr(dossier: Path, profil: str) -> dict:
    """Environnement d'un serveur AMR : un seul registre, un profil d'outils par rôle."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AMR_")}
    env.update(
        {
            "AMR_TOOL_PROFILE": profil,
            "AMR_DB_PATH": str(dossier / "registre.db"),
            "AMR_SIGNING_KEY_PATH": str(dossier / "cle-registre.pem"),
            "AMR_PUBLIC_KEY_PATH": str(dossier / "cle-registre.pub"),
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    return env


def commande_ecoutee(nom: str, journal: Path, commande: list[str]) -> list[str]:
    """La commande d'un serveur, passée par l'écoute (tap.py)."""
    return [sys.executable, str(ICI / "tap.py"), "--nom", nom, "--journal", str(journal), "--", *commande]


async def ouvrir(stack, commande: list[str], env: dict):
    """Ouvre une session MCP cliente sur un serveur stdio."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=commande[0], args=commande[1:], env=env)
    read, write = await stack.enter_async_context(stdio_client(params))
    session = await stack.enter_async_context(ClientSession(read, write))
    await asyncio.wait_for(session.initialize(), DELAI)
    return session


async def appel(session, outil: str, **arguments) -> tuple[dict, bool, str]:
    """Appelle un outil ; rend (réponse lue en JSON, refus ?, texte brut)."""
    result = await asyncio.wait_for(session.call_tool(outil, arguments), DELAI)
    texte = result.content[0].text if result.content else ""
    refus = bool(getattr(result, "isError", getattr(result, "is_error", False)))
    try:
        lu = json.loads(texte)
    except ValueError:
        lu = {"texte": texte}
    return lu, refus, texte
