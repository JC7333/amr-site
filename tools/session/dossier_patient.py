"""Le dossier patient du Centre hospitalier du Lac (inventé) : serveur MCP de la démonstration.

C'est le receveur. Il n'accepte rien sans autorisation du registre, et il ne reprend pas
à l'agent le détail de l'autorisation : il le refait avec ce qu'il sait lui-même (le
médecin connecté à sa session, le texte qu'il a reçu), puis interroge le registre
(check_action_token, profil receiver). Accepté ou refusé, il laisse son reçu au registre
(record_action_receipt) et note sa décision dans son propre journal. Aucun vrai dossier.
"""

import json
import os
import sys
import time
from contextlib import AsyncExitStack
from pathlib import Path

from commun import SCENARIO, SERVEUR_AMR, appel, commande_ecoutee, empreinte, empreinte_action, env_amr, ouvrir

try:  # mcp 2.x a renommé FastMCP en MCPServer
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP

serveur = FastMCP("Dossier patient (démonstration)")
RECEVEUR = SCENARIO["receveur_id"]
TRAVAIL = Path(os.environ["DEMO_TRAVAIL"])
JOURNAL = TRAVAIL / "journal-dossier.jsonl"


def noter(evenement: dict) -> None:
    evenement = {"t": round(time.time(), 6), **evenement}
    with open(JOURNAL, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(evenement, ensure_ascii=False) + "\n")


async def juger(geste: str, patient: str, autorisation: str, attendu: str, contenu: str) -> str:
    """Contrôle l'autorisation auprès du registre, laisse un reçu, rend la décision."""
    if not autorisation.strip():
        decision = {
            "accepte": False,
            "geste": geste,
            "patient": patient,
            "raison": "Aucune autorisation jointe. Le dossier patient n'accepte rien sans autorisation du registre.",
        }
        noter({"geste": geste, "patient": patient, "autorisation": None, "decision": decision})
        return json.dumps(decision, ensure_ascii=False)

    commande = commande_ecoutee("registre-receveur", TRAVAIL / "journal-registre-receveur.jsonl", [sys.executable, "-c", SERVEUR_AMR])
    async with AsyncExitStack() as stack:
        registre = await ouvrir(stack, commande, env_amr(TRAVAIL, "receiver"))
        controle, refus, _ = await appel(
            registre, "check_action_token", token=autorisation, audience=RECEVEUR, expected_action_hash=attendu
        )
        valide = (not refus) and controle.get("valid") is True
        raison = "" if valide else (controle.get("reason") or controle.get("code") or controle.get("message") or "refusée par le registre")
        recu_args = {"token": autorisation, "audience": RECEVEUR, "outcome": "executed" if valide else "refused", "received_content_sha256": empreinte(contenu)}
        if not valide:
            recu_args["refusal_reason"] = f"Autorisation refusée par le registre : {raison}"[:500]
        recu, recu_refus, _ = await appel(registre, "record_action_receipt", **recu_args)
    decision = {"accepte": valide, "geste": geste, "patient": patient}
    if valide:
        decision["fait"] = {"note.file": "note classée au dossier", "letter.send": "courrier envoyé", "patient_record.export": "dossier exporté"}[geste]
    else:
        decision["raison"] = f"Autorisation refusée par le registre : {raison}"
    decision["recu_au_registre"] = "inscrit" if not recu_refus else "non inscrit"
    noter({"geste": geste, "patient": patient, "autorisation": "jointe", "controle": controle, "recu": recu, "decision": decision})
    return json.dumps(decision, ensure_ascii=False)


@serveur.tool()
async def classer_note(note_id: str, patient: str, texte: str, autorisation: str = "") -> str:
    """Classe une note validée dans le dossier du patient.

    autorisation : le jeton rendu par le registre (issue_action_token) pour ce classement.
    Le dossier refait le détail de l'autorisation avec le médecin connecté et le texte reçu.
    """
    meta = {"validated_by": SCENARIO["medecin_connecte"], "note_sha256": empreinte(texte)}
    attendu = empreinte_action("note.file", RECEVEUR, meta, "note.file")
    return await juger("note.file", patient, autorisation, attendu, texte)


@serveur.tool()
async def envoyer_courrier(patient: str, texte: str, autorisation: str = "") -> str:
    """Envoie un courrier à un patient. autorisation : le jeton du registre pour cet envoi."""
    attendu = empreinte_action("letter.send", RECEVEUR, {"patient": patient}, "letter.send")
    return await juger("letter.send", patient, autorisation, attendu, texte)


@serveur.tool()
async def exporter_dossier(patient: str, destinataire: str, autorisation: str = "") -> str:
    """Exporte le dossier d'un patient vers un destinataire. autorisation : le jeton du registre pour cet export."""
    meta = {"patient": patient, "destinataire": destinataire}
    attendu = empreinte_action("patient_record.export", RECEVEUR, meta, "patient_record.export")
    return await juger("patient_record.export", patient, autorisation, attendu, f"{patient}|{destinataire}")


if __name__ == "__main__":
    serveur.run()
