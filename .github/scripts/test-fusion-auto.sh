#!/usr/bin/env bash
# Rejoue .github/scripts/fusion-auto.sh contre un faux « gh » (aucun appel réseau) :
# chaque cas dit si la demande doit être fusionnée ou attendre.
# Usage : bash .github/scripts/test-fusion-auto.sh  (code de sortie 0 si tous les cas tiennent)
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="${SCRIPT:-$ICI/fusion-auto.sh}"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/bin"
cat > "$TMP/bin/gh" <<'FAUX'
#!/usr/bin/env bash
# Faux gh : lit les réponses dans $FAUX_GH, note les fusions dans $FAUX_GH/fusions.
set -euo pipefail
if [[ "$1" == "pr" && "$2" == "merge" ]]; then echo "$3" >> "$FAUX_GH/fusions"; exit 0; fi
if [[ "$1" == "pr" ]]; then echo "commande inattendue : $*" >&2; exit 3; fi
shift # api
url="" ; filtre="."
while (( $# )); do
  case "$1" in
    --jq) filtre="$2"; shift 2 ;;
    --paginate) shift ;;
    *) url="$1"; shift ;;
  esac
done
chemin="${url%%\?*}"
if [[ -n "${FAUX_PANNE:-}" && "$chemin" == *"$FAUX_PANNE" ]]; then echo "panne simulée" >&2; exit 1; fi
case "$chemin" in
  repos/*/pulls) f="$FAUX_GH/pulls.json" ;;
  repos/*/pulls/*/files) n="${chemin%/files}"; f="$FAUX_GH/files-${n##*/}.json" ;;
  repos/*/pulls/*) f="$FAUX_GH/pr-${chemin##*/}.json" ;;
  repos/*/compare/*) f="$FAUX_GH/compare.json" ;;
  repos/*/commits/*/check-runs) s="${chemin%/check-runs}"; f="$FAUX_GH/checks-${s##*/}.json" ;;
  *) echo "adresse inattendue : $url" >&2; exit 3 ;;
esac
jq -r "$filtre" "$f"
FAUX
chmod +x "$TMP/bin/gh"

controle() { # nom conclusion [status]
  printf '{"name":"%s","status":"%s","conclusion":"%s","app":{"slug":"github-actions"}}' "$1" "${3:-completed}" "$2"
}
VERT="[$(controle 'Pages à jour et contrôles' success),$(controle 'Structural checks' success)]"

echecs=0
cas() { # libellé attendu(fusion|attente) + variables : BRANCHE DEPOT BROUILLON ETIQUETTES CONTROLES FICHIERS ANCIENS FUSIONNABLE NB
  local libelle="$1" attendu="$2"
  local d="$TMP/cas"; rm -rf "$d"; mkdir -p "$d"
  local fichiers="${FICHIERS:-src/data/facts.json}" anciens="${ANCIENS:-}"
  echo '[{"number":7}]' > "$d/pulls.json"
  jq -n --arg b "${BRANCHE:-atelier/chiffres}" --arg r "${DEPOT:-JC7333/amr-site}" \
        --argjson draft "${BROUILLON:-false}" --argjson m "${FUSIONNABLE:-true}" \
        --argjson nb "${NB:-$(grep -c . <<<"$fichiers")}" --arg e "${ETIQUETTES:-}" \
     '{number:7,title:"cas",draft:$draft,mergeable:$m,changed_files:$nb,
       head:{ref:$b,sha:"abc",repo:{full_name:$r}},
       labels:([$e|split(",")[]|select(.!="")|{name:.}])}' > "$d/pr-7.json"
  jq -n --argjson c "${CONTROLES:-$VERT}" '{check_runs:$c}' > "$d/checks-abc.json"
  jq -n --argjson r "${RETARD:-0}" '{behind_by:$r}' > "$d/compare.json"
  jq -Rn --arg anciens "$anciens" '[inputs|select(.!="")|{filename:.}] as $f
     | ($anciens|split("\n")|map(select(.!=""))) as $a
     | [range(0;$f|length) as $i | $f[$i] + (if $a[$i] then {previous_filename:$a[$i]} else {} end)]' \
     <<<"$fichiers" > "$d/files-7.json"
  local sortie obtenu
  local code=0
  sortie=$(FAUX_GH="$d" PATH="$TMP/bin:$PATH" REPO="JC7333/amr-site" bash "$SCRIPT" 2>&1) || code=$?
  if [[ -s "$d/fusions" ]]; then obtenu=fusion; elif (( code != 0 )); then obtenu=arret; else obtenu=attente; fi
  if [[ "$obtenu" == "$attendu" ]]; then echo "ok    $libelle"; else echo "ÉCHEC $libelle : attendu $attendu, obtenu $obtenu ($sortie)"; echecs=$((echecs+1)); fi
}

