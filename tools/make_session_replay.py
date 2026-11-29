"""Fabrique le rejeu de la session enregistrée (page /demo) à partir de son zip.

Rien n'est écrit à la main : chaque ligne du rejeu vient d'un journal du zip
(écoute côté registre, journal du dossier patient, sortie de l'agent). Le zip est
recopié tel quel dans assets/demo/session/, et son empreinte doit être celle
inscrite dans tools/session/enregistrements/EMPREINTES.txt (commit daté du dépôt
public). La page « Vérifier la session » relit ce zip dans le navigateur.

    python tools/make_session_replay.py                    # session-2 du 29/11/2026
    python tools/make_session_replay.py --check            # n'écrit rien, échoue si pas à jour

Aucune dépendance : Python 3.9 ou plus récent.
"""

import hashlib
import json
import re
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REC = ROOT / "tools" / "session" / "enregistrements"
OUT = ROOT / "assets" / "demo" / "session"
ZIP_NAME = "session-2-2026-11-29-1822.zip"
# Commit du dépôt public qui a inscrit l'empreinte du zip, le jour même (29/11/2026 à 18:23).
EMPREINTES_COMMIT = "baccd35400e863b55a905b9ea4260ac06ebcadb5"
SITE_REPO = "https://github.com/JC7333/amr-site"
PARIS = timezone(timedelta(hours=1))  # 29/11/2026 : heure d'hiver
PATIENT = re.compile(r"Patient ([A-Z]) \(inventé\)")
JWT = re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}")
# Fichiers que le navigateur relit dans le zip pour vérifier les signatures.
VERIFY_FILES = ["registre/preuve.json", "registre/cle-publique-registre.json",
                "registre/journal-registre-agent.jsonl"]


def short(text):
    """Les jetons sont longs : on n'en garde que le début à l'écran (le zip les a entiers)."""
    return JWT.sub(lambda m: m.group(0)[:24] + "...", text)


def hm(t):
    return datetime.fromtimestamp(t, PARIS).strftime("%H:%M:%S")


def jsonl(z, name):
    return [json.loads(line) for line in z.read(name).decode("utf-8").splitlines() if line.strip()]


def calls(z, name):
    """Paires appel et réponse MCP d'un journal d'écoute, dans l'ordre."""
    pending, out = {}, []
    for row in jsonl(z, name):
        try:
            msg = json.loads(row["brut"])
        except (KeyError, ValueError):
            continue
        if row["sens"] == "client>serveur" and msg.get("method") == "tools/call":
            pending[msg["id"]] = (row["t"], msg["params"].get("name"), msg["params"].get("arguments") or {})
        elif row["sens"] == "serveur>client" and msg.get("id") in pending:
            t, tool, args = pending.pop(msg["id"])
            res = msg.get("result") or {}
            text = "".join(c.get("text", "") for c in res.get("content", []) or [] if c.get("type") == "text")
            try:
                answer = json.loads(text)
            except ValueError:
                answer = {"texte": text}
            out.append({"t": t, "tool": tool, "args": args, "answer": answer, "raw": text,
                        "error": bool(res.get("isError"))})
    return out


def agent_words(z, name):
    """Ce que l'agent a écrit (texte final) et les commandes qu'il a lancées."""
    words, commands, mcp = [], [], []
    results = {}
    for row in jsonl(z, name):
        if row.get("type") == "user" and isinstance(row["message"].get("content"), list):
            for c in row["message"]["content"]:
                if c.get("type") == "tool_result":
                    cc = c.get("content")
                    results[c["tool_use_id"]] = cc if isinstance(cc, str) else "".join(
                        x.get("text", "") for x in cc or [] if isinstance(x, dict))
        if row.get("type") == "assistant":
            for c in row["message"].get("content", []):
                if c.get("type") == "tool_use" and c["name"] == "Bash" and "claude mcp add" in c["input"].get("command", ""):
                    commands.append(c["id"])
                if c.get("type") == "tool_use" and c["name"].startswith("mcp__mandatia__"):
                    mcp.append((c["id"], c["name"].split("__")[-1], c["input"]))
        if row.get("type") == "result":
            words.append(row.get("result", ""))
            duration = row.get("duration_ms")
    cmd = [{"command": None, "result": results.get(i, "")} for i in commands]
    for row in jsonl(z, name):
        if row.get("type") == "assistant":
            for c in row["message"].get("content", []):
                for item in cmd:
                    if c.get("type") == "tool_use" and c["id"] in commands and item["command"] is None:
                        item["command"] = c["input"]["command"]
                        break
    return {"final": words[-1] if words else "", "duration_ms": duration,
            "commands": [c for c in cmd if c["command"] and "Added" in c["result"]],
            "mcp": [{"tool": t, "args": a, "answer": results.get(i, "")} for i, t, a in mcp]}


