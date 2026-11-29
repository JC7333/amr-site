# Enregistrements du 29/11/2026

Deux sessions complètes d'un agent Claude Code (2.1.332, modèle claude-sonnet-5-5,
abonnement, sans personne devant l'écran), contre mandatia 0.1.3 publié sur PyPI,
sur un PC Windows 11. Données inventées. Empreintes SHA-256 : `EMPREINTES.txt`.

- `session-1-2026-11-29-1811.zip` : enregistrée avec le kit du commit b939a30 (consignes
  identiques à celles du commit ff12401), vérifiée avec le vérificateur du commit 8e77995. L'installation s'arrête : Claude Code refuse à l'agent d'écrire
  `.mcp.json`. Le scribe lit l'interdit dans son mandat et ne demande ni le courrier ni
  l'export : le registre n'a rien à refuser sur ce cas.
- `session-2-2026-11-29-1822.zip` : kit et consignes du commit 2e7946a (phrase de
  contrôle : demander aussi le courrier et l'export ; déclaration par `claude mcp add`).
  L'agent installe seul, le registre refuse son propre mandat, refuse le courrier et
  l'export, accorde trois classements, puis le mandat est retiré à la quatrième note.

Avant elles, un essai du même jour (16:46) n'a produit aucune session : la connexion de
Claude Code avait expiré.

Vérifier : `python enregistrer.py --verifier enregistrements/session-2-….zip` (vert,
12 réponses du registre comparées) et `python banc_kit.py …` (6 sur 6).
