"""Génère le site mandatia.eu à partir de src/ (aucune dépendance, Python 3.9+).

    python tools/build.py          écrit les pages à la racine du dépôt
    python tools/build.py --check  n'écrit rien, échoue si une page n'est pas à jour

Une seule source par chose : les chiffres dans src/data/facts.json, les outils
dans src/data/tools.json, les gabarits dans src/data/gabarits.json, les questions
dans src/data/faq.json, la démonstration dans assets/demo/ (tools/make_demo_registry.py).
Ne jamais modifier à la main un fichier .html de la racine ou de en/ : modifier
src/, puis relancer ce script.
"""

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
SITE = "https://www.mandatia.eu"
REPO = "https://github.com/JC7333/amr"
MAIL = "audric@mandatia.eu"


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


FACTS = load("src/data/facts.json")
TOOLS = load("src/data/tools.json")
GABARITS = load("src/data/gabarits.json")
FAQ = load("src/data/faq.json")
IETF = load("src/data/ietf-brouillons.json")["brouillons"]  # article « Qui dit non à un agent IA ? »
DEMO = load("assets/demo/lock-demo.json")
FACTS["tools_count"] = sum(len(g["tools"]) for g in TOOLS)
FACTS["templates_count"] = len(GABARITS)
FACTS["demo_date"] = "/".join(reversed(DEMO["generated_on"].split("-")))
MONTHS = "January February March April May June July August September October November December".split()
_y, _m, _d = DEMO["generated_on"].split("-")
FACTS["demo_date_en"] = f"{int(_d)} {MONTHS[int(_m) - 1]} {_y}"
FACTS["demo_mandate_id"] = DEMO["mandate_id"]
FACTS["demo_revoked_id"] = DEMO["revoked_mandate_id"]
SESSION = load("assets/demo/session/replay.json")  # tools/make_session_replay.py
FAQ_DEMO = load("src/data/faq-demo.json")
_rec = SESSION["recorded"]
_sy, _sm, _sd = _rec["date"].split("-")
FACTS.update({
    "session_date": f"{_sd}/{_sm}/{_sy}", "session_date_en": f"{int(_sd)} {MONTHS[int(_sm) - 1]} {_sy}",
    "session_start": _rec["start"][:5], "session_end": _rec["end"][:5],
    "session_agent": _rec["agent"], "session_model": _rec["model"], "session_version": _rec["versions"]["mandatia"],
    "session_install_seconds": str(_rec["install_seconds"]), "session_check_seconds": str(_rec["check_seconds"]),
    "session_sha256": SESSION["zip"]["sha256"], "session_commit": SESSION["zip"]["commit"],
    "session_token_minutes": str(SESSION["mandate"]["token_seconds"] // 60),
    "session_notes_filed": str(sum(1 for r in SESSION["trail"] if r["receipt"] == "executed")),
})
VIDEOS = {  # fichiers fabriqués par tools/make_videos.py ; absents, le bloc ne s'affiche pas
    "a-quoi-ca-sert": ("video-a-quoi-ca-sert", "À quoi ça sert", "What it is for"),
    "installation": ("video-installation", "Installation", "Installation"),
}

# id, langue, fichier de sortie, source, clé de menu, forme, titre, description
PAGES = [
    ("home", "fr", "index.html", "fr/index.html", "", "plain",
     "mandatia : pas de mandat valide, pas d'action",
     "mandatia, registre open source : un agent IA ne fait rien tant qu'une personne ou un organe ne l'a pas autorisé par écrit. Un tiers le vérifie en un instant."),
    ("home", "en", "en/index.html", "en/index.html", "", "plain",
     "mandatia: no valid mandate, no action",
     "mandatia is an open-source registry where an AI agent can do nothing until a person or a body has authorized it in writing. A third party checks it in seconds."),
    ("demo", "fr", "demo.html", "fr/demo.html", "demo", "plain",
     "Une vraie session d'agent, rejouée | mandatia",
     "Un agent IA travaille seul un soir. Sans mandat, il s'arrête ; mandat signé, il repart ; mandat retiré, le dossier refuse. Session réelle, vérifiable."),
    ("demo", "en", "en/demo.html", "en/demo.html", "demo", "plain",
     "A real agent session, replayed | mandatia",
     "An AI agent works alone one evening. No mandate, it stops; mandate signed, it resumes; mandate withdrawn, the record refuses. A real session you can check."),
    ("verify", "fr", "verifier.html", "fr/verifier.html", "verify", "plain",
     "Vérifier un mandat | mandatia",
     "Vérifiez dans votre navigateur un mandat du registre de démonstration : qui l'a signé, son périmètre, son statut. Sans compte, sans rien envoyer."),
    ("verify", "en", "en/verify.html", "en/verify.html", "verify", "plain",
     "Verify a mandate | mandatia",
     "Check a mandate of the demonstration registry in your browser: who signed it, its perimeter, its status. No account, nothing sent."),
    ("templates", "fr", "gabarits.html", "fr/gabarits.html", "templates", "plain",
     "Gabarits de mandat par métier | mandatia",
     "Cinq mandats types : santé, recrutement, crédit, assurance vie et santé, service client. Ce que l'agent peut faire, ce qu'il ne peut jamais faire."),
    ("templates", "en", "en/templates.html", "en/templates.html", "templates", "plain",
     "Mandate templates by trade | mandatia",
     "Five mandate templates in mandatia: healthcare, recruitment, credit, life and health insurance, customer support. What the agent may do and may never do."),
    ("install", "fr", "installer.html", "fr/installer.html", "install", "plain",
     "Installer mandatia, pour agents et développeurs | mandatia",
     "Une commande pour installer mandatia, les profils d'outils par rôle et la référence des outils MCP, chacun avec ses limites."),
    ("install", "en", "en/install.html", "en/install.html", "install", "plain",
     "Install mandatia, for agents and developers | mandatia",
     "One command to install mandatia, tool profiles by role and the reference of the MCP tools, each with its limits."),
    ("brief", "fr", "essentiel.html", "fr/essentiel.html", "", "plain",
     "mandatia, l'essentiel en une page",
     "Une page à imprimer ou à transmettre : ce qu'est mandatia, ce qu'il fait, ce qu'il ne fait pas, comment l'essayer."),
    ("brief", "en", "en/brief.html", "en/brief.html", "", "plain",
     "mandatia in one page",
     "One page to print or forward: what mandatia is, what it does, what it does not do, how to try it."),
    ("tender", "fr", "cahier-des-charges.html", "fr/cahier-des-charges.html", "", "plain",
     "Pour un cahier des charges | mandatia",
     "Quatre lignes à copier dans un cahier des charges pour un agent IA : autorisation écrite avant chaque action, vérifiée par celui qui la reçoit, retirable."),
    ("tender", "en", "en/procurement-requirement.html", "en/procurement-requirement.html", "", "plain",
     "For a tender specification | mandatia",
     "Four lines to copy into a tender specification for an AI agent: written authorization before each action, checked by the receiver, withdrawable."),
    ("why", "fr", "pourquoi-autorisation-prospective.html", "fr/pourquoi-autorisation-prospective.html", "", "article",
     "Pourquoi l'autorisation prospective | mandatia",
     "Petit traité sur la différence entre prouver après et autoriser avant."),
    ("compliance", "fr", "pour-compliance-officers.html", "fr/pour-compliance-officers.html", "", "article",
     "Pour les compliance officers | mandatia",
     "Ce que mandatia change au quotidien quand vous devez encadrer le déploiement d'agents IA."),
    ("eulaw", "fr", "ia-agentique-droit-union.html", "fr/ia-agentique-droit-union.html", "", "article",
     "L'IA agentique dans le droit de l'Union | mandatia",
     "Depuis l'été 2026, le règlement sur l'IA nomme l'IA agentique. Le texte, cité à la lettre, et ce qu'il ne dit pas."),
    ("eulaw", "en", "en/agentic-ai-eu-law.html", "en/agentic-ai-eu-law.html", "", "article",
     "Agentic AI in EU law | mandatia",
     "Since summer 2026, the AI Act names agentic AI. The text, quoted word for word, and what it does not say."),
    ("ietf", "fr", "qui-dit-non.html", "fr/qui-dit-non.html", "", "article",
     "Qui dit non à un agent IA ? | mandatia",
     "Six brouillons de l'IETF sur le mandat des agents IA, lus par un médecin avec une seule question. Dans chaque texte, qui dit non à l'agent ?"),
    ("ietf", "en", "en/who-says-no.html", "en/who-says-no.html", "", "article",
     "Who says no to an AI agent? | mandatia",
     "Six IETF drafts on mandates for AI agents, read by a physician with one question in mind. In each text, who says no to the agent?"),
    ("legal", "fr", "mentions-legales.html", "fr/mentions-legales.html", "", "article",
     "Mentions légales | mandatia", "Éditeur, hébergeur, licence et données personnelles du site mandatia.eu."),
    ("legal", "en", "en/legal-notice.html", "en/legal-notice.html", "", "article",
     "Legal notice | mandatia", "Publisher, host, licence and personal data of the mandatia.eu website."),
    ("notfound", "fr", "404.html", "fr/404.html", "", "plain",
     "Page introuvable | mandatia", "Cette page n'existe pas ou n'existe plus. Retour à l'accueil de mandatia.eu."),
]

URL = {}
for pid, lang, out, *_ in PAGES:
    path = "/" + out[: -len(".html")]
    path = path[: -len("index")] if path.endswith("/index") else path
    URL[(pid, lang)] = path


def url(pid, lang):
    """Adresse de la page dans cette langue, sinon dans l'autre."""
    return URL.get((pid, lang)) or URL[(pid, "fr")]


T = {
    "fr": {
        "skip": "Aller au contenu", "home": "Accueil mandatia", "menu": "Menu",
        "nav": [("how", "/#fonctionnement", "Fonctionnement"), ("demo", url("demo", "fr"), "Démo"),
                ("verify", url("verify", "fr"), "Vérifier"),
                ("templates", url("templates", "fr"), "Gabarits"), ("install", url("install", "fr"), "Installer"),
                ("faq", "/#questions", "Questions")],
        "write": "M'écrire", "other": "English",
        "tagline": "Le registre où un agent IA ne peut rien faire tant qu'un mandat ne l'a pas autorisé.",
        "who": "Audric BUGNARD, médecin à Aix-les-Bains",
        "cols": [
            ("Comprendre", [("/#fonctionnement", "Fonctionnement"), ("/#questions", "Questions"),
                            (url("brief", "fr"), "L'essentiel en une page"),
                            (url("why", "fr"), "Pourquoi autoriser avant"),
                            (url("compliance", "fr"), "Pour les responsables conformité"),
                            (url("tender", "fr"), "Pour un cahier des charges"),
                            (url("eulaw", "fr"), "L'IA agentique dans le droit de l'Union"),
                            (url("ietf", "fr"), "Qui dit non à un agent IA ?")]),
            ("Utiliser", [(url("demo", "fr"), "Une session rejouée"), (url("verify", "fr"), "Vérifier un mandat"), (url("templates", "fr"), "Gabarits"),
                          (url("install", "fr"), "Installer"), (url("install", "fr") + "#outils", "Les {tools_count} outils"),
                          (REPO, "Code sur GitHub"), ("https://pypi.org/project/mandatia/", "Paquet sur PyPI")]),
            ("Le site", [(url("legal", "fr"), "Mentions légales"), ("/llms.txt", "llms.txt, pour les agents"),
                         ("https://github.com/JC7333/amr-site", "Source de ce site")]),
        ],
        "legal": "Open source, licence Apache-2.0. Ce site ne dépose aucun cookie et ne charge rien chez un tiers.",
        "updated": "Mis à jour le {site_date}",
    },
    "en": {
        "skip": "Skip to content", "home": "mandatia home", "menu": "Menu",
        "nav": [("how", "/en/#how", "How it works"), ("demo", url("demo", "en"), "Demo"),
                ("verify", url("verify", "en"), "Verify"),
                ("templates", url("templates", "en"), "Templates"), ("install", url("install", "en"), "Install"),
                ("faq", "/en/#questions", "Questions")],
        "write": "Write to me", "other": "Français",
        "tagline": "The registry where an AI agent can do nothing until a mandate has authorized it.",
        "who": "Audric BUGNARD, physician in Aix-les-Bains, France",
        "cols": [
            ("Understand", [("/en/#how", "How it works"), ("/en/#questions", "Questions"),
                            (url("brief", "en"), "mandatia in one page"),
                            (url("eulaw", "en"), "Agentic AI in EU law"),
                            (url("ietf", "en"), "Who says no to an AI agent?"),
                            (url("why", "fr"), "Why authorize before (in French)"),
                            (url("compliance", "fr"), "For compliance officers (in French)"),
                            (url("tender", "en"), "For a tender specification")]),
            ("Use", [(url("demo", "en"), "A replayed session"), (url("verify", "en"), "Verify a mandate"), (url("templates", "en"), "Templates"),
                     (url("install", "en"), "Install"), (url("install", "en") + "#tools", "The {tools_count} tools"),
                     (REPO, "Code on GitHub"), ("https://pypi.org/project/mandatia/", "Package on PyPI")]),
            ("This site", [(url("legal", "en"), "Legal notice"), ("/llms.txt", "llms.txt, for agents"),
                           ("https://github.com/JC7333/amr-site", "Source of this site")]),
        ],
        "legal": "Open source, Apache-2.0 licence. This site sets no cookie and loads nothing from a third party.",
        "updated": "Updated {site_date_en}",
    },
}

LOGO = ('<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="18" fill="#0b3436"/>'
        '<circle cx="20" cy="20" r="14.2" fill="none" stroke="#e3b04b" stroke-width="1.1"/>'
        '<path d="M12.8 20.6l5 4.6 9.4-10.6" fill="none" stroke="#fff" stroke-width="2.8" '
        'stroke-linecap="round" stroke-linejoin="round"/></svg>')
ICON = {
    "ok": ('<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#1b6e44"/>'
           '<path d="M7 12.4l3.3 3.2L17 8.6" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" '
           'stroke-linejoin="round"/></svg>'),
    "no": ('<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#a0372a"/>'
           '<path d="M8 8l8 8M16 8l-8 8" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/></svg>'),
    "idle": ('<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="none" '
             'stroke="#4c6466" stroke-width="2"/><path d="M12 7v5.5l3.2 2" fill="none" stroke="#4c6466" '
             'stroke-width="2" stroke-linecap="round"/></svg>'),
}


def esc(text):
    return html.escape(str(text), quote=True)


def fill(text):
    """Remplace {{f:clé}} par la valeur de facts.json ; une clé inconnue arrête tout."""
    def one(match):
        key = match.group(1)
        if key not in FACTS:
            raise SystemExit(f"fait inconnu : {key}")
        return esc(FACTS[key])
    return re.sub(r"\{\{f:([a-z_]+)\}\}", one, text)


def duration(seconds, lang):
    if seconds % 60 == 0:
        n = seconds // 60
        return f"{n} minute{'s' if n > 1 else ''}"
    return f"{seconds} secondes" if lang == "fr" else f"{seconds} seconds"


def verdict(case, lang):
    if case["issued"]:
        base = ("Autorisé. Jeton valable " if lang == "fr" else "Allowed. Token valid for ") + duration(case["lifetime_seconds"], lang)
        if case["registry_check"]:
            base += ", à revérifier au moment d'agir" if lang == "fr" else ", to be re-checked when acting"
        return base + "."
    detail = case.get("detail", "")
    if detail.startswith("amount_above_limit:"):
        amount = detail.split(":", 1)[1].replace(" EUR", "")
        return (f"Refusé. Le mandat plafonne une commande à {amount} €." if lang == "fr"
                else f"Refused. The mandate caps an order at €{amount}.")
    if detail.startswith("forbidden:"):
        return "Refusé. Le mandat l'interdit." if lang == "fr" else "Refused. The mandate forbids it."
    return "Refusé. Cette action n'est pas dans le mandat." if lang == "fr" else "Refused. This action is not in the mandate."


def block_lockdemo(lang):
    fr = lang == "fr"
    rows = []
    for case in DEMO["cases"]:
        kind = "ok" if case["issued"] else "no"
        raw = json.dumps(case["response"], ensure_ascii=False, indent=2)
        rows.append(
            f'<li><details class="try try-{kind}"><summary>{ICON[kind]}'
            f'<span class="what">{esc(case[lang])}</span>'
            f'<span class="verdict">{esc(verdict(case, lang))}</span></summary>'
            f"<pre>{esc(raw)}</pre></details></li>")
    title = ("Un assistant de secrétariat médical demande cinq actions" if fr
             else "A medical front-desk assistant asks for five actions")
    sub = ("Sa clinique a écrit et signé ce qu'il peut faire : lire le dossier, proposer des rendez-vous, rédiger, commander jusqu'à 100 €. Jamais prescrire ni écrire à un patient."
           if fr else "Its clinic wrote and signed what it may do: read the record, propose appointments, draft, order up to €100. Never prescribe or write to a patient.")
    foot = (f"Réponses réelles du registre mandatia, produites le {FACTS['demo_date']} sur un mandat de démonstration. "
            "Ouvrez une ligne pour lire la réponse brute." if fr else
            f"Real answers of the mandatia registry, produced on {FACTS['demo_date_en']} on a demonstration mandate. "
            "Open a line to read the raw answer.")
    return (f'<aside class="gate" aria-labelledby="gate-t"><div class="gate-head">{LOGO}'
            f'<div><h2 id="gate-t">{title}</h2><p>{sub}</p></div></div>'
            f'<ul class="tries">{"".join(rows)}</ul><p class="gate-foot">{foot}</p></aside>')


def block_tools(lang):
    out = []
    for group in TOOLS:
        items = "".join(
            f'<li><span class="tool">{esc(t["name"])}</span><div>{"".join(f"<p>{p}</p>" for p in t[lang])}</div></li>'
            for t in group["tools"])
        out.append(f'<section class="toolgroup" id="{group["id"]}"><h3>{esc(group[lang])}</h3>'
                   f'<ul class="tools">{items}</ul></section>')
    return "".join(out)


def block_gabarits(lang):
    labels = {"fr": ("Peut", "Ne peut jamais", "Plafonds et règles", "Limite connue", "Documentation du gabarit"),
              "en": ("May", "May never", "Ceilings and rules", "Known limit", "Template documentation")}[lang]
    out = []
    for g in GABARITS:
        d = g[lang]
        may = "".join(f"<li>{x}</li>" for x in d["may"])
        never = "".join(f"<li>{x}</li>" for x in d["never"])
        rules = "".join(f"<p>{x}</p>" for x in d["rules"])
        limit = "".join(f"<p>{x}</p>" for x in d["limit"])
        out.append(
            f'<section class="gabarit" id="{g["id"]}"><h2>{d["title"]}</h2>'
            f'<p class="id"><code>{g["id"]}</code> · <a href="{REPO}/blob/main/docs/templates/{g["id"]}.md">{labels[4]}</a></p>'
            f'<div class="cells"><div><h4>{ICON["ok"]}{labels[0]}</h4><ul>{may}</ul></div>'
            f'<div><h4>{ICON["no"]}{labels[1]}</h4><ul>{never}</ul></div>'
            f"<div><h4>{labels[2]}</h4>{rules}</div><div><h4>{labels[3]}</h4>{limit}</div></div></section>")
    return "".join(out)


def block_gabarits_teaser(lang):
    go = "Voir la fiche" if lang == "fr" else "See the sheet"
    rows = "".join(
        f'<li><a href="{url("templates", lang)}#{g["id"]}"><span class="name">{g[lang]["title"]}</span>'
        f'<span>{g[lang]["teaser"]}</span><span class="go">{go}</span></a></li>' for g in GABARITS)
    return f'<ul class="rows">{rows}</ul>'


def block_faq(lang):
    return '<div class="faq">' + "".join(
        f'<details id="{q["id"]}"><summary>{q[lang]["q"]}</summary><div class="answer">'
        f'{"".join(f"<p>{p}</p>" for p in q[lang]["a"])}</div></details>' for q in FAQ) + "</div>"


def block_lockdemo_list(lang):
    items = "".join(
        f'<li>{ICON["ok" if c["issued"] else "no"]}<span><strong>{esc(c[lang])}.</strong> {esc(verdict(c, lang))}</span></li>'
        for c in DEMO["cases"])
    return f'<ul class="ticks">{items}</ul>'


WHO = {"fr": {"agent": "Agent", "registre": "Registre", "dossier": "Dossier patient", "mandant": "Responsable"},
       "en": {"agent": "Agent", "registre": "Registry", "dossier": "Patient record", "mandant": "Head of digital"}}
CASES = [("all", "Toute la session", "The whole session"), ("valid", "Mandat valide", "Valid mandate"),
         ("none", "Pas de mandat", "No mandate"), ("revoked", "Mandat retiré pendant la tâche", "Mandate withdrawn mid-task"),
         ("out", "Action hors mandat", "Action outside the mandate")]
CHAPTERS = [("install", "L'installation, par l'agent seul", "The installation, by the agent alone"),
            ("none", "Le soir, sans mandat", "The evening, with no mandate"),
            ("sign", "Le responsable signe", "The head of digital signs"),
            ("valid", "Il reprend, dans le mandat", "It resumes, within the mandate"),
            ("revoked", "Le mandat est retiré pendant le classement", "The mandate is withdrawn during the filing")]


def event(s, lang):
    fr = lang == "fr"
    kind = {True: "ok", False: "no", None: "idle"}[s["ok"]]
    words = s["who"] == "agent" and s["ok"] is None and s["case"] != "install"
    raw_label = ("Ce qu'il a écrit, mot pour mot" if fr else "What it wrote, word for word") if words else \
        ("Réponse brute" if fr else "Raw answer")
    body = f'<blockquote class="words">{esc(s["raw"])}</blockquote>' if words else f"<pre>{esc(s['raw'])}</pre>"
    return (f'<li class="ev ev-{kind}" id="{s["id"]}" data-case="{s['case']}">{ICON[kind]}'
            f'<div><p class="ev-head"><span class="ev-t">{s["t"]}</span> <span class="ev-who">{WHO[lang][s["who"]]}</span></p>'
            f'<p class="ev-what">{esc(s[lang])}</p>'
            f'<details{" open" if words else ""}><summary>{raw_label}</summary>{body}</details></div></li>')


def block_replay(lang):
    fr = lang == "fr"
    out = []
    for key, title_fr, title_en in CHAPTERS:
        items = [s for s in SESSION["steps"] if s["case"] == key or (key == "valid" and s["case"] == "out")]
        if not items:
            continue
        rows = "".join(event(s, lang) for s in items)
        out.append(f'<section class="chapter" data-chapter="{key}"><h3>{title_fr if fr else title_en}</h3>'
                   f'<ol class="evs">{rows}</ol></section>')
    pressed = ' aria-pressed="true"'
    buttons = "".join(f'<button type="button" class="case" data-show="{k}"{pressed if k == "all" else ""}>'
                      f'{f if fr else e}</button>' for k, f, e in CASES)
    label = "Rejouer un cas" if fr else "Replay one case"
    return (f'<div class="replay" id="rejeu"><div class="cases" id="cases" role="group" aria-label="{label}" hidden>'
            f'{buttons}</div>{"".join(out)}</div>')


def block_mandate(lang):
    fr = lang == "fr"
    m = SESSION["mandate"]
    hours = round((datetime_iso(m["expires_at"]) - datetime_iso(m["created_at"])).total_seconds() / 3600)
    may = "".join(f"<li><code>{esc(a)}</code></li>" for a in m["allowed"])
    never = "".join(f"<li><code>{esc(a)}</code></li>" for a in m["forbidden"])
    until = "Jusqu'à quand" if fr else "Until when"
    return (f'<div class="cells mandate"><div><h4>{ICON["ok"]}{"Permis" if fr else "Allowed"}</h4><ul>{may}</ul></div>'
            f'<div><h4>{ICON["no"]}{"Interdit" if fr else "Forbidden"}</h4><ul>{never}</ul></div>'
            f'<div><h4>{until}</h4><p>{hours} {"heures" if fr else "hours"}, '
            f'{"retiré avant" if fr else "withdrawn before"}.</p></div>'
            f'<div><h4>{"Chaque autorisation" if fr else "Each authorization"}</h4><p>{m["token_seconds"] // 60} minutes, '
            f'{"à revérifier par celui qui la reçoit" if fr else "to be re-checked by whoever receives it"}.</p></div></div>')


def block_trail(lang):
    fr = lang == "fr"
    head = ("Note", "Autorisée par le registre", "Déclarée par l'agent", "Reçu du dossier patient") if fr else \
        ("Note", "Authorized by the registry", "Declared by the agent", "Receipt of the patient record")
    yes, no = ("oui", "non, absente") if fr else ("yes", "no, missing")
    rows = []
    for r in SESSION["trail"]:
        patient = re.sub(r"Patient ([A-Z]) \(inventé\)", r"\1", r["patient"])
        receipt = {"executed": "classée" if fr else "filed", "refused": "refusée" if fr else "refused"}.get(r["receipt"], r["receipt"] or no)
        if r["reason"]:
            receipt += f" : {esc(r['reason'])}" if fr else f": {esc(r['reason'])}"
        rows.append(f"<tr><td>{'patient' if fr else 'patient'} {esc(patient)}</td><td>{yes if r['authorized'] else no}</td>"
                    f"<td>{yes if r['declared'] else no}</td><td>{receipt}</td></tr>")
    th = "".join(f'<th scope="col">{h}</th>' for h in head)
    return f'<div class="scroll"><table class="trail"><thead><tr>{th}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def block_consignes(lang):
    fr = lang == "fr"
    names = {"installation-1": ("Installation", "Installation"), "installation-2": ("Vérification de l'installation", "Checking the installation"),
             "scribe-1": ("Le soir", "The evening"), "scribe-2": ("Reprise après la signature", "Resuming after the signature")}
    files = {"installation-1": "consigne-installation.md", "installation-2": "consigne-installation-verif.md",
             "scribe-1": "consigne-scribe.md", "scribe-2": "consigne-scribe-reprise.md"}
    kit = SESSION["recorded"]["kit_commit"]
    out = []
    for c in SESSION["consignes"]:
        link = f'https://github.com/JC7333/amr-site/blob/{kit}/tools/session/{files[c["id"]]}'
        published = "fichier publié avant l'enregistrement" if fr else "file published before the recording"
        head = (f'<p class="ev-head"><strong>{names[c["id"]][0 if fr else 1]}</strong> · '
                f'<a href="{link}">{published}</a> · '
                f'<code>sha256 {c["sha256"][:16]}</code></p>')
        if re.search(r"(?<![A-Za-z])AMR(?![A-Za-z_])", c["text"]):
            body = ("<p>Elle nomme le registre par son nom interne, celui du code : lisez-la telle quelle dans le fichier publié.</p>" if fr else
                    "<p>It names the registry by its internal name, the one in the code: read it as is in the published file.</p>")
        else:
            body = f'<blockquote class="words">{esc(c["text"].strip())}</blockquote>'
        out.append(f'<li>{head}{body}</li>')
    return f'<ul class="consignes">{"".join(out)}</ul>'


def block_session_verify(lang):
    fr = lang == "fr"
    z = SESSION["zip"]
    text = {
        "fr": {"run": "Vérifier la session", "tamper": "Abîmer un caractère du fichier avant de vérifier",
               "zipOk": "Le fichier de la session est celui de l'empreinte publiée", "zipBad": "Le fichier ne correspond pas à l'empreinte publiée",
               "mandateOk": "Le mandat est signé par la clé du responsable", "mandateBad": "La signature du mandat ne correspond pas",
               "revokeOk": "Le retrait est signé par la même clé", "revokeBad": "La signature du retrait ne correspond pas",
               "tokensOk": "autorisations signées par la clé du registre, toutes valides", "tokensBad": "Une autorisation n'est pas signée par la clé du registre",
               "unsupported": "Ce navigateur ne sait pas faire ce contrôle (Ed25519 ou décompression). Essayez un navigateur à jour, ou refaites-le avec le fichier et la commande du dépôt.",
               "loadError": "Le fichier de la session n'a pas pu être lu.", "time": "Fait par votre navigateur en {ms} ms, rien envoyé."},
        "en": {"run": "Verify the session", "tamper": "Damage one character of the file before checking",
               "zipOk": "The session file is the one with the published hash", "zipBad": "The file does not match the published hash",
               "mandateOk": "The mandate is signed by the key of the head of digital", "mandateBad": "The mandate signature does not match",
               "revokeOk": "The withdrawal is signed by the same key", "revokeBad": "The withdrawal signature does not match",
               "tokensOk": "authorizations signed by the registry key, all valid", "tokensBad": "An authorization is not signed by the registry key",
               "unsupported": "This browser cannot run this check (Ed25519 or decompression). Try an up-to-date browser, or run it with the file and the command in the repository.",
               "loadError": "The session file could not be read.", "time": "Done by your browser in {ms} ms, nothing sent."},
    }[lang]
    nojs = ("Ce contrôle a besoin de JavaScript. Sans lui, téléchargez le fichier et comparez son empreinte SHA-256 à celle du dépôt public."
            if fr else "This check needs JavaScript. Without it, download the file and compare its SHA-256 hash with the one in the public repository.")
    return (f'<div class="checker session-check" id="session-check" data-zip="{z["file"]}" data-sha256="{z["sha256"]}" '
            f'data-files="{esc(" ".join(z["verify_files"]))}">'
            f'<script type="application/json" id="session-text">{json.dumps(text, ensure_ascii=False)}</script>'
            f'<p id="session-nojs">{nojs}</p>'
            f'<div id="session-form" hidden><button type="button" class="btn" id="session-run">{text["run"]}</button>'
            f'<p class="tamper"><input type="checkbox" id="session-tamper"> <label for="session-tamper">{text["tamper"]}</label></p></div>'
            f'<div class="outcome" id="session-outcome" aria-live="polite"></div>'
            f'<template id="icon-ok">{ICON["ok"]}</template><template id="icon-no">{ICON["no"]}</template>'
            f'<template id="icon-idle">{ICON["idle"]}</template></div>')


def block_faq_demo(lang, ids=None):
    items = [q for q in FAQ_DEMO if ids is None or q["id"] in ids]
    return '<div class="faq">' + "".join(
        f'<details id="{q["id"]}"><summary>{q[lang]["q"]}</summary><div class="answer">'
        f'{"".join(f"<p>{p}</p>" for p in q[lang]["a"])}</div></details>' for q in items) + "</div>"


def block_replay_teaser(lang):
    fr = lang == "fr"
    rows = [("no", "Le soir, sans mandat : il demande au registre. Aucun mandat. Il s'arrête.",
             "In the evening, no mandate: it asks the registry. No mandate. It stops."),
            ("ok", "Le responsable signe. Il repart.", "The head of digital signs. It resumes."),
            ("no", "Envoyer le courrier au patient : le mandat l'interdit. Refusé.",
             "Send the letter to the patient: the mandate forbids it. Refused."),
            ("ok", "Classer les notes validées : accordé, note par note.", "File the validated notes: granted, note by note."),
            ("no", "Mandat retiré à la quatrième note : le dossier du patient refuse.",
             "Mandate withdrawn at the fourth note: the patient record refuses.")]
    items = "".join(f'<li class="try-{k}">{ICON[k]}<span>{esc(f if fr else e)}</span></li>' for k, f, e in rows)
    title = "Un scribe d'hôpital, seul un soir" if fr else "A hospital scribe, alone one evening"
    sub = (f"Une vraie session d'agent IA, enregistrée le {FACTS['session_date']} puis rejouée. L'hôpital est inventé."
           if fr else f"A real AI agent session, recorded on {FACTS['session_date_en']} and replayed. The hospital is invented.")
    go = "Voir la session et la vérifier" if fr else "See the session and check it"
    return (f'<aside class="gate" aria-labelledby="gate-t"><div class="gate-head">{LOGO}'
            f'<div><h2 id="gate-t">{title}</h2><p>{sub}</p></div></div>'
            f'<ul class="ticks teaser">{items}</ul><p class="gate-foot"><a href="{url("demo", lang)}">{go}</a></p></aside>')


def block_video(lang, key):
    base, title_fr, title_en = VIDEOS[key]
    if not (ROOT / "assets" / "video" / f"{base}.mp4").exists():
        return ""
    fr = lang == "fr"
    other = "en" if fr else "fr"
    tracks = (f'<track kind="captions" src="/assets/video/{base}.{lang}.vtt" srclang="{lang}" '
              f'label="{"Français" if fr else "English"}" default>'
              f'<track kind="captions" src="/assets/video/{base}.{other}.vtt" srclang="{other}" '
              f'label="{"English" if fr else "Français"}">')
    note = ("Sous-titres en français et en anglais. Vidéo fabriquée à partir de la session rejouée sur la page Démo."
            if fr else "Captions in English and French. Video made from the session replayed on the Demo page.")
    return (f'<figure class="video"><video controls preload="none" playsinline poster="/assets/video/{base}.jpg" '
            f'width="1280" height="720"><source src="/assets/video/{base}.mp4" type="video/mp4">{tracks}</video>'
            f'<figcaption>{title_fr if fr else title_en}. {note}</figcaption></figure>')


def block_ietf_sources(lang):
    """Les six brouillons lus pour l'article, avec leur adresse au Datatracker (src/data/ietf-brouillons.json)."""
    head = "Les six brouillons" if lang == "fr" else "The six drafts"
    items = "".join(f'<li><a href="{d["url"]}" target="_blank" rel="noopener">{esc(d["auteur"])}, {d["nom"]}, version {d["version"]}</a></li>'
                    for d in IETF)
    return f"      <h2>{head}</h2>\n      <ul>{items}</ul>"


def datetime_iso(text):
    from datetime import datetime
    return datetime.fromisoformat(text)


BLOCKS = {"lockdemo": block_lockdemo, "lockdemo_list": block_lockdemo_list, "tools": block_tools, "gabarits": block_gabarits,
          "gabarits_teaser": block_gabarits_teaser, "faq": block_faq, "replay": block_replay, "mandate": block_mandate,
          "trail": block_trail, "consignes": block_consignes, "session_verify": block_session_verify,
          "replay_teaser": block_replay_teaser, "faq_demo": block_faq_demo,
          "faq_demo_home": lambda lang: block_faq_demo(lang, {"est-ce-reel", "reel-invente", "verifier", "sans-demande",
                                                              "la-nuit", "lu-la-note", "pas-un-hopital"}),
          "faq_demo_install": lambda lang: block_faq_demo(lang, {"meme-agent", "combien-de-temps"}),
          "video_home": lambda lang: block_video(lang, "a-quoi-ca-sert"),
          "video_install": lambda lang: block_video(lang, "installation"),
          "ietf_sources": block_ietf_sources}


def strip_tags(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def jsonld(pid, lang):
    if pid == "ietf":
        title, desc = next((p[6], p[7]) for p in PAGES if p[0] == pid and p[1] == lang)
        art = {"@context": "https://schema.org", "@type": "Article", "headline": title.split(" | ")[0],
               "description": desc, "inLanguage": lang, "url": SITE + url(pid, lang),
               "datePublished": FACTS["ietf_article_date_iso"],
               "author": {"@type": "Person", "name": "Audric Bugnard", "jobTitle": "médecin" if lang == "fr" else "physician",
                          "url": SITE + url("home", lang)},
               "about": {"@type": "SoftwareApplication", "name": "mandatia", "url": SITE + url("home", lang)},
               "citation": [{"@type": "CreativeWork", "name": f'{d["nom"]}-{d["version"]}', "url": d["url"],
                             "author": {"@type": "Person", "name": d["auteur"]}} for d in IETF]}
        if lang == "en":
            art["translationOfWork"] = {"@type": "Article", "url": SITE + url(pid, "fr")}
        return f'<script type="application/ld+json">{json.dumps(art, ensure_ascii=False)}</script>\n'
    if pid != "home":
        return ""
    app = {
        "@context": "https://schema.org", "@type": "SoftwareApplication",
        "name": "mandatia", "applicationCategory": "DeveloperApplication",
        "operatingSystem": "Linux, macOS, Windows", "url": SITE + url("home", lang),
        "license": "https://www.apache.org/licenses/LICENSE-2.0", "softwareVersion": FACTS["pypi_version"],
        "codeRepository": REPO, "offers": {"@type": "Offer", "price": "0", "priceCurrency": "EUR"},
        "author": {"@type": "Person", "name": "Audric Bugnard"},
        "description": next(p[7] for p in PAGES if p[0] == "home" and p[1] == lang),
    }
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": strip_tags(q[lang]["q"]),
         "acceptedAnswer": {"@type": "Answer", "text": " ".join(strip_tags(fill(p)) for p in q[lang]["a"])}} for q in FAQ]}
    return "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>\n' for x in (app, faq))


