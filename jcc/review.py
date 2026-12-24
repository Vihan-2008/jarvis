"""Inspectable diffs and a checked revert commit; never discard user work."""
import json
import re
from pathlib import Path
from jcc import activity, projects, receipts, workspace, project_policy
from jcc.vault import Vault, atomic_write, parse_frontmatter, render_note
from jcc.redact import redact
from jcc.lock import InstanceLock


def note(cfg, rid):
    rid = activity.job_id(rid)
    text = Vault(cfg.vault).read(f'Jobs/{rid}.md')
    if not text: raise ValueError('Job not found.')
    return parse_frontmatter(text)[0]


def details(cfg, rid):
    fm = note(cfg,rid); workspace.refresh(cfg)
    project = cfg.projects.get(fm.get('project_key'))
    work = cfg.jobs_root/rid; repo = work/'repo'
    patch, files = '', []
    untracked=[]
    if project:
        if repo.exists():
            root = repo; args = [project.base_branch]
            untracked=projects.git(['ls-files','--others','--exclude-standard','-z'],repo).split('\0')
        elif fm.get('merged'):
            root = project.path; revision = projects.git(['rev-parse','--verify',fm['merged']+'^{commit}'],root).strip()
            args = [revision+'^1',revision]
        else: root = None
        if root:
            names = projects.git(['diff','--name-only','-z',*args,'--'],root).split('\0')+untracked
            for name in names[:40]:
                if not name: continue
                parts = Path(name).parts
                if any(p in ('.env','.ssh','.git') or p.startswith('.env.') for p in parts) or Path(name).suffix.lower() in ('.pem','.key','.pfx','.p12') or Path(name).name in ('server.json','auth.json','credentials.json'):
                    continue
                path=root/name
                from jcc.privacy import safe_path,note as safe_note
                if not safe_path(path,root) or path.suffix.lower()=='.md' and path.exists() and safe_note(path,root,explicit=True) is None:continue
                if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()): continue
                files.append(name)
                if name in untracked:
                    if path.is_file() and path.stat().st_size<=100000:
                        patch+='New file: '+name+'\n'+path.read_text('utf-8',errors='replace')[:10000]+'\n'
                else: patch += projects.git(['diff',*args,'--',name],root)[-10000:]+'\n'
                if len(patch)>60000: break
    metrics = json.loads((work/'metrics.json').read_text('utf-8')) if (work/'metrics.json').exists() else None
    can_undo=False
    if project and fm.get('merged') and not fm.get('undone_by') and re.fullmatch(r'[a-f0-9]{7,64}',str(fm['merged'])):
        can_undo=(projects.git(['rev-parse','HEAD'],project.path).strip()==projects.git(['rev-parse','--verify',fm['merged']+'^{commit}'],project.path).strip()
            and not projects.git(['status','--porcelain'],project.path).strip()
            and projects.git(['branch','--show-current'],project.path).strip()==project.base_branch)
    return {'id':rid,'task':fm.get('task'),'status':fm.get('status'),'reason':fm.get('routing_reason'),
        'events':activity.events(cfg,rid),'files':files,'diff':redact(patch[:60000]),'metrics':metrics,
        'can_undo':can_undo,'acceptance':json.loads((work/'acceptance.json').read_text('utf-8')) if (work/'acceptance.json').exists() else None,
        'peer_review':json.loads((work/'peer-review.json').read_text('utf-8')) if (work/'peer-review.json').exists() else None,
        'revision':projects.git(['rev-parse','HEAD'],repo).strip() if repo.exists() and project else None,
        'can_merge':bool(project and repo.exists() and fm.get('status') == 'needs_approval' and not fm.get('blocked_by'))}


def approve(cfg, rid, expected):
    fm=note(cfg,rid);workspace.refresh(cfg);proj=project_policy.effective(cfg,cfg.projects.get(fm.get('project_key')));repo=cfg.jobs_root/rid/'repo'
    if not proj or not repo.is_dir() or fm.get('status')!='needs_approval': raise ValueError('This branch is not awaiting review.')
    more=''
    try:
        return _approve(cfg,rid,expected,fm,proj,repo)
    except _CarryOn as carry:
        more=str(carry)
    # (outside the job's lock) the same job carries on by itself, to combine its change with the project's newer work
    from jcc import job_control
    job_control.carry_on(cfg,rid,more,by='jarvis')
    return {'status':'queued','combining':True}