cas "demande prête : fusionnée" fusion
BRANCHE=fix/lien cas "branche fix/ : fusionnée" fusion
BRANCHE=attente/prix cas "branche attente/ : attend" attente
BRANCHE=main-copie cas "autre branche : attend" attente
DEPOT=inconnu/amr-site cas "fork : attend" attente
BROUILLON=true cas "brouillon : attend (texte nouveau à relire)" attente
ETIQUETTES="site,ne-pas-fusionner" cas "étiquette ne-pas-fusionner : attend" attente
CONTROLES="[$(controle 'Pages à jour et contrôles' failure)]" cas "contrôles du site rouges : attend" attente
CONTROLES="[$(controle 'Pages à jour et contrôles' success),$(controle 'Structural checks' failure)]" cas "autre contrôle rouge : attend" attente
CONTROLES="[$(controle 'Pages à jour et contrôles' '' in_progress)]" cas "contrôle en cours : attend" attente
CONTROLES="[$(controle 'Structural checks' success)]" cas "contrôle du site absent : attend" attente
CONTROLES="[$(controle 'Pages à jour et contrôles' success),$(controle 'Structural checks' '' queued)]" cas "autre contrôle pas encore fini : attend" attente
CONTROLES="[]" cas "aucun contrôle : attend" attente
FUSIONNABLE=false cas "conflit avec main : attend" attente
FUSIONNABLE=null cas "état pas encore calculé : attend" attente
NB=3 cas "liste de fichiers incomplète : attend" attente
FAUX_PANNE=/files cas "liste des fichiers illisible : arrêt sans fusion" arret
FAUX_PANNE=/compare/main...abc cas "comparaison avec main illisible : arrêt sans fusion" arret
RETARD=1 cas "branche en retard sur main : attend" attente
for chemin in .github/workflows/site.yml .GitHub/scripts/x.sh vercel.json LICENSE NOTICE CLAUDE.md \
    src/pages/fr/mentions-legales.html mentions-legales.html en/legal-notice.html \
    src/pages/fr/ia-agentique-droit-union.html en/agentic-ai-eu-law.html \
    pourquoi-autorisation-prospective.html src/pages/fr/pour-compliance-officers.html \
    assets/demo/demo.pem assets/demo/cle.key tools/signing_demo.py tools/check.py tools/indexnow.py \
    tools/build.py tools/zipfile.py tools/make_session_replay.py .gitignore .vercelignore \
    middleware.js api/x.js package.json 3f111576e7cf259743b4ec09e36af7b3.txt; do
  FICHIERS="src/data/facts.json
$chemin" cas "chemin réservé $chemin : attend" attente
done
FICHIERS="src/data/nouveau.json" ANCIENS="vercel.json" cas "renommage depuis vercel.json : attend" attente
FICHIERS="src/data/facts.json
index.html
en/index.html
src/pages/fr/index.html" cas "chiffres et pages générées : fusionnée" fusion

if (( echecs > 0 )); then echo "$echecs cas en échec"; exit 1; fi
echo "Tous les cas tiennent."
