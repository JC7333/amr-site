# amr-site

Site public de mandatia : https://www.mandatia.eu (nom interne du projet : AMR, Agent Mandate Registry, d'où le nom des dépôts)

- Code de mandatia (serveur MCP, paquet PyPI `mandatia`) : https://github.com/JC7333/amr
- Licence : Apache-2.0 (fichier LICENSE), comme le code d'AMR. Polices : SIL Open Font License 1.1 (assets/fonts).

## Modifier le site

Les pages `.html` de la racine et de `en/` sont **générées**. On ne les modifie jamais à la main.

1. Modifier la source dans `src/` (voir le tableau).
2. `python tools/build.py` régénère les pages.
3. `python tools/check.py` contrôle le résultat. `python tools/check.py --selftest` vérifie que les contrôles voient encore chaque défaut connu.
4. `python tools/serve.py` sert le site en local, avec les mêmes en-têtes de sécurité que la production.

Aucune dépendance : Python 3.9 ou plus récent suffit, sous Windows aussi.

| Pour changer | Modifier |
|---|---|
| un chiffre ou une date (tests, version, places pilotes, date de mise à jour) | `src/data/facts.json` |
| le texte d'une page | `src/pages/fr/…` et `src/pages/en/…` |
| une question fréquente | `src/data/faq.json` |
| un outil (la liste vient du code d'AMR) | `src/data/tools.json` |
| un gabarit | `src/data/gabarits.json` |
| le menu, le pied de page, les titres et descriptions des pages | `tools/build.py` (tables `PAGES` et `T`) |
| l'apparence | `assets/site.css` |
| la définition de « mandat » (une seule phrase, reprise partout) | `src/data/facts.json`, clés `def_mandat` et `def_mandat_en` |
| la démonstration (vraies réponses du registre, mandats signés par leur mandant, instantané signé) | `tools/make_demo_registry.py`, qui réécrit `assets/demo/` |
| la session rejouée de la page Démo (zip enregistré, empreinte publiée, rejeu) | `tools/make_session_replay.py`, qui réécrit `assets/demo/session/` depuis `tools/session/enregistrements/` |
| les deux vidéos et leurs sous-titres | `tools/film/scenes.json`, puis `python tools/make_videos.py` (Playwright et ffmpeg, pour ce script seulement) |
| les images d'aperçu des liens | `tools/og/`, à capturer en 1200 x 630 vers `assets/og-fr.jpg` et `assets/og-en.jpg` |

## Fusion automatique

Une demande de fusion de l'Atelier (branche `atelier/` ou `fix/`, pas en brouillon) entre seule dans `main` quand les contrôles du site sont verts, sans conflit, et qu'elle ne touche aucun chemin réservé au clic d'Audric : `.github/`, `vercel.json`, `LICENSE`, `NOTICE`, `CLAUDE.md`, les pages de droit, les mentions légales, les articles repris, les clés, tout `tools/` (les contrôles eux-mêmes), `.gitignore`, `.vercelignore`, `middleware.*`, `api/`, `package.json`. La branche doit contenir le `main` du moment : après une fusion, les autres demandes se mettent à jour avant d'entrer. Un brouillon n'est jamais fusionné seul : un texte nouveau part en brouillon et attend sa lecture. Les règles sont dans `.github/scripts/fusion-auto.sh` ; `bash .github/scripts/test-fusion-auto.sh` les rejoue sans réseau. L'étiquette `ne-pas-fusionner` arrête une demande.

## Ce que le site tient, et que les contrôles vérifient

- Aucune ressource chez un tiers, aucun cookie, aucun style ni script en ligne (politique de sécurité dans `vercel.json`).
- Tout le contenu est lisible sans JavaScript. Seule la page « Vérifier » en a besoin, et elle le dit.
- Français à la racine, anglais sous `/en/`, une adresse par langue.
- La page Démo rejoue une vraie session d'agent : `tools/check.py` vérifie que le zip servi a l'empreinte inscrite le jour de l'enregistrement, que ses signatures tiennent et que le rejeu en découle.
- La démonstration n'est pas simulée : `assets/demo/` est produit par le code d'AMR. Le mandat de démonstration dure un an ; le contrôle prévient 45 jours avant son expiration.