class _CarryOn(Exception):
    """The change cannot go in as it is: the same job carries on with this to do."""


def _approve(cfg,rid,expected,fm,proj,repo):
    import os
    from jcc.jobs import scrub_env
    more=''
    lock=InstanceLock(cfg.jobs_root/rid/'job.lock')
    if not lock.acquire(): raise ValueError('The job is still running.')
    try:
        if projects.git(['branch','--show-current'],repo).strip()!=projects.branch_name(rid): raise ValueError('Unexpected branch; merge refused.')
        if projects.git(['rev-parse','HEAD'],repo).strip()!=expected: raise ValueError('Changes have moved since the preview. Refresh and review again.')
        names=projects.git(['diff','--name-only',proj.base_branch+'...HEAD'],repo).splitlines()
        if projects.blocked_paths(names,proj.no_auto_merge): raise ValueError('Protected files cannot be merged through automatic approval.')
        import os
        from jcc.jobs import scrub_env
        checks=projects.run_checks(proj,repo,scrub_env(dict(os.environ)),timeout_s=300)
        if not checks or not all(c.ok for c in checks): raise ValueError('Checks did not pass; branch retained for review.')
        if projects.changed_files(repo): raise ValueError('The reviewed branch has uncommitted changes; review it again before merging.')
        ok,message=projects.merge(proj,rid)
        for _ in range(3):
            if ok or 'base branch changed' not in message: break
            # Other work went into the project since: combined in this job's copy, checked again, then kept.
            combined,clashing=projects.update_from_base(proj,repo)
            if not combined:
                if clashing: more=('Other work was merged into the project, and these files clash with this change: '+', '.join(clashing[:20])+
                                   '. Resolve each clash keeping both sets of changes, make the checks pass, and finish the task.')
                break
            checks=projects.run_checks(proj,repo,scrub_env(dict(os.environ)),timeout_s=300)
            if not checks or not all(c.ok for c in checks):
                more=('Other work was merged into the project and combined with this change; now these checks fail: '+
                      ', '.join(c.name for c in checks if not c.ok)+'. Make them pass, keeping both sets of changes, and finish the task.')
                break
            ok,message=projects.merge(proj,rid)
        if not ok and more:
            fm['status']='paused'
            vault=Vault(cfg.vault);_,body=parse_frontmatter(vault.read(f'Jobs/{rid}.md'));vault.write(f'Jobs/{rid}.md',render_note(fm,body))
            raise _CarryOn(more)
        if not ok: raise ValueError(message)
        fm.update({'status':'done','merged':message,'checks_passed':True})
        acceptance_path=cfg.jobs_root/rid/'acceptance.json'
        if acceptance_path.exists():
            import time
            accepted=json.loads(acceptance_path.read_text('utf-8'));accepted.update({'owner_approved_at':time.time(),'needs_review':False})
            atomic_write(acceptance_path,json.dumps(accepted))
        vault=Vault(cfg.vault);_,body=parse_frontmatter(vault.read(f'Jobs/{rid}.md'))
        vault.write(f'Jobs/{rid}.md',render_note(fm,body+'\n\nReviewed and merged with passing checks.'))
        projects.remove_worktree(proj,repo,rid,True)
        receipts.update_status(vault,rid,'done',append='Reviewed and merged with passing checks.')
        if fm.get('chat_id'):
            from jcc.chats import Chats
            Chats(cfg).update(fm['chat_id'],message={'role':'assistant','receipt':rid,'status':'done','content':f'Kept: the changes passed their checks again and are in {proj.name} now.'})
        path=cfg.jobs_root/rid/'metrics.json'
        if path.exists():
            metrics=json.loads(path.read_text('utf-8'));metrics.update({'status':'done','checks_passed':True});atomic_write(path,json.dumps(metrics))
        activity.emit(cfg,rid,'merged','Owner reviewed the changes; independent checks passed and the branch was merged.')
        activity.alert(cfg,rid,'done')
        return {'status':'done','commit':message}
    finally: lock.release()


