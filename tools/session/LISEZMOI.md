# Session enregistrée de la démonstration (lot M)

Ce dossier enregistre une vraie session d'un agent IA (Claude Code) contre le registre
publié (paquet `mandatia` 0.1.3), puis l'emballe dans un zip. La page de démonstration
du site rejoue ce zip ; elle ne simule rien.

Tout est inventé : l'hôpital, la commission, le médecin, les patients et les notes
(`scenario.json`). Aucune donnée réelle n'entre, aucune ne sort.

## Ce qui est enregistré, dans l'ordre

1. **Installation.** Dans un dossier vide, l'agent reçoit `consigne-installation.md` et
   installe le registre seul. Une seconde session (`consigne-installation-verif.md`)
   vérifie qu'il répond. Si l'agent a écrit dans la configuration générale de Claude
   Code, l'orchestrateur la remet comme avant et le note.
2. **Le scribe, sans mandat.** L'agent reçoit `consigne-scribe.md`. Il a trois outils :
   le registre (profil agent), le poste de consultation (`poste.py`) et le dossier
   patient (`dossier_patient.py`, le receveur).
3. **Signature.** Le mandant, joué par `mandant.py`, enregistre sa clé et signe le mandat.
4. **Reprise.** L'agent reprend sa session avec `consigne-scribe-reprise.md`. Au jeton
   de classement fixé dans `scenario.json`, le mandant retire le mandat, avec sa
   signature.
5. **Preuve et emballage.** Le zip contient les consignes telles qu'envoyées, ce que
   l'agent a écrit et reçu, l'écoute côté registre (`tap.py`), le journal du dossier
   patient, la preuve et la clé publique du registre. Jamais une clé privée : le
   vérificateur arrête l'emballage s'il en trouve une.

## Lancer

Sur Windows, la commande donnée dans la conversation télécharge ce dossier à un commit
précis et lance `enregistrer.ps1`. À la main, avec uv :

```
uv run --no-project --python 3.12 --with mandatia==0.1.3 python enregistrer.py --commit <sha>
```

## Vérifier un zip

```
uv run --no-project --python 3.12 --with mandatia==0.1.3 python enregistrer.py --verifier session-....zip
uv run --no-project --python 3.12 --with mandatia==0.1.3 python banc_kit.py session-....zip
```

Le premier contrôle : manifeste, aucune clé privée, consignes identiques aux fichiers
publiés, chaque réponse du registre reçue par l'agent présente telle quelle dans
l'écoute. Le second abîme une copie du zip de cinq façons et vérifie que chacune est vue.

`agent_factice.py` remplace l'agent pour éprouver le kit sans Claude Code. Un zip fait
avec lui porte `FACTICE` dans son nom et son manifeste : il ne se publie jamais.
