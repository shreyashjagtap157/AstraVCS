"""Thin command-line surface for the AstraVCS reference implementation."""
from __future__ import annotations
import argparse, os, sys
from pathlib import Path
from astra_codec import ObjectType
from astra_local import LocalWorkspace, discover, walk_history, verify_revision_links
from astra_repository import AstraRepository
from astra_change_ops import cherry_pick,rebase_linear
from astra_daemon import AstraDaemon
from astra_merge import MergeEngine, begin_conflicted_merge, continue_conflicted_merge, abort_conflicted_merge, resolve_conflict
from astra_trust_store import TrustStore
from astra_remote import RemoteError, add_remote, remove_remote, load_remotes, fetch as remote_fetch, push as remote_push, pull as remote_pull, clone as remote_clone

def _b(s:str)->bytes: return os.fsencode(s)
def main(argv=None)->int:
    p=argparse.ArgumentParser(prog='astra'); sub=p.add_subparsers(dest='cmd',required=True)
    x=sub.add_parser('init'); x.add_argument('path',nargs='?',default='.')
    sub.add_parser('status')
    x=sub.add_parser('commit'); x.add_argument('-m','--message',required=True)
    x=sub.add_parser('amend'); x.add_argument('-m','--message')
    x=sub.add_parser('mv'); x.add_argument('source'); x.add_argument('destination')
    x=sub.add_parser('log'); x.add_argument('-n','--max-count',type=int,default=20)
    x=sub.add_parser('show'); x.add_argument('revision',nargs='?')
    x=sub.add_parser('checkout'); x.add_argument('revision'); x.add_argument('--force',action='store_true')
    x=sub.add_parser('branch'); x.add_argument('name',nargs='?'); x.add_argument('revision',nargs='?'); x.add_argument('-d','--delete',action='store_true')
    x=sub.add_parser('switch'); x.add_argument('name'); x.add_argument('--force',action='store_true')
    x=sub.add_parser('cherry-pick'); x.add_argument('revision')
    x=sub.add_parser('rebase'); x.add_argument('onto')
    x=sub.add_parser('clone'); x.add_argument('url'); x.add_argument('repo'); x.add_argument('path',nargs='?')
    x=sub.add_parser('remote'); rs=x.add_subparsers(dest='remote_cmd',required=True)
    y=rs.add_parser('add'); y.add_argument('name'); y.add_argument('url'); y.add_argument('repo')
    y=rs.add_parser('remove'); y.add_argument('name'); rs.add_parser('list')
    x=sub.add_parser('fetch'); x.add_argument('remote',nargs='?',default='origin')
    x=sub.add_parser('push'); x.add_argument('remote',nargs='?',default='origin'); x.add_argument('branch',nargs='?'); x.add_argument('--force',action='store_true')
    x=sub.add_parser('pull'); x.add_argument('remote',nargs='?',default='origin')
    x=sub.add_parser('trust'); ts=x.add_subparsers(dest='trust_cmd',required=True)
    y=ts.add_parser('add'); y.add_argument('public_key_hex')
    y=ts.add_parser('retire'); y.add_argument('key_id')
    y=ts.add_parser('revoke'); y.add_argument('key_id'); y.add_argument('--mode',required=True,choices=['compromised','retired']); y.add_argument('--at',type=int,default=None)
    ts.add_parser('list')
    x=sub.add_parser('merge'); x.add_argument('revision',nargs='?'); x.add_argument('--abort',action='store_true'); x.add_argument('--continue',dest='cont',action='store_true'); x.add_argument('--status',action='store_true')
    x=sub.add_parser('resolve'); x.add_argument('conflict_id'); x.add_argument('path'); x.add_argument('source',nargs='?'); x.add_argument('--delete',action='store_true')
    sub.add_parser('fsck'); sub.add_parser('recover-head'); sub.add_parser('reconcile-head'); sub.add_parser('migrate-format'); sub.add_parser('daemon'); x=sub.add_parser('resolve-head'); x.add_argument('--ref',action='append',default=[]); x.add_argument('--workspace',action='append',default=[]); sub.add_parser('head')
    a=p.parse_args(argv)
    try:
        if a.cmd=='init': AstraRepository.init(a.path); print(f'initialized AstraVCS repository in {Path(a.path).resolve()}'); return 0
        if a.cmd=='clone':
            r=remote_clone(a.url,a.repo,a.path or a.repo); print(r['status'], r.get('revision',''), r['path']); return 0
        repo=discover(); ws=LocalWorkspace(repo)
        if a.cmd=='trust':
            store=TrustStore(repo)
            if a.trust_cmd=='add': print(store.add_key(a.public_key_hex))
            elif a.trust_cmd=='retire': store.retire(a.key_id)
            elif a.trust_cmd=='revoke': store.revoke(a.key_id,a.mode,revoked_at=a.at)
            else:
                for kid,entry in sorted(store._load().items()): print(kid, entry['status'], entry.get('revoke_mode',''))
            return 0
        if a.cmd=='remote':
            if a.remote_cmd=='add': add_remote(repo,a.name,a.url,a.repo)
            elif a.remote_cmd=='remove': remove_remote(repo,a.name)
            else:
                for n,v in sorted(load_remotes(repo).items()): print(f"{n}\t{v['url']}\t{v['repo']}")
            return 0
        if a.cmd=='fetch':
            r=remote_fetch(repo,a.remote); print(f"fetched {r['total']} objects from {a.remote}"); return 0
        if a.cmd=='push':
            branch=a.branch.encode() if a.branch else (ws.current_ref() or b'refs/heads/').removeprefix(b'refs/heads/')
            r=remote_push(repo,a.remote,branch,force=a.force); print(r['status'], r['revision']); return 0
        if a.cmd=='merge':
            engine=MergeEngine(repo)
            if a.status:
                from astra_merge import _read_merge_state
                try: st=_read_merge_state(engine,ws)
                except Exception: print('no merge in progress'); return 0
                print(f"merge {st['right']} into {st['left']}")
                for c in st['conflicts']: print(('resolved ' if c in st['resolutions'] else 'unresolved ')+c)
            elif a.abort: print('aborted' if abort_conflicted_merge(engine,ws) else 'no merge in progress')
            elif a.cont: print(continue_conflicted_merge(engine,ws))
            elif a.revision:
                r=begin_conflicted_merge(engine,ws,a.revision)
                if isinstance(r,str): print(r)
                else:
                    for c in r: print('conflict',c)
                    print('merge conflicted; resolve, then run: astra merge --continue')
            else: raise RuntimeError('merge requires a revision, --continue, or --abort')
            return 0
        if a.cmd=='resolve':
            data=None if a.delete or a.source is None else Path(a.source).read_bytes()
            resolve_conflict(MergeEngine(repo),ws,a.conflict_id,path=_b(a.path),data=data,delete=a.delete)
            print('resolved'); return 0
        if a.cmd=='pull':
            r=remote_pull(repo,a.remote)
            if r['status']=='conflicted':
                for c in r['conflicts']: print('conflict', c)
                print('pull conflicted; resolve with `astra resolve <conflict-id> <path> <merged-file>`, then `astra merge --continue`')
            else: print(r['status'], r.get('revision',''))
            return 0
        if a.cmd=='status':
            rows=ws.status(); [print(f'{r.state:8} {os.fsdecode(r.path)}') for r in rows];
            if not rows: print('clean')
        elif a.cmd=='commit': print(ws.commit(a.message.encode()).revision_id)
        elif a.cmd=='amend': print(ws.amend(None if a.message is None else a.message.encode()).revision_id)
        elif a.cmd=='mv': ws.mv(_b(a.source),_b(a.destination))
        elif a.cmd=='log':
            h=ws.head()
            if h:
                for oid,rev in walk_history(repo,h,a.max_count):
                    msg=b''
                    if rev.change_version_id: msg=repo.get(ObjectType.CHANGE_VERSION,rev.change_version_id).message
                    print(f'{oid} {msg.decode("utf-8","replace")}')
        elif a.cmd=='show':
            oid=a.revision or ws.head()
            if not oid: raise RuntimeError('repository has no revisions')
            rev=repo.get(ObjectType.REVISION,oid); print(f'revision {oid}\ntree {rev.tree_id}\nparents {" ".join(rev.parents)}')
        elif a.cmd=='checkout': ws.checkout(a.revision,ref=None,force=a.force)
        elif a.cmd=='branch':
            if a.delete:
                if not a.name: raise RuntimeError('branch name required for delete')
                ws.delete_branch(_b(a.name))
            elif a.name:
                ws.create_branch(_b(a.name),a.revision)
            else:
                current=ws.current_ref();
                for name,oid in ws.list_branches(): print(('* ' if current==b'refs/heads/'+name else '  ')+os.fsdecode(name)+' '+oid)
        elif a.cmd=='switch': ws.switch_branch(_b(a.name),force=a.force)
        elif a.cmd=='cherry-pick': print(cherry_pick(ws,a.revision))
        elif a.cmd=='rebase': print(rebase_linear(ws,a.onto))
        elif a.cmd=='fsck':
            r=repo.fsck(); print(r); verify_revision_links(repo,ws.head()) if ws.head() else None
            return 0 if r.ok else 2
        elif a.cmd=='recover-head': print(repo.recover_operation_head() or '')
        elif a.cmd=='migrate-format': print('migrated' if repo.migrate_to_format1() else 'already-format1')
        elif a.cmd=='reconcile-head':
            result=repo.reconcile_operation_heads(); print(result.operation_id or result.conflict_path or '')
        elif a.cmd=='resolve-head':
            resolutions={}
            for kind,items in (('ref',a.ref),('workspace',a.workspace)):
                for item in items:
                    name,value=item.split('=',1); resolutions[(kind,_b(name))]=None if value=='-' else value
            print(repo.resolve_operation_reconcile(resolutions).operation_id or '')
        elif a.cmd=='daemon':
            daemon=AstraDaemon(repo);addr=daemon.serve();print(daemon.session_path,flush=True)
            try: daemon.thread.join()
            except KeyboardInterrupt: pass
            finally: daemon.close()
        elif a.cmd=='head': print(ws.head() or '')
        return 0
    except Exception as exc:
        print(f'astra: {exc}',file=sys.stderr); return 2
if __name__=='__main__': raise SystemExit(main())
