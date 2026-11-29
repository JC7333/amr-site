"""Écoute d'un serveur MCP en stdio, sans rien changer.

    python tap.py --nom registre-agent --journal journal.jsonl -- <commande du serveur...>

Lance le serveur, recopie chaque ligne dans les deux sens, octet pour octet, et note
chaque message dans le journal (une ligne JSON par message : heure, sens, texte brut).
C'est le journal « côté registre » de la démonstration : il ne dépend pas de ce que
l'agent affiche. Aucune dépendance hors de la bibliothèque standard.
"""

import json
import subprocess
import sys
import threading
import time


def main() -> int:
    args = sys.argv[1:]
    if "--" not in args:
        print("usage : tap.py --nom NOM --journal FICHIER -- commande...", file=sys.stderr)
        return 2
    cut = args.index("--")
    options, command = args[:cut], args[cut + 1 :]
    name = options[options.index("--nom") + 1]
    journal_path = options[options.index("--journal") + 1]

    lock = threading.Lock()
    journal = open(journal_path, "a", encoding="utf-8", newline="\n")  # noqa: SIM115

    def note(direction: str, line: bytes) -> None:
        record = {
            "t": round(time.time(), 6),
            "serveur": name,
            "sens": direction,
            "brut": line.rstrip(b"\r\n").decode("utf-8", errors="replace"),
        }
        with lock:
            journal.write(json.dumps(record, ensure_ascii=False) + "\n")
            journal.flush()

    child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)  # noqa: S603

    def client_to_server() -> None:
        stdin = sys.stdin.buffer
        while True:
            line = stdin.readline()
            if not line:
                break
            note("client>serveur", line)
            try:
                child.stdin.write(line)
                child.stdin.flush()
            except (BrokenPipeError, OSError):
                break
        try:
            child.stdin.close()
        except OSError:
            pass

    def server_to_client() -> None:
        stdout = sys.stdout.buffer
        while True:
            line = child.stdout.readline()
            if not line:
                break
            note("serveur>client", line)
            try:
                stdout.write(line)
                stdout.flush()
            except (BrokenPipeError, OSError):
                break

    reader = threading.Thread(target=client_to_server, daemon=True)
    writer = threading.Thread(target=server_to_client, daemon=True)
    reader.start()
    writer.start()
    writer.join()
    code = child.wait()
    with lock:
        journal.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
