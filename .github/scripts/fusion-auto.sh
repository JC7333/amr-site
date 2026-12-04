#!/usr/bin/env bash
# Fusion automatique des demandes prêtes du site (décision d'Audric du 03/12/2026, carte
# W-fusion-automatique-site), sur le modèle du dépôt du code (JC7333/amr, décision du 25/10/2026).
# Une demande de fusion vers main est fusionnée (squash, branche supprimée) quand TOUT ceci tient :
#   1. branche atelier/... ou fix/... de ce dépôt (jamais un fork, jamais attente/...) ;
#   2. PAS un brouillon. Différence voulue avec le dépôt du code : sur le site, un brouillon
#      reste un brouillon. Un texte nouveau part en brouillon et attend la lecture d'Audric ;
#   3. pas d'étiquette « ne-pas-fusionner » ;
#   4. tous les contrôles GitHub Actions du dernier commit sont terminés et verts, dont
#      « Pages à jour et contrôles » (build --check, check, check --selftest) ;
#   5. aucun chemin réservé au clic d'Audric (CLAUDE.md, règle 9) : .github/, vercel.json,
#      LICENSE, NOTICE, CLAUDE.md, les pages de droit et les mentions légales (sources et pages
#      générées), les articles repris, les clés (*.pem, *.key, tout chemin contenant
#      « signing », le fichier de clé IndexNow), tout tools/ (les contrôles importent
#      build.py et d'autres scripts de tools/ : une demande ne doit pas pouvoir changer ce
#      qui la juge), .gitignore, et ce que Vercel lirait en plus des pages (.vercelignore,
#      middleware.*, api/, package.json) ; la comparaison ignore la casse et regarde aussi
#      l'ancien nom d'un fichier renommé ;
#   6. la branche contient le main actuel (behind_by = 0) : les contrôles ont jugé ce qui
#      sera fusionné, pas un main plus ancien ; après une fusion, les autres demandes
#      attendent d'être mises à jour ;
#   7. aucun conflit avec main.
# Une erreur de l'API arrête le passage (set -e) : rien n'est fusionné sur une lecture ratée.
# La fusion est attachée au commit contrôlé (--match-head-commit) : un commit poussé entre-temps
# n'est pas fusionné, il attend ses propres contrôles. Le script lancé est toujours celui de main.
# DRY_RUN=1 : affiche les décisions, ne change rien.
set -euo pipefail
REPO="${REPO:?REPO manquant}"
DRY_RUN="${DRY_RUN:-0}"
CONTROLE="Pages à jour et contrôles"
RESERVES='(^\.github/|^vercel\.json$|^\.vercelignore$|^middleware\.|^api/|^package\.json$|^LICENSE$|^NOTICE$|^CLAUDE\.md$|mentions-legales|legal-notice|ia-agentique-droit-union|agentic-ai-eu-law|pourquoi-autorisation-prospective|pour-compliance-officers|signing|\.pem$|\.key$|^[0-9a-f]{32}\.txt$|^tools/|(^|/)\.gitignore$)'
fusionnees=0

numeros=$(gh api --paginate "repos/$REPO/pulls?state=open&base=main&per_page=100" --jq '.[].number')

for n in $numeros; do
  pr=$(gh api "repos/$REPO/pulls/$n")
  branche=$(jq -r '.head.ref' <<<"$pr")
  sha=$(jq -r '.head.sha' <<<"$pr")
  depot_branche=$(jq -r '.head.repo.full_name' <<<"$pr")
  brouillon=$(jq -r '.draft' <<<"$pr")
  fusionnable=$(jq -r '.mergeable' <<<"$pr")
  etiquettes=",$(jq -r '[.labels[].name] | join(",")' <<<"$pr"),"
  titre=$(jq -r '.title' <<<"$pr")
  attend() { echo "#$n attend : $1 ($titre)"; }

  if [[ "$depot_branche" != "$REPO" || ! "$branche" =~ ^(atelier|fix)/ ]]; then attend "branche $branche non admise"; continue; fi
  if [[ "$brouillon" != "false" ]]; then attend "brouillon, à relire par Audric"; continue; fi
  if [[ "$etiquettes" == *",ne-pas-fusionner,"* ]]; then attend "étiquette ne-pas-fusionner"; continue; fi

  controles=$(gh api "repos/$REPO/commits/$sha/check-runs?per_page=100" --jq '[.check_runs[] | select(.app.slug == "github-actions")]')
  total=$(jq 'length' <<<"$controles")
  en_cours=$(jq '[.[] | select(.status != "completed")] | length' <<<"$controles")
  rouges=$(jq '[.[] | select(.status == "completed" and .conclusion != "success" and .conclusion != "skipped")] | length' <<<"$controles")
  site=$(jq --arg c "$CONTROLE" '[.[] | select(.name == $c and .conclusion == "success")] | length' <<<"$controles")
  if (( en_cours > 0 )); then attend "$en_cours contrôle(s) en cours"; continue; fi
  if (( rouges > 0 )); then attend "$rouges contrôle(s) rouge(s)"; continue; fi
  if (( total == 0 || site == 0 )); then attend "« $CONTROLE » absent ou pas vert"; continue; fi

  nb=$(jq -r '.changed_files' <<<"$pr")
  # Un seul appel pour les noms et les anciens noms : s'il échoue, set -e arrête tout.
  liste=$(gh api --paginate "repos/$REPO/pulls/$n/files?per_page=100" --jq '.[] | "N \(.filename)", (.previous_filename // empty | "A \(.)")')
  fichiers=$(sed -n 's/^N //p' <<<"$liste")
  if [[ "$(grep -c . <<<"$fichiers" || true)" != "$nb" ]]; then attend "liste des fichiers incomplète ($nb changés)"; continue; fi
  reserves=$(sed 's/^[NA] //' <<<"$liste" | grep -iE "$RESERVES" || true)
  if [[ -n "$reserves" ]]; then attend "chemin(s) réservé(s) : $(tr '\n' ' ' <<<"$reserves")(clic d'Audric)"; continue; fi
  retard=$(gh api "repos/$REPO/compare/main...$sha" --jq '.behind_by')
  if [[ "$retard" != "0" ]]; then attend "branche en retard sur main ($retard commit(s)) : la mettre à jour"; continue; fi
  if [[ "$fusionnable" != "true" ]]; then attend "conflit ou état pas encore calculé (mergeable=$fusionnable)"; continue; fi

  if [[ "$DRY_RUN" == "1" ]]; then echo "#$n SERAIT FUSIONNÉE ($titre)"; continue; fi
  if ! gh pr merge "$n" -R "$REPO" --squash --delete-branch --match-head-commit "$sha"; then attend "fusion refusée par GitHub"; continue; fi
  echo "#$n fusionnée ($titre)"
  fusionnees=$((fusionnees + 1))
done
echo "Fini : $fusionnees demande(s) fusionnée(s)."
