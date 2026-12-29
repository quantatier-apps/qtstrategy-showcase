"""Offline rehearsal. Requires PyYAML, npm ci --prefix tests, and Chrome or CHROME_BIN."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import yaml


# Only the two working trees are read. Every simulated job has its own folder and fake release pointer.
ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = '.github/workflows/sync_showcase.yml'
NOTICE = '.github/workflows/notify_showcase.yml'


def require(condition, message):
    """Stop the rehearsal when the local model no longer matches the workflow."""
    if not condition:
        raise RuntimeError(message)


def check_wiring(community):
    """Substitute a local shell function for gh. No network, real token or GitHub runner is used."""
    # BaseLoader keeps YAML's 'on' key as a string. Run only the notification with an empty PATH.
    sender = yaml.load((community / NOTICE).read_text(), Loader=yaml.BaseLoader)
    receiver = yaml.load((ROOT / WORKFLOW).read_text(), Loader=yaml.BaseLoader)
    require(sender['on']['push']['branches'] == ['main'], 'Wrong upstream branch')
    require('workflow_dispatch' in receiver['on'], 'Dispatch not enabled')
    notify = sender['jobs']['notify']['steps'][0]['run']
    fake = 'gh() { printf "%s " "$@"; }\n' + notify
    response = subprocess.run(['/bin/bash', '-ec', fake], capture_output=True, text=True,
                              env={'GH_TOKEN': 'offline_test', 'PATH': '/nonexistent'}, check=True)
    expected = 'api --method POST repos/quantatier-apps/qtstrategy-showcase/actions/workflows/' + Path(WORKFLOW).name
    require(response.stdout.strip() == expected + '/dispatches -f ref=main', 'Wrong dispatch target')
    empty = subprocess.run(['/bin/bash', '-ec', fake], capture_output=True, text=True, env={'PATH': '/nonexistent'})
    require(empty.returncode != 0 and 'dispatches' not in empty.stdout, 'Dispatch should require its own token')

    # The new release pointer must be reachable only via the validated artifact and a successful build.
    build, deploy = receiver['jobs']['build'], receiver['jobs']['deploy']
    require(deploy['needs'] == 'build' and "needs.build.result == 'success'" in deploy['if'], 'Unsafe deploy dependency')
    require("vars.SHOWCASE_PUBLISH == 'true'" in deploy['if'], 'Missing publish opt-in')
    verify, upload = build['steps'][-2:]
    require(verify['id'] == 'verify' and 'continue-on-error' not in verify, 'Checks cannot be skipped')
    require(upload['uses'].startswith('actions/upload-pages-artifact@') and upload['with']['path'] == '_site',
            'Only the verified directory can be uploaded')
    print('PASS  simulated dispatch, missing token, build gate and explicit publish switch')
    return verify['run']


def fingerprint(directory):
    """Compare every file name and byte in the last verified local release."""
    return {p.relative_to(directory): sha256(p.read_bytes()).hexdigest()
            for p in directory.rglob('*') if p.is_file()}


def simulate(community, scratch, verify):
    """Render with exactly the commands under the workflow's verify step. Mock only the Pages switch."""
    current = scratch / 'current'
    # Use only the runtime paths and browser setting. In particular, never inherit a CLI token.
    environment = {k: os.environ[k] for k in ('PATH', 'HOME', 'CHROME_BIN') if k in os.environ}
    environment['NODE_PATH'] = str(ROOT / 'tests/node_modules')
    # Match the intended rejection, so an unrelated tool failure cannot pass a negative test.
    faults = {
        'missing_image': 'FileNotFoundError',
        'partial_image': 'Expected a complete PNG',
        'bad_cost': 'Published cost reconciliation failed',
        'missing_translation': 'Missing or invalid translation for title_b',
        'bad_guide_link': 'Missing anchor:',
        'broken_script': 'offline fault',
    }
    cases = ['baseline', 'update', *faults, 'recovery']
    for name in cases:
        job = scratch / name
        inputs = job / '_community'
        site = job / '_site'
        before = fingerprint(current) if current.exists() else {}
        # Copy only this build's inputs. Fault injection cannot overwrite the real repository or website.
        shutil.copytree(ROOT / 'source', job / 'source')
        shutil.copytree(ROOT / 'assets', job / 'assets')
        (job / 'tests').mkdir()
        shutil.copyfile(ROOT / 'tests/check_site.cjs', job / 'tests/check_site.cjs')
        shutil.copytree(community / 'docs/workbench', inputs / 'docs/workbench',
                        ignore=shutil.ignore_patterns('data', 'strategy_essentials'))
        shutil.copyfile(community / 'README.md', inputs / 'README.md')
        product = inputs / 'docs/workbench/README.md'
        report = product.parent / 'user_guide/screens/long_report.png'
        template = job / 'source/page.html'

        # A distinct valid version and a different existing public PNG exercise both sync paths.
        if name != 'baseline':
            old = re.search(r'Community (\d+\.\d+\.\d+) is an invitation-only preview', product.read_text())[1]
            series, patch = old.rsplit('.', 1)
            updated = f'{series}.{int(patch) + 1}'
            product.write_text(product.read_text().replace(old, updated))
            shutil.copyfile(report.with_name('five_day_report.png'), report)
        if name == 'missing_image':
            report.unlink()
        elif name == 'partial_image':
            report.write_bytes(report.read_bytes()[:85])
        elif name == 'bad_cost':
            product.write_text(re.sub(r'(\| \*\*Net P&L\*\* \| [^|]+ \| )[^|]+', r'\g<1>**1234567** ', product.read_text(), count=1))
        elif name == 'missing_translation':
            translations = job / 'source/copy.json'
            labels = json.loads(translations.read_text())
            labels['title_b'][1] = ''
            translations.write_text(json.dumps(labels))
        elif name == 'bad_guide_link':
            template.write_text(template.read_text().replace('#early-access', '#removed-anchor'))
        elif name == 'broken_script':
            script = job / 'source/app.js'
            script.write_text(script.read_text() + '\nthrow new Error("offline fault");\n')

        # A failed command must short-circuit before any switch, including failures after both HTML files exist.
        result = subprocess.run(['/bin/bash', '-eo', 'pipefail', '-c', verify], cwd=job, env=environment,
                                capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            candidate = job / 'candidate'
            candidate.symlink_to(site, target_is_directory=True)
            candidate.replace(current)
        if name not in faults:
            require(result.returncode == 0, result.stdout + result.stderr)
            require(len(fingerprint(current)) == 8, 'Unexpected release contents')
            if name == 'update':
                after = fingerprint(current)
                for entry in ('index.html', 'index_ZH.html', 'assets/long_report.png'):
                    require(before[Path(entry)] != after[Path(entry)], 'Update missed ' + entry)
                require(all(f'v{updated} ·' in (current / page).read_text() for page in ('index.html', 'index_ZH.html')),
                        'The changed version did not reach both languages')
            print(f'PASS  {name}: both languages and eight assets verified')
        else:
            require(result.returncode != 0 and fingerprint(current) == before, f'{name}: previous release changed')
            require(faults[name] in result.stderr, f'{name}: unexpected failure: {result.stderr}')
            print(f'PASS  {name}: blocked, all eight previously served files unchanged')


if __name__ == '__main__':
    # Keep the delivery folder, current LAN preview and both Git worktrees untouched throughout the test.
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--community', type=Path, default=ROOT.parent / 'community_ubuntu_guide')
    community = parser.parse_args().community.resolve()
    with TemporaryDirectory(prefix='showcase_test_') as directory:
        simulate(community, Path(directory), check_wiring(community))