def tidy(cfg):
    """Jobs that wait to be kept but have nothing left to keep (no copy of the project with a change in it): earlier versions
    left a job that changed nothing waiting like that. They are marked as not finished, so nothing waits for nothing."""
    put_right = 0
    folder = cfg.vault / 'Jobs'
    for path in sorted(folder.glob('*.md'))[-400:] if folder.exists() else []:
        try:
            fm, _ = parse_frontmatter(path.read_text('utf-8'))
        except (OSError, ValueError):
            continue
        rid = path.stem
        if fm.get('status') != 'needs_approval' or fm.get('blocked_by') or fm.get('asked') or not fm.get('project_key'):
            continue
        if (cfg.jobs_root / rid / 'repo').exists() or (cfg.jobs_root / rid / 'ASKED.md').exists():
            continue
        try:
            _close(cfg, rid, fm, 'failed', 'Nothing was left to keep: the agent did not change any file. Ask again to try once more.')
            put_right += 1
        except (OSError, ValueError):
            continue
    return put_right


def keep_by_itself(cfg) -> list[dict]:
    """The mode decides: in Auto or Bypass, a finished change whose checks pass is kept by JARVIS itself (combined with the
    project's newer work first, when there is any), and with Bypass a question from a job's agent is answered yes.
    Manual mode, a project set to "always review", files that never merge by themselves, a change still being looked at
    and a real check failure keep waiting for the owner."""
    from jcc import job_control, learning, permissions, security_check
    mode = permissions.mode(cfg)
    if mode in ('all', 'plan'):
        return []
    done = []
    folder = cfg.vault / 'Jobs'
    for path in sorted(folder.glob('*.md'))[-200:] if folder.exists() else []:
        try:
            fm, _ = parse_frontmatter(path.read_text('utf-8'))
        except (OSError, ValueError):
            continue
        rid = path.stem
        if fm.get('status') != 'needs_approval' or fm.get('blocked_by') or not fm.get('project_key'):
            continue
        try:
            if fm.get('asked'):
                if mode == 'bypass':
                    job_control.answer(cfg, rid, True, 'Bypass permissions are on: yes, go ahead.')
                    done.append({'job': rid, 'did': 'answered yes'})
                continue
            proj = project_policy.effective(cfg, cfg.projects.get(fm.get('project_key')))
            repo = cfg.jobs_root / rid / 'repo'
            if not proj or not repo.is_dir() or not proj.auto_merge or getattr(proj, 'review', None) == 'always':
                continue
            if projects.blocked_paths(projects.git(['diff', '--name-only', proj.base_branch + '...HEAD'], repo, check=False).splitlines(), proj.no_auto_merge):
                continue
            # What waits for its owner's own look is not kept for them, as when the job ended (jcc/jobrunner.py): the fix of a
            # security check, and everything when they asked to review first.
            if mode != 'bypass' and (learning.settings(cfg)['review_before_merge'] or security_check.held(cfg, fm.get('chat_id'))):
                continue
            got = approve(cfg, rid, projects.git(['rev-parse', 'HEAD'], repo).strip())
            done.append({'job': rid, 'did': 'kept' if got.get('status') == 'done' else 'combining'})
        except (ValueError, OSError):
            continue
    return done


def discard(cfg, rid):
    """Throw a finished change away: the project is left as it is. The branch is kept in the project's git (never work
    deleted for good), so it can still be looked at; the job's own copy is removed."""
    fm=note(cfg,rid);workspace.refresh(cfg);proj=cfg.projects.get(fm.get('project_key'));work=cfg.jobs_root/rid;repo=work/'repo'
    if fm.get('status')!='needs_approval' or fm.get('blocked_by'): raise ValueError('This change is no longer waiting.')
    lock=InstanceLock(work/'job.lock')
    if work.exists() and not lock.acquire(): raise ValueError('The job is still running.')
    try:
        if proj and repo.exists(): projects.remove_worktree(proj,repo,rid,delete_branch=False)
        _close(cfg,rid,fm,'cancelled','Cancelled by you (thrown away): nothing was put into the project.'+(f' (Its branch {projects.branch_name(rid)} is kept in git.)' if proj else ''))
        return {'status':'cancelled'}
    finally: lock.release()