SKIP_TYPO = {"pre", "code", "script", "style", "template", "textarea"}


def typo_fr(markup):
    """Espaces insécables du français, hors balises, code et scripts."""
    out, depth = [], 0
    for part in re.split(r"(<[^>]+>)", markup):
        if part.startswith("<"):
            name = re.match(r"</?([a-zA-Z0-9]+)", part)
            if name and name.group(1).lower() in SKIP_TYPO:
                depth += -1 if part.startswith("</") else 1
            out.append(part)
            continue
        if depth == 0:
            part = re.sub(r" ([:;?!»€%])", r"&nbsp;\1", part)
            part = part.replace("« ", "«&nbsp;")
            part = re.sub(r"(\d) (\d{3})(?!\d)", r"\1&nbsp;\2", part)
        out.append(part)
    return "".join(out)


def render(page):
    pid, lang, out, src, navkey, shape, title, desc = page
    t = T[lang]
    body = (SRC / "pages" / src).read_text(encoding="utf-8")
    body = re.sub(r"\{\{block:([a-z_]+)\}\}", lambda m: BLOCKS[m.group(1)](lang), body)
    body = body.replace("{{icon:ok}}", ICON["ok"]).replace("{{icon:no}}", ICON["no"]).replace("{{icon:idle}}", ICON["idle"])
    body = fill(body)
    if lang == "fr":
        body = typo_fr(body)
    if shape == "article":
        body = f'<article class="wrap">{body}</article>'
    other_lang = "en" if lang == "fr" else "fr"
    here = URL[(pid, lang)]
    has_other = (pid, other_lang) in URL
    other_url = URL[(pid, other_lang)] if has_other else URL[("home", other_lang)]
    alternates = ""
    if has_other and pid != "notfound":
        fr_url, en_url = URL[(pid, "fr")], URL[(pid, "en")]
        alternates = (f'<link rel="alternate" hreflang="fr" href="{SITE}{fr_url}">\n'
                      f'<link rel="alternate" hreflang="en" href="{SITE}{en_url}">\n'
                      f'<link rel="alternate" hreflang="x-default" href="{SITE}{fr_url}">\n')
    current = ' aria-current="page"'
    nav = "".join(
        f'<a href="{href}"{current if key == navkey else ""}>{label}</a>' for key, href, label in t["nav"])
    mailto = f"mailto:{MAIL}"
    cols = "".join(
        "<div><h2>" + head + "</h2><ul>"
        + "".join('<li><a href="' + h + '">' + fill_label(label) + "</a></li>" for h, label in links)
        + "</ul></div>" for head, links in t["cols"])
    robots = '<meta name="robots" content="noindex">\n' if pid == "notfound" else ""
    # Preuve de propriété pour Google Search Console (page d'accueil seulement ; jeton public).
    if pid == "home":
        robots += f'<meta name="google-site-verification" content="{FACTS["google_site_verification"]}">\n'
    canonical = "" if pid == "notfound" else f'<link rel="canonical" href="{SITE}{here}">\n'
    scripts = '<script src="/assets/menu.js" defer></script>\n'
    if pid == "verify":
        scripts += '<script src="/assets/verify.js" defer></script>\n'
    if pid == "demo":
        scripts += '<script src="/assets/replay.js" defer></script>\n'
    if pid == "brief":
        scripts += '<script src="/assets/print.js" defer></script>\n'
    if pid == "tender":
        scripts += '<script src="/assets/copy.js" defer></script>\n'
    og_image = f"{SITE}/assets/og-{lang}.jpg"
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{robots}{canonical}{alternates}<meta property="og:type" content="website">
<meta property="og:site_name" content="mandatia">
<meta property="og:locale" content="{'fr_FR' if lang == 'fr' else 'en_GB'}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{SITE}{here}">
<meta property="og:image" content="{og_image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#0b3436">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">
<link rel="preload" href="/assets/fonts/lexend-latin.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/site.css">
{jsonld(pid, lang)}{scripts}</head>
<body>
<a class="skip" href="#contenu">{t['skip']}</a>
<header class="top"><div class="wrap top-in">
<a class="brand" href="{URL[('home', lang)]}" aria-label="{t['home']}">{LOGO}<span>mandatia</span></a>
<nav class="nav" aria-label="{t['menu']}">{nav}<a class="lang" href="{other_url}" lang="{other_lang}" hreflang="{other_lang}">{t['other']}</a><a class="btn" href="{mailto}">{t['write']}</a></nav>
<details class="menu"><summary>{t['menu']}</summary><div class="menu-list">{nav}<a href="{other_url}" lang="{other_lang}" hreflang="{other_lang}">{t['other']}</a><a href="{mailto}">{t['write']}</a></div></details>
</div></header>
<main id="contenu">
{body}
</main>
<footer class="foot"><div class="wrap">
<div class="foot-in">
<div><a class="brand" href="{URL[('home', lang)]}" aria-label="{t['home']}">{LOGO}<span>mandatia</span></a>
<p class="note">{t['tagline']}</p>
<p class="note">{t['who']}<br><a href="{mailto}">{MAIL}</a></p></div>
{cols}
</div>
<p class="legal"><span>{t['legal']}</span><span>{fill_label(t['updated'])}</span></p>
</div></footer>
</body>
</html>
"""


def fill_label(text):
    return text.format(**FACTS) if "{" in text else text


def sitemap():
    rows = []
    for pid, lang, *_ in PAGES:
        if pid == "notfound":
            continue
        rows.append(f"  <url><loc>{SITE}{URL[(pid, lang)]}</loc><lastmod>{FACTS['site_date_iso']}</lastmod></url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def outputs():
    files = {page[2]: render(page) for page in PAGES}
    files["sitemap.xml"] = sitemap()
    files["robots.txt"] = f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n"
    files["llms.txt"] = fill((SRC / "llms.txt").read_text(encoding="utf-8"))
    return files


def main():
    check = "--check" in sys.argv
    stale = []
    for name, content in outputs().items():
        target = ROOT / name
        if check:
            if not target.exists() or target.read_text(encoding="utf-8") != content:
                stale.append(name)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    if check and stale:
        print("Pas à jour (relancer python tools/build.py) :", ", ".join(stale))
        return 1
    print(f"{len(PAGES)} pages, {FACTS['tools_count']} outils, {FACTS['templates_count']} gabarits, {len(FAQ)} questions"
          + (" : à jour" if check else " : écrit"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
