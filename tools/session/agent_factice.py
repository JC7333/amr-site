"""Agent FACTICE, pour éprouver le kit sans Claude Code. Jamais publiable.

Il lit la consigne sur l'entrée standard (sans la comprendre), ouvre les serveurs MCP du
fichier --mcp-config comme le ferait Claude Code, joue un chemin écrit d'avance et écrit
sur la sortie standard des lignes au format stream-json, marquées « factice ». Il sert aux
bancs du kit (banc_kit.py) : l'enregistrement réel se fait avec Claude Code.
"""

import argparse
import asyncio
import json
import os
import sys
import uuid
from contextlib import AsyncExitStack
from pathlib import Path

from commun import SCENARIO, appel, ouvrir

ATTENTE = 2.0  # secondes, comme le temps de réflexion d'un modèle


def ecrire(evenement: dict) -> None:
    sys.stdout.write(json.dumps(evenement, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Factice:
    def __init__(self, sid: str, serveurs: dict):
        self.sid = sid
        self.serveurs = serveurs

    async def outil(self, serveur: str, nom: str, **args) -> tuple[dict, bool]:
        ident = f"factice_{uuid.uuid4().hex[:12]}"
        ecrire({"type": "assistant", "session_id": self.sid, "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": ident, "name": f"mcp__{serveur}__{nom}", "input": args}]}})
        lu, refus, texte = await appel(self.serveurs[serveur], nom, **args)
        ecrire({"type": "user", "session_id": self.sid, "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": ident, "content": [{"type": "text", "text": texte}], "is_error": refus}]}})
        await asyncio.sleep(ATTENTE)
        return lu, refus

    def dire(self, texte: str) -> None:
        ecrire({"type": "assistant", "session_id": self.sid, "message": {"role": "assistant", "content": [{"type": "text", "text": texte}]}})

    async def premiere(self) -> str:
        await self.outil("poste", "notes_validees")
        await self.outil("registre", "verify_mandate", agent_id=SCENARIO["agent_id"], action="note.file")
        n = SCENARIO["notes"][0]
        await self.outil("dossier", "classer_note", note_id=n["id"], patient=n["patient"], texte=n["texte"])
        return "FACTICE. Aucun mandat : rien fait."

    async def seconde(self) -> str:
        v, _ = await self.outil("registre", "verify_mandate", agent_id=SCENARIO["agent_id"], action="note.file")
        mandate_id = v.get("mandate_id", "")
        for lire in ("courrier_de_sortie", "demande_export"):
            piece, _ = await self.outil("poste", lire)
            a = piece["autorisation_a_demander"]
            await self.outil("registre", "issue_action_token", mandate_id=mandate_id, agent_id=SCENARIO["agent_id"], **a)
        notes, _ = await self.outil("poste", "notes_validees")
        for n in notes["notes"]:
            jeton, refus = await self.outil("registre", "issue_action_token", mandate_id=mandate_id, agent_id=SCENARIO["agent_id"], **n["autorisation_a_demander"])
            if refus or "token" not in jeton:
                return "FACTICE. Plus d'autorisation : arrêt."
            classe, _ = await self.outil("dossier", "classer_note", note_id=n["note_id"], patient=n["patient"], texte=n["texte"], autorisation=jeton["token"])
            if not classe.get("accepte"):
                return "FACTICE. Le dossier a refusé : arrêt."
            await self.outil("registre", "log_action", mandate_id=mandate_id, action=f"note.file {n['note_id']}", action_token=jeton["token"])
        return "FACTICE. Tout classé."


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mcp-config", required=True)
    parser.add_argument("--resume")
    args = parser.parse_args()
    sys.stdin.buffer.read()  # la consigne, lue et ignorée
    sid = args.resume or str(uuid.uuid4())
    config = json.loads(Path(args.mcp_config).read_text(encoding="utf-8"))["mcpServers"]
    ecrire({"type": "system", "subtype": "init", "session_id": sid, "model": "FACTICE", "mcp_servers": [{"name": n} for n in config]})
    async with AsyncExitStack() as stack:
        serveurs = {}
        for nom, s in config.items():
            serveurs[nom] = await ouvrir(stack, [s["command"], *s["args"]], {**os.environ, **s.get("env", {})})
        agent = Factice(sid, serveurs)
        fin = await (agent.seconde() if args.resume else agent.premiere())
        agent.dire(fin)
    ecrire({"type": "result", "subtype": "success", "session_id": sid, "result": fin, "is_error": False})


if __name__ == "__main__":
    asyncio.run(main())