def close_held(cfg, rid, why):
    """End a job that was never started because of what it mentions (jcc/guard.py): its owner cancelled it, or said go ahead
    and it was sent again as a new job."""
    fm=note(cfg,rid)
    if fm.get('status')!='needs_approval' or not fm.get('blocked_by'): raise ValueError('That is no longer waiting.')
    _close(cfg,rid,fm,'cancelled',why)


def _close(cfg, rid, fm, status, why):
    fm=dict(fm,status=status)
    vault=Vault(cfg.vault);_,body=parse_frontmatter(vault.read(f'Jobs/{rid}.md'))
    vault.write(f'Jobs/{rid}.md',render_note(fm,body+'\n\n'+why))
    try: receipts.update_status(vault,rid,status,append=why)
    except (OSError,ValueError): pass
    activity.emit(cfg,rid,status,why)
    if fm.get('chat_id'):
        from jcc.chats import Chats
        try: Chats(cfg).update(fm['chat_id'],message={'role':'assistant','receipt':rid,'status':status,'content':why,'stopped':status=='cancelled'})
        except (OSError,ValueError): pass


def undo(cfg, rid):
    fm=note(cfg,rid);workspace.refresh(cfg);proj=project_policy.effective(cfg,cfg.projects.get(fm.get('project_key')))
    if not proj or not fm.get('merged') or fm.get('undone_by'): raise ValueError('This job has no merge available to undo.')
    lock=InstanceLock(cfg.state_dir/'undo.lock')
    if not lock.acquire(): raise ValueError('An undo is already running.')
    new_id=receipts.new_id();work=cfg.jobs_root/new_id;repo=work/'repo';vault=Vault(cfg.vault)
    created=False
    try:
        current=projects.git(['rev-parse','HEAD'],proj.path).strip()
        target=projects.git(['rev-parse','--verify',fm['merged']+'^{commit}'],proj.path).strip()
        if current!=target or projects.git(['status','--porcelain'],proj.path).strip():
            raise ValueError('Undo is available only while that merge is the latest commit and the project is clean. Later work is preserved.')
        if projects.git(['branch','--show-current'],proj.path).strip()!=proj.base_branch:
            raise ValueError('Switch the project to its configured base branch before undoing.')
        work.mkdir(parents=True,exist_ok=True)
        projects.create_worktree(proj,repo,new_id);created=True
        projects.git(['revert','--no-commit','-m','1',target],repo)
        files=projects.changed_files(repo)
        if projects.blocked_paths(files,proj.no_auto_merge): raise ValueError('Protected files require manual review; no undo was merged.')
        import os
        from jcc.jobs import scrub_env
        checks=projects.run_checks(proj,repo,scrub_env(dict(os.environ)),timeout_s=300)
        atomic_write(work/'checks.json',json.dumps([c.__dict__ for c in checks]))
        if not checks or not all(c.ok for c in checks): raise ValueError('Undo checks failed. Original project is unchanged; the undo branch is retained for review.')
        projects.commit_all(repo,f'Undo JARVIS job {rid}')
        ok,message=projects.merge(proj,new_id)
        if not ok: raise ValueError('Undo not merged: '+message)
        fm['undone_by']=new_id
        _,body=parse_frontmatter(vault.read(f'Jobs/{rid}.md'))
        vault.write(f'Jobs/{rid}.md',render_note(fm,body+f'\n\nUndone safely by [[Jobs/{new_id}]].'))
        vault.write(f'Jobs/{new_id}.md',render_note({'id':new_id,'status':'done','kind':'undo','project_key':proj.key,'merged':message},f'# Undo completed\n\nReverted [[Jobs/{rid}]] with passing checks.\n'))
        projects.remove_worktree(proj,repo,new_id,True);created=False
        return {'status':'done','id':new_id,'commit':message}
    except Exception as e:
        if created:
            vault.write(f'Jobs/{new_id}.md',render_note({'id':new_id,'status':'needs_approval','kind':'undo','project_key':proj.key},'# Undo retained for review\n\n'+redact(str(e))))
        raise
    finally: lock.release()
