"""Remote porcelain for AstraVCS: remote configuration, clone, fetch, push, pull.

Built on the authenticated HTTP transport in astra_http_sync.py.

Security and correctness rules:
- Bearer tokens are never written to the repository. They come from the
  ASTRA_TOKEN environment variable only.
- Fetch writes only refs under refs/remotes/<remote>/ and never moves local
  branches.
- Push publishes each branch with a compare-and-swap against the value the
  remote reported, so concurrent remote updates are never overwritten.
  Non-fast-forward pushes are refused unless force is requested explicitly.
- Pull fast-forwards when possible. A divergent branch is merged; conflicts are
  recorded as a resumable merge and the branch is left untouched until resolved.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from astra_codec import ObjectType
from astra_http_sync import HTTPResumableSyncSession, HTTPSyncClient, HTTPSyncError, require_secure_transport
from astra_local import LocalWorkspace, walk_history
from astra_repository import AstraRepository, _atomic_replace

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
TOKEN_ENV = "ASTRA_TOKEN"


class RemoteError(RuntimeError):
    pass


def _remotes_path(repo: AstraRepository) -> Path:
    return repo.meta / "remotes.json"


def load_remotes(repo: AstraRepository) -> dict:
    path = _remotes_path(repo)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
    except Exception as exc:
        raise RemoteError("corrupt remote configuration") from exc
    if not isinstance(data, dict):
        raise RemoteError("corrupt remote configuration")
    return data


def _save_remotes(repo: AstraRepository, remotes: dict) -> None:
    _atomic_replace(repo, _remotes_path(repo), (json.dumps(remotes, sort_keys=True, indent=2) + "\n").encode())


def add_remote(repo: AstraRepository, name: str, url: str, repo_name: str) -> None:
    if not _NAME.match(name):
        raise RemoteError(f"invalid remote name: {name!r}")
    if not url.startswith(("http://", "https://")):
        raise RemoteError("remote URL must start with http:// or https://")
    try:
        require_secure_transport(url)
    except HTTPSyncError as exc:
        raise RemoteError(str(exc)) from exc
    if not _NAME.match(repo_name):
        raise RemoteError(f"invalid remote repository name: {repo_name!r}")
    remotes = load_remotes(repo)
    if name in remotes:
        raise RemoteError(f"remote already exists: {name}")
    remotes[name] = {"url": url.rstrip("/"), "repo": repo_name}
    _save_remotes(repo, remotes)


def remove_remote(repo: AstraRepository, name: str) -> None:
    remotes = load_remotes(repo)
    if name not in remotes:
        raise RemoteError(f"no such remote: {name}")
    del remotes[name]
    _save_remotes(repo, remotes)


def get_remote(repo: AstraRepository, name: str) -> dict:
    remotes = load_remotes(repo)
    if name not in remotes:
        raise RemoteError(f"no such remote: {name}")
    return remotes[name]


def _token(token: str | None) -> str:
    value = token if token is not None else os.environ.get(TOKEN_ENV)
    if not value:
        raise RemoteError(f"set {TOKEN_ENV} to authenticate with the remote")
    return value


def _client(remote: dict, token: str | None) -> HTTPSyncClient:
    return HTTPSyncClient(remote["url"], _token(token))


def fetch(repo: AstraRepository, name: str, token: str | None = None) -> dict:
    remote = get_remote(repo, name)
    session = HTTPResumableSyncSession(
        remote["url"], _token(token), remote["repo"], repo,
        include_content=True, ref_prefix=f"refs/remotes/{name}/".encode(),
    )
    result = session.run()
    if not result["completed"]:
        raise RemoteError("fetch incomplete; run fetch again to resume")
    return result


def _remote_tracking(name: str, branch: bytes) -> bytes:
    return f"refs/remotes/{name}/heads/".encode() + branch


def _is_ancestor(repo: AstraRepository, ancestor: str, descendant: str) -> bool:
    if ancestor == descendant:
        return True
    return any(oid == ancestor for oid, _ in walk_history(repo, descendant, None))


def push(repo: AstraRepository, name: str, branch: bytes, token: str | None = None, *, force: bool = False) -> dict:
    remote = get_remote(repo, name)
    client = _client(remote, token)
    ws = LocalWorkspace(repo)
    local = dict(ws.list_branches())
    if branch not in local:
        raise RemoteError(f"no local branch: {branch.decode('utf-8', 'replace')}")
    local_oid = local[branch]
    ref = b"refs/heads/" + branch
    remote_refs = client.list_refs(remote["repo"])
    remote_oid = remote_refs.get(ref)
    if remote_oid == local_oid:
        return {"ref": ref.decode(), "status": "up-to-date", "revision": local_oid}
    if remote_oid is not None and not force and not _is_ancestor(repo, remote_oid, local_oid):
        raise RemoteError("non-fast-forward push refused; fetch and integrate first, or use force")
    # Objects must reach the remote before the ref can point at them.
    client.push_bundle(remote["repo"], repo)
    client.update_ref(remote["repo"], ref, local_oid, expected_old=remote_oid)
    return {"ref": ref.decode(), "status": "updated", "old": remote_oid, "revision": local_oid}


def pull(repo: AstraRepository, name: str, token: str | None = None) -> dict:
    ws = LocalWorkspace(repo)
    current = ws.current_ref()
    if current is None or not current.startswith(b"refs/heads/"):
        raise RemoteError("pull requires a checked-out branch")
    branch = current[len(b"refs/heads/"):]
    fetch(repo, name, token)
    remote_oid = dict(repo.current_view().refs).get(_remote_tracking(name, branch))
    if remote_oid is None:
        return {"status": "no-remote-branch"}
    local_oid = dict(ws.list_branches())[branch]
    if local_oid == remote_oid or _is_ancestor(repo, remote_oid, local_oid):
        return {"status": "up-to-date", "revision": local_oid}
    if _is_ancestor(repo, local_oid, remote_oid):
        ws.checkout(remote_oid, ref=current, force=False)
        return {"status": "fast-forwarded", "old": local_oid, "revision": remote_oid}
    # Diverged: integrate with the merge engine. A conflict-free merge commits
    # directly; conflicts are recorded as a resumable merge in progress and the
    # branch is not moved until the merge is continued.
    from astra_merge import MergeEngine, begin_conflicted_merge
    result = begin_conflicted_merge(MergeEngine(repo), ws, remote_oid)
    if isinstance(result, str):
        return {"status": "merged", "old": local_oid, "revision": result}
    return {"status": "conflicted", "conflicts": list(result)}


def clone(url: str, repo_name: str, path: str | os.PathLike, token: str | None = None) -> dict:
    target = Path(path)
    if target.exists() and any(target.iterdir()):
        raise RemoteError(f"destination is not empty: {target}")
    repo = AstraRepository.init(target)
    add_remote(repo, "origin", url, repo_name)
    fetch(repo, "origin", token)
    tracked = dict(repo.current_view().refs).get(_remote_tracking("origin", b"main"))
    if tracked is None:
        return {"status": "empty", "path": str(target)}
    ws = LocalWorkspace(repo)
    ws.create_branch(b"main", tracked)
    ws.checkout(tracked, ref=b"refs/heads/main", force=True)
    return {"status": "cloned", "path": str(target), "revision": tracked}
