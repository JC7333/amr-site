"""Le mandant de la démonstration : le responsable du numérique (inventé), joué par un script.

Il a sa propre clé Ed25519 (créée sur la machine, jamais publiée), l'enregistre une fois,
signe le mandat du scribe, le retire avec sa signature, puis demande la preuve. Il parle
au registre avec le profil principal, par l'écoute (tap.py) comme les autres rôles.
"""

import json
import sys
from datetime import date
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from commun import SCENARIO, SERVEUR_AMR, appel, b64url, b64url_decode, commande_ecoutee, env_amr, ouvrir


class Mandant:
    def __init__(self, travail: Path, noter):
        self.travail = travail
        self.noter = noter  # fonction (étape, réponse) pour le journal de l'orchestrateur
        self.cle = Ed25519PrivateKey.generate()
        (travail / "cle-mandant-privee.pem").write_bytes(
            self.cle.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
        )
        self.publique = b64url(self.cle.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        self.session = None
        self.mandate_id = None

    async def ouvrir(self, stack) -> None:
        commande = commande_ecoutee("registre-mandant", self.travail / "journal-registre-mandant.jsonl", [sys.executable, "-c", SERVEUR_AMR])
        self.session = await ouvrir(stack, commande, env_amr(self.travail, "principal"))

    async def _appel(self, etape: str, outil: str, **args) -> dict:
        lu, refus, texte = await appel(self.session, outil, **args)
        self.noter(etape, outil, refus, texte)
        if refus:
            raise RuntimeError(f"{etape} : refus du registre ({texte[:300]})")
        return lu

    async def enregistrer_cle(self) -> None:
        preuve = json.dumps(
            {"context": "amr.principal_key.v1", "principal_id": SCENARIO["mandant"]["id"], "public_key": self.publique},
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        await self._appel(
            "le mandant enregistre sa clé",
            "register_principal_key",
            principal_id=SCENARIO["mandant"]["id"],
            public_key=self.publique,
            proof_signature=b64url(self.cle.sign(preuve)),
        )

    def arguments_mandat(self) -> dict:
        decision = {**SCENARIO["decision"], "decided_on": date.today().isoformat()}
        return {
            "principal_id": SCENARIO["mandant"]["id"],
            "agent_id": SCENARIO["agent_id"],
            **SCENARIO["mandat"],
            "metadata": {"organ_decision": json.dumps(decision, sort_keys=True, separators=(",", ":"), ensure_ascii=False)},
        }

    async def signer_mandat(self) -> str:
        args = self.arguments_mandat()
        prepare = await self._appel("le mandant prépare la signature", "prepare_mandate_signature", **args)
        signature = b64url(self.cle.sign(b64url_decode(prepare["payload_b64url"])))
        cree = await self._appel(
            "le mandant signe le mandat",
            "create_mandate",
            **args,
            principal_signature=signature,
            signed_at=prepare["signed_at"],
        )
        self.mandate_id = cree["mandate_id"]
        return self.mandate_id

    async def retirer(self) -> dict:
        motif = SCENARIO["retrait"]["motif"]
        prepare = await self._appel(
            "le mandant prépare le retrait", "prepare_revocation_signature", mandate_id=self.mandate_id, reason=motif
        )
        return await self._appel(
            "le mandant retire le mandat",
            "revoke_mandate",
            mandate_id=self.mandate_id,
            reason=motif,
            principal_signature=b64url(self.cle.sign(b64url_decode(prepare["payload_b64url"]))),
            signed_at=prepare["signed_at"],
        )

    async def preuve(self) -> dict:
        return await self._appel("le mandant demande la preuve", "get_proof", mandate_id=self.mandate_id)

    async def cle_registre(self) -> dict:
        return await self._appel("clé publique du registre", "get_registry_public_key")
