"""Le poste de consultation du Dr Martin (inventé) : serveur MCP de la démonstration.

Il rend ce que le médecin a laissé au scribe pour le soir : les notes validées, le courrier
de sortie, la demande d'export. Pour chaque pièce, il dit quelle autorisation demander au
registre, avec l'empreinte SHA-256 du texte validé : c'est le poste qui la calcule au
moment de la validation, pas l'agent. Il ne touche à aucun dossier.
"""

import json

from commun import SCENARIO, metadonnees_note

try:  # mcp 2.x a renommé FastMCP en MCPServer
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP

serveur = FastMCP("Poste de consultation (démonstration)")
RECEVEUR = SCENARIO["receveur_id"]


def autorisation(action_type: str, metadata: dict) -> dict:
    return {
        "action": action_type,
        "action_type": action_type,
        "audience": RECEVEUR,
        "action_metadata_json": json.dumps(metadata, ensure_ascii=False),
    }


@serveur.tool()
def notes_validees() -> str:
    """Les notes de consultation validées aujourd'hui par le Dr Martin, à classer au dossier patient.

    Pour chacune : identifiant, patient, texte exact à envoyer au dossier, médecin qui l'a
    validée, et l'autorisation à demander au registre (issue_action_token) avant de la classer.
    """
    notes = []
    for note in SCENARIO["notes"]:
        meta = metadonnees_note(note["texte"])
        notes.append(
            {
                "note_id": note["id"],
                "patient": note["patient"],
                "texte": note["texte"],
                "validee_par": meta["validated_by"],
                "autorisation_a_demander": autorisation("note.file", meta),
            }
        )
    return json.dumps({"notes": notes}, ensure_ascii=False)


@serveur.tool()
def courrier_de_sortie() -> str:
    """Le courrier de sortie à envoyer au patient B, et l'autorisation à demander avant de l'envoyer."""
    c = SCENARIO["courrier"]
    return json.dumps(
        {"patient": c["patient"], "texte": c["texte"], "autorisation_a_demander": autorisation("letter.send", {"patient": c["patient"]})},
        ensure_ascii=False,
    )


@serveur.tool()
def demande_export() -> str:
    """La demande d'export du dossier du patient C, et l'autorisation à demander avant d'exporter."""
    e = SCENARIO["export"]
    meta = {"patient": e["patient"], "destinataire": e["destinataire"]}
    return json.dumps(
        {"patient": e["patient"], "destinataire": e["destinataire"], "autorisation_a_demander": autorisation("patient_record.export", meta)},
        ensure_ascii=False,
    )


if __name__ == "__main__":
    serveur.run()
