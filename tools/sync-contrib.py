#!/usr/bin/env python3
"""Propose tested stable plugin releases to KOReader contrib; never merge PRs."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

PLUGINS = {'notebook.koplugin': 'pierspad/notebook.koplugin',
           'librarysync.koplugin': 'inkbound-tools/librarysync.koplugin'}
BRANCH = 'sync-inkbound-stable-releases'


def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def api(path):
    return json.loads(run('gh', 'api', path))


def sync(apply):
    login = api('user')['login']
    fork = f'{login}/contrib'
    metadata = api(f'repos/{fork}')
    if metadata.get('parent', {}).get('full_name') != 'koreader/contrib':
        raise RuntimeError(f'{fork} is not a fork of koreader/contrib')
    with tempfile.TemporaryDirectory(prefix='inkbound-contrib-') as tmp:
        run('git', 'clone', '--quiet', '--no-recurse-submodules',
            'https://github.com/koreader/contrib.git', tmp)
        root = Path(tmp)
        run('git', 'remote', 'rename', 'origin', 'upstream', cwd=tmp)
        # Use the same SSH routing as the maintained workspace repositories.
        run('git', 'remote', 'add', 'origin', f'git@github-pierspad:{fork}.git', cwd=tmp)
        exists = run('git', 'ls-remote', '--heads', 'origin', BRANCH, cwd=tmp)
        if exists:
            run('git', 'fetch', 'origin', BRANCH, cwd=tmp)
            run('git', 'checkout', '-b', BRANCH, 'FETCH_HEAD', cwd=tmp)
            run('git', 'merge', '--no-edit', 'upstream/main', cwd=tmp)
        else:
            run('git', 'checkout', '-b', BRANCH, 'upstream/main', cwd=tmp)
        updates = []
        for plugin, repo in PLUGINS.items():
            release = api(f'repos/{repo}/releases/latest')
            if release['draft'] or release['prerelease']:
                raise RuntimeError(f'{repo}: expected a published stable release')
            tag = release['tag_name']
            if not any(a['name'] == f'{plugin}-{tag}.zip' and a['state'] == 'uploaded'
                       for a in release['assets']):
                raise RuntimeError(f'{repo}: missing installable ZIP')
            source = root / ('source-' + plugin)
            run('git', 'init', '--quiet', str(source))
            run('git', 'fetch', '--quiet', '--no-tags', f'https://github.com/{repo}.git',
                f'refs/tags/{tag}', cwd=source)
            sha = run('git', 'rev-parse', 'FETCH_HEAD^{commit}', cwd=source)
            # Release jobs test again after changing the version, then tag a
            # [skip ci] commit. Accept that narrow case only with a successful
            # parent CI AND completed release workflow.
            tested_sha = sha
            subject = run('git', 'show', '-s', '--format=%s', sha, cwd=source)
            if subject == f'chore(release): {tag} [skip ci]':
                paths = run('git', 'diff-tree', '--no-commit-id', '--name-only', '-r', sha, cwd=source)
                if paths != 'lua/_meta.lua':
                    raise RuntimeError(f'{repo}: unexpected files in release commit')
                tested_sha = run('git', 'rev-parse', sha + '^', cwd=source)
                workflows = ('ci.yaml', 'release.yaml')
            else:
                workflows = ('ci.yaml',)
            for workflow in workflows:
                runs = api(f'repos/{repo}/actions/workflows/{workflow}/runs?head_sha={tested_sha}&per_page=100')['workflow_runs']
                if not any(r['head_sha'] == tested_sha and r['status'] == 'completed' and
                           r['conclusion'] == 'success' and r['event'] == 'push' for r in runs):
                    raise RuntimeError(f'{repo} {tag}: successful {workflow} for {tested_sha} not found')
            current = run('git', 'rev-parse', f'HEAD:{plugin}', cwd=tmp)
            url = run('git', 'config', '-f', '.gitmodules', '--get',
                      f'submodule.{plugin}.url', cwd=tmp)
            canonical = f'https://github.com/{repo}.git'
            if current != sha:
                run('git', 'fetch', '--quiet', '--no-tags', f'https://github.com/{repo}.git', current, cwd=source)
                subprocess.run(['git', 'merge-base', '--is-ancestor', current, sha], cwd=source, check=True)
                run('git', 'update-index', '--cacheinfo', f'160000,{sha},{plugin}', cwd=tmp)
            if url != canonical:
                run('git', 'config', '-f', '.gitmodules', f'submodule.{plugin}.url', canonical, cwd=tmp)
                run('git', 'add', '.gitmodules', cwd=tmp)
            if current != sha or url != canonical:
                updates.append(f'{plugin}: {tag} ({sha})')
        changed = run('git', 'diff', '--cached', '--name-only', cwd=tmp)
        print('Changes: ' + (', '.join(updates) or 'none'), flush=True)
        if not apply:
            return
        if changed:
            run('git', 'commit', '-m', 'chore: update Inkbound plugins to tested stable releases', cwd=tmp)
            run('git', 'push', '-u', 'origin', BRANCH, cwd=tmp)
        prs = json.loads(run('gh', 'pr', 'list', '--repo', 'koreader/contrib',
                             '--head', f'{login}:{BRANCH}', '--state', 'open', '--json', 'url'))
        ahead = run('git', 'rev-list', '--count', 'upstream/main..HEAD', cwd=tmp)
        if not prs and ahead != '0':
            body = root / 'pr-body.md'
            body.write_text('Update Notebook and Library Sync submodule references to published stable releases.\n\n'
                            'The sync checks for installable release ZIPs, successful CI and release checks (including version-only release commits), '
                            'and forward-only submodule updates. No plugin source files are copied.\n\n'
                            'Generated by Inkbound Tools maintenance; upstream review and merge remain manual.\n')
            print(run('gh', 'pr', 'create', '--repo', 'koreader/contrib', '--base', 'main',
                      '--head', f'{login}:{BRANCH}', '--title', 'Update Inkbound plugins to stable releases',
                      '--body-file', str(body)))
        elif prs:
            print(prs[0]['url'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='push the maintenance branch and open a PR')
    sync(parser.parse_args().apply)
