#!/usr/bin/env bash
# Two-machine sync check.
#
#   machine A (server):  tools/two_machine_check.sh server <root> [port] [bootstrap-token-file]
#   machine A (once):    tools/two_machine_check.sh create-repo <url> <name>      (needs ASTRA_TOKEN)
#   machine B (client):  ASTRA_TOKEN=... tools/two_machine_check.sh client <url> <name>
#
# URL must be https:// (terminate TLS in front of tools/serve.py), or http:// on a network you trust
# with ASTRA_ALLOW_INSECURE_HTTP=1 set on the client. The client prints PASS only if a file pushed
# from one clone is byte-identical in a second clone, and that clone passes fsck.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
ASTRA="$ROOT_DIR/bin/astra"
ROLE="${1:-}"

case "$ROLE" in
  server)
    ROOT="${2:?server needs a data root directory}"
    PORT="${3:-8080}"
    TOKEN_FILE="${4:-$ROOT/bootstrap.tok}"
    mkdir -p "$ROOT"
    if [ ! -f "$TOKEN_FILE" ]; then
      python3 -c 'import secrets,sys; sys.stdout.write(secrets.token_urlsafe(32))' > "$TOKEN_FILE"
      chmod 600 "$TOKEN_FILE"
      echo "created bootstrap token at $TOKEN_FILE (keep it secret)"
    fi
    exec python3 "$ROOT_DIR/tools/serve.py" --root "$ROOT" --host 0.0.0.0 --port "$PORT" --bootstrap-token-file "$TOKEN_FILE"
    ;;
  create-repo)
    URL="${2:?usage: create-repo <url> <name>}"
    NAME="${3:?usage: create-repo <url> <name>}"
    : "${ASTRA_TOKEN:?set ASTRA_TOKEN to the bootstrap token}"
    curl -fsS -X POST -H "Authorization: Bearer $ASTRA_TOKEN" -H "Content-Type: application/json" \
      -d "{\"name\":\"$NAME\"}" "$URL/v1/repos"
    echo
    ;;
  client)
    URL="${2:?usage: client <url> <name>}"
    NAME="${3:?usage: client <url> <name>}"
    : "${ASTRA_TOKEN:?set ASTRA_TOKEN to a token with repository write access}"
    WORK="$(mktemp -d)"
    trap 'echo "work directory kept at $WORK"' EXIT
    "$ASTRA" clone "$URL" "$NAME" "$WORK/a"
    (
      cd "$WORK/a"
      echo "two-machine check $(date -u +%Y-%m-%dT%H:%M:%SZ) from $(hostname)" > two_machine.txt
      "$ASTRA" commit -m "two-machine check" >/dev/null
      "$ASTRA" push origin main
    )
    "$ASTRA" clone "$URL" "$NAME" "$WORK/b"
    if cmp -s "$WORK/a/two_machine.txt" "$WORK/b/two_machine.txt"; then
      (cd "$WORK/b" && "$ASTRA" fsck | grep -q "missing_objects=0, corrupt_objects=0") \
        && echo "PASS: second clone matches the pushed file and fsck is clean" \
        || { echo "FAIL: fsck reported problems in the second clone"; exit 1; }
    else
      echo "FAIL: second clone does not match the pushed file"
      exit 1
    fi
    ;;
  *)
    echo "usage: $0 server <root> [port] [token-file] | create-repo <url> <name> | client <url> <name>" >&2
    exit 2
    ;;
esac