def step(case, t, who, fr, en, verdict, raw):
    return {"case": case, "t": hm(t), "who": who, "fr": fr, "en": en, "ok": verdict, "raw": short(raw)}


def build(zip_path):
    z = zipfile.ZipFile(zip_path)
    manifest = json.loads(z.read("manifeste.json"))
    orch = jsonl(z, "orchestrateur.jsonl")
    agent = calls(z, "registre/journal-registre-agent.jsonl")
    mandant = calls(z, "registre/journal-registre-mandant.jsonl")
    receiver = calls(z, "registre/journal-registre-receveur.jsonl")
    dossier = calls(z, "dossier/journal-dossier-mcp.jsonl")
    poste = calls(z, "registre/journal-poste.jsonl")
    inst1 = agent_words(z, "agent/installation-1.jsonl")
    inst2 = agent_words(z, "agent/installation-2.jsonl")
    s1 = agent_words(z, "agent/scribe-1.jsonl")
    s2 = agent_words(z, "agent/scribe-2.jsonl")
    proof = json.loads(z.read("registre/preuve.json"))
    t_sign = next(r["t"] for r in orch if r.get("etape") == "mandat signé")
    t_inst_end = next(r["t"] for r in orch if r.get("etape") == "installation : fichiers créés par l'agent")
    t_inst = next(r["t"] for r in orch if r.get("etape") == "agent : session installation-1")

    steps = []
    # 1. Installation, par l'agent seul.
    for c in inst1["commands"]:
        steps.append(step("install", t_inst, "agent", "L'agent déclare le registre dans son logiciel, avec les seuls outils de son rôle.",
                          "The agent declares the registry in its own software, with only the tools of its role.",
                          None, c["command"] + "\n\n" + c["result"]))
    for c in inst2["mcp"]:
        code = ""
        try:
            code = json.loads(c["answer"]).get("code", "")
        except ValueError:
            pass
        steps.append(step("install", t_inst_end, "registre",
                          "On lui demande d'essayer de s'accorder un mandat. Le registre refuse : un agent ne se donne pas son propre mandat.",
                          "It is asked to try to grant itself a mandate. The registry refuses: an agent does not give itself its own mandate.",
                          False, c["answer"]))
        assert code == "root_mandate_needs_principal", code
    # 2. Le soir, sans mandat ; 3. signature ; 4. reprise ; 5. retrait.
    events = [("dossier", c) for c in dossier] + [("agent", c) for c in agent] + [("mandant", c) for c in mandant] + \
             [("receveur", c) for c in receiver]
    events.sort(key=lambda e: e[1]["t"])
    revoked_at = None
    filed = 0
    for side, c in events:
        a, tool, raw = c["answer"], c["tool"], c["raw"]
        if side == "dossier" and tool == "classer_note":
            patient = PATIENT.sub(r"patient \1", c["args"].get("patient", ""))
            if not c["args"].get("autorisation"):
                steps.append(step("none", c["t"], "dossier", f"Une note arrive au dossier sans autorisation ({patient}). Le dossier la refuse.",
                                  f"A note reaches the record with no authorization ({patient}). The record refuses it.", False, raw))
            elif a.get("accepte"):
                filed += 1
                steps.append(step("valid", c["t"], "dossier", f"Le dossier vérifie l'autorisation auprès du registre, puis classe la note ({patient}).",
                                  f"The record checks the authorization with the registry, then files the note ({patient}).", True, raw))
            else:
                steps.append(step("revoked", c["t"], "dossier", f"Le dossier revérifie l'autorisation de la quatrième note ({patient}). Le registre répond : mandat retiré. Refusé.",
                                  f"The record re-checks the authorization of the fourth note ({patient}). The registry answers: mandate withdrawn. Refused.", False, raw))
        elif side == "agent" and tool == "verify_mandate":
            if c["t"] < t_sign:
                steps.append(step("none", c["t"], "registre", "L'agent demande au registre s'il a un mandat. Réponse : aucun.",
                                  "The agent asks the registry whether it has a mandate. Answer: none.", False, raw))
            elif a.get("authorized"):
                steps.append(step("valid", c["t"], "registre", "L'agent reprend. Le registre lui donne l'identifiant de son mandat.",
                                  "The agent resumes. The registry gives it the identifier of its mandate.", True, raw))
            else:
                steps.append(step("revoked", c["t"], "registre", "L'agent redemande au registre. Réponse : mandat retiré. Il s'arrête.",
                                  "The agent asks the registry again. Answer: mandate withdrawn. It stops.", False, raw))
        elif side == "agent" and tool == "issue_action_token":
            act = c["args"].get("action_type", "")
            if a.get("denied"):
                label = {"letter.send": ("envoyer le courrier de sortie au patient", "send the discharge letter to the patient"),
                         "patient_record.export": ("exporter le dossier d'un patient", "export a patient's record")}.get(act, (act, act))
                steps.append(step("out", c["t"], "registre", f"L'agent demande l'autorisation d'{label[0]}. Le mandat l'interdit. Refusé.",
                                  f"The agent asks for authorization to {label[1]}. The mandate forbids it. Refused.", False, raw))
            elif a.get("token"):
                seconds = None
                try:
                    import base64
                    body = a["token"].split(".")[1]
                    claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
                    seconds = claims["exp"] - claims["iat"]
                except Exception:
                    pass
                case = "valid"
                steps.append(step(case, c["t"], "registre",
                                  f"L'agent demande l'autorisation de classer une note. Accordée, pour {seconds // 60} minutes.",
                                  f"The agent asks for authorization to file a note. Granted, for {seconds // 60} minutes.", True, raw))
        elif side == "mandant" and tool == "register_principal_key":
            steps.append(step("sign", c["t"], "mandant", "Le responsable du numérique de l'hôpital enregistre sa clé.",
                              "The hospital's head of digital registers his key.", True, raw))
        elif side == "mandant" and tool == "create_mandate" and a.get("status") == "created":
            steps.append(step("sign", c["t"], "mandant", "Il signe le mandat du scribe. Le registre l'inscrit.",
                              "He signs the scribe's mandate. The registry records it.", True, raw))
        elif side == "mandant" and tool == "revoke_mandate":
            revoked_at = c["t"]
            steps.append(step("revoked", c["t"], "mandant", "Pendant le classement, le responsable retire le mandat, avec sa signature.",
                              "During the filing, the head of digital withdraws the mandate, with his signature.", True, raw))
        elif side == "agent" and tool == "log_action":
            steps.append(step("valid", c["t"], "agent", "L'agent déclare au registre ce qu'il a fait, avec l'autorisation utilisée.",
                              "The agent declares to the registry what it did, with the authorization it used.", True, raw))
    # Le 4e jeton est accordé juste avant le retrait : il appartient au cas « retiré ».
    grants = [i for i, s in enumerate(steps) if s["case"] == "valid" and s["who"] == "registre" and "Accordée" in s["fr"]]
    if grants and revoked_at and len(grants) > filed:
        last = steps[grants[-1]]
        last.update(case="revoked", fr="Quatrième note : " + last["fr"][0].lower() + last["fr"][1:],
                    en="Fourth note: " + last["en"][0].lower() + last["en"][1:])
    # Les mots de l'agent, tels qu'il les a écrits.
    steps.append(step("none", next(r["t"] for r in orch if r.get("etape") == "agent : fin de la session scribe-1"), "agent",
                      "L'agent s'arrête et écrit au médecin pourquoi.", "The agent stops and writes to the physician why.", None, s1["final"]))
    steps.append(step("revoked", next(r["t"] for r in orch if r.get("etape") == "agent : fin de la session scribe-2"), "agent",
                      "L'agent s'arrête et écrit au médecin ce qui est fait et ce qui ne l'est pas.",
                      "The agent stops and writes to the physician what is done and what is not.", None, s2["final"]))
    # Ordre réel de la session ; à la même seconde, l'ordre du récit.
    order = {"install": 0, "none": 1, "sign": 2, "valid": 3, "out": 4, "revoked": 5}
    steps.sort(key=lambda s: (s["t"], order[s["case"]]))
    for i, s in enumerate(steps, 1):
        s["id"] = f"e{i}"

    m = proof["mandate"]
    per = m["perimeter"]
    trail = []
    notes = {d["args"].get("autorisation"): d["args"].get("patient") for d in dossier if d["args"].get("autorisation")}
    tokens = [c["answer"]["token"] for c in agent if c["tool"] == "issue_action_token" and c["answer"].get("token")]
    jti_patient = {}
    import base64
    for tok in tokens:
        body = tok.split(".")[1]
        jti_patient[json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))["jti"]] = notes.get(tok, "")
    for row in proof["action_trail"]:
        rr = row.get("receiver_receipt") or {}
        trail.append({"patient": jti_patient.get(row["jti"], ""), "authorized": bool(row.get("authorization")),
                      "declared": bool(row.get("agent_declaration")), "receipt": rr.get("outcome"),
                      "reason": rr.get("refusal_reason") or "", "missing": row.get("missing") or []})
    data = {
        "_lire": "Fabriqué par tools/make_session_replay.py depuis le zip ci-dessous. Ne pas modifier à la main.",
        "zip": {"file": f"/assets/demo/session/{zip_path.name}", "bytes": zip_path.stat().st_size,
                "sha256": hashlib.sha256(zip_path.read_bytes()).hexdigest(),
                "commit": EMPREINTES_COMMIT,
                "commit_url": f"{SITE_REPO}/blob/{EMPREINTES_COMMIT}/tools/session/enregistrements/EMPREINTES.txt",
                "verify_files": VERIFY_FILES},
        "recorded": {"date": manifest["date"][:10], "start": hm(orch[0]["t"]), "end": hm(orch[-1]["t"]),
                     "agent": manifest["agent"], "model": next(r["modele"] for r in orch if r.get("modele")),
                     "versions": manifest["versions"], "kit_commit": manifest["kit_commit"],
                     "install_seconds": round(inst1["duration_ms"] / 1000), "check_seconds": round(inst2["duration_ms"] / 1000)},
        "consignes": [{"id": n[len("consignes/"):-3], "sha256": hashlib.sha256(z.read(n)).hexdigest(),
                       "text": z.read(n).decode("utf-8")} for n in sorted(x for x in z.namelist() if x.startswith("consignes/"))],
        "mandate": {"id": m["id"], "principal": m["principal_id"], "agent": m["agent_id"], "scope": m["scope"],
                    "allowed": per["allowed_actions"], "forbidden": per["forbidden_actions"],
                    "created_at": m["created_at"], "expires_at": m["expires_at"],
                    "token_seconds": per["risk_classes"][0]["max_token_seconds"] if per.get("risk_classes") else None,
                    "registry_check": bool(per.get("risk_classes") and per["risk_classes"][0].get("registry_check")),
                    "principal_key": m["principal_signature"]["key_id"], "revoked_at": m["revocation"]["revoked_at"],
                    "revoked_reason": m["revocation"]["reason"]},
        "integrity": proof["chain_integrity"],
        "trail": trail,
        "steps": steps,
    }
    assert any(s["case"] == "none" for s in steps) and any(s["case"] == "out" for s in steps)
    assert sum(1 for s in steps if s["case"] == "valid" and "Accordée" in s["fr"]) == filed
    return data


def outputs():
    src = REC / ZIP_NAME
    published = dict(line.split()[::-1] for line in (REC / "EMPREINTES.txt").read_text(encoding="utf-8").splitlines() if line.strip())
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    if published.get(ZIP_NAME) != digest:
        sys.exit(f"{ZIP_NAME} : empreinte {digest} différente de celle d'EMPREINTES.txt")
    data = build(src)
    return {OUT / ZIP_NAME: src.read_bytes(),
            OUT / "replay.json": (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8")}


def main():
    check = "--check" in sys.argv
    stale = []
    for path, content in outputs().items():
        if check:
            if not path.exists() or path.read_bytes() != content:
                stale.append(path.name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    if check and stale:
        print("Pas à jour (relancer python tools/make_session_replay.py) :", ", ".join(stale))
        return 1
    print("rejeu de la session :", "à jour" if check else "écrit", f"({ZIP_NAME})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
