"""Stage a portable release, source delivery and audit evidence; fail closed on publication.

No upload, Git mutation, tag or release creation is performed by this script.
"""
import argparse
import importlib.metadata as metadata
import json
from pathlib import Path
import platform
import shutil
import sys
import zipfile
from urllib.parse import urlsplit, parse_qs

from release_support import (APP_NAME, ROOT, collect_licenses, describe_notices, digest,
                             dump, inspect_bundle, inventory)

EVIDENCE_FILES = {
    'pip-install-report.json', 'dependency-versions.txt', 'python-version.txt',
    'wheel-SHA256SUMS.txt', 'build-info.json', 'pyinstaller-provenance.json',
    'portable-smoke.json', 'replacement-smoke.json', 'bundle-inventory.json',
    'bundle-policy.json', 'publication-gate.json', 'approved-review.json',
}


def safe_evidence(evidence):
    report = evidence / 'pip-install-report.json'
    if report.is_file():
        data = json.loads(report.read_text(encoding='utf-8-sig'))
        for item in data.get('install', []):
            url = urlsplit(item.get('download_info', {}).get('url', ''))
            if url.username or url.password or any(any(token in key.lower() for token in ('token', 'password', 'signature', 'secret'))
                                                   for key in parse_qs(url.query)):
                raise ValueError('Resolver evidence contains credential-bearing URLs; do not distribute it')
    return [path for path in sorted(evidence.iterdir()) if path.is_file() and path.name in EVIDENCE_FILES]


def export_audit(evidence, output):
    output.mkdir(parents=True, exist_ok=True)
    if not evidence.exists():
        dump(output / 'audit-export-status.json', {'note': 'Build failed before evidence was generated'})
        return
    try:
        files = safe_evidence(evidence)
    except ValueError as error:
        # Never upload a raw credential-bearing resolver report on a failure path.
        files = [path for path in evidence.iterdir() if path.is_file()
                 and path.name in EVIDENCE_FILES and path.name != 'pip-install-report.json']
        dump(output / 'audit-export-status.json', {'withheld_resolver_report': True, 'reason': str(error)})
    for path in files:
        shutil.copyfile(path, output / path.name)


def ensure_external_qt(executable):
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(executable))
    for name, value in archive.toc.items():
        if value[-1] == 'z':
            pyz = archive.open_embedded_archive(name)
            embedded = [module for module in pyz.toc if module.split('.')[0] in {'PySide6', 'shiboken6'}]
            if embedded:
                raise ValueError(f'LGPL Python modules embedded in PYZ: {embedded}')
    for package in ('PySide6', 'shiboken6'):
        if not (executable.parent / '_internal' / package / '__init__.py').is_file():
            raise ValueError(f'Missing external Python library: {package}')


def stage(bundle, sources, evidence):
    violations = inspect_bundle(bundle)
    if violations:
        raise ValueError('\n'.join(violations))
    if sys.platform != 'win32':
        raise ValueError('Windows distribution must be prepared on Windows')
    exe = bundle / f'{APP_NAME}.exe'
    ensure_external_qt(exe)
    for name in ('LICENSE', 'README.md'):
        shutil.copyfile(ROOT / name, bundle / name)
    for name in ('CORRESPONDING_SOURCE.md', 'RELEASE_STATUS.md'):
        target = bundle / 'docs/release' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / 'docs/release' / name, target)
    # Fresh Windows wheel notices, not the checked-in Ubuntu snapshot.
    records = collect_licenses(bundle / 'licenses/third-party')
    for name in ('LGPL-3.0.txt', 'GPL-3.0.txt'):
        shutil.copyfile(ROOT / 'licenses' / name, bundle / 'licenses' / name)
    shutil.copytree(ROOT / 'licenses/qt-upstream', bundle / 'licenses/qt-upstream', dirs_exist_ok=True)
    describe_notices(records, bundle / 'THIRD_PARTY_NOTICES.md', windows=True)
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if not python_license.is_file():
        raise ValueError('Missing actual CPython distribution LICENSE.txt')
    shutil.copyfile(python_license, bundle / 'licenses/CPython-LICENSE.txt')
    from PySide6 import QtCore, _config
    import shiboken6
    versions = {
        'python': sys.version, 'python_build': platform.python_build(),
        'platform': platform.platform(), 'qt_runtime': QtCore.qVersion(),
        'qt_build': QtCore.QLibraryInfo.build(),
        'pyside': metadata.version('PySide6-Essentials'),
        'shiboken': shiboken6.__version__,
        'pyside_build_date': getattr(_config, '__build_date__', None),
        'pyside_built_modules': _config.built_modules,
        'source_manifest': json.loads((ROOT / 'packaging/release/source-manifest.json').read_text()),
        'note': 'Upstream wheel patches, build flags and third-party binary provenance require review; version equality is insufficient.'
    }
    if (versions['qt_runtime'] != versions['source_manifest']['qt_version']
            or versions['pyside'] != versions['source_manifest']['pyside_version']
            or versions['shiboken'] != versions['source_manifest']['pyside_version']):
        raise ValueError('Installed Qt/PySide6/Shiboken6 versions do not match corresponding-source manifest')
    dump(evidence / 'build-info.json', versions)
    for record in records:
        if not record['notice_files'] and record['name'].lower() not in {'pyside6-essentials', 'pyside6_essentials', 'shiboken6'}:
            raise ValueError(f"Complete notices missing for {record['name']}")
    # Preserve AFM companion notice next to the font metrics, as Adobe requires.
    readme = bundle / '_internal/matplotlib/mpl-data/fonts/pdfcorefonts/readme.txt'
    if not readme.is_file():
        raise ValueError('Missing Adobe AFM companion readme')
    for entry in versions['source_manifest']['sources']:
        archive = sources / entry['url'].rsplit('/', 1)[-1]
        if not archive.is_file() or digest(archive) != entry['sha256']:
            raise ValueError(f"Missing or mismatched source archive: {entry['component']}")
    shutil.copyfile(ROOT / 'packaging/release/source-manifest.json', sources / 'source-manifest.json')
    shutil.copyfile(ROOT / 'docs/release/CORRESPONDING_SOURCE.md', sources / 'CORRESPONDING_SOURCE.md')
    target = bundle / 'release-evidence'
    target.mkdir(parents=True, exist_ok=True)
    for path in safe_evidence(evidence):
        if path.name not in {'bundle-inventory.json', 'bundle-policy.json', 'publication-gate.json', 'approved-review.json'}:
            shutil.copyfile(path, target / path.name)
    inventory(bundle, evidence / 'bundle-inventory.json')
    dump(evidence / 'bundle-policy.json', {'violations': inspect_bundle(bundle)})
    print('Staged bundle; publication approval still required')


def publication_blockers(bundle, sources, evidence, approval):
    blockers = inspect_bundle(bundle)
    for key in ('ownership_confirmed', 'qt_source_correspondence_review',
                'windows_native_and_asset_license_review', 'replacement_validation_review'):
        if approval.get(key) is not True:
            blockers.append(f'Unresolved approval: {key}')
    if not approval.get('reviewer') or not approval.get('review_notes'):
        blockers.append('Missing named reviewer or review record')
    inventory_file = evidence / 'bundle-inventory.json'
    if not inventory_file.is_file() or approval.get('release_inventory_sha256') != digest(inventory_file):
        blockers.append('Approval is not bound to this exact bundle inventory SHA-256')
    for name in ('portable-smoke.json', 'replacement-smoke.json'):
        path = evidence / name
        report = json.loads(path.read_text()) if path.is_file() else {}
        if not (report.get('platform') == 'win32' and report.get('gui_load') and report.get('headless_export')):
            blockers.append(f'Missing successful native Windows validation: {name}')
        if name.startswith('replacement') and not (report.get('replacement_probe') and report.get('modified_libraries_loaded')):
            blockers.append('Missing external-library replacement evidence')
    if not sys.platform == 'win32':
        blockers.append('Final Windows release gate must run on Windows')
    # Re-inventory ensures approval cannot cover a stale or modified payload.
    if inventory_file.is_file():
        recorded = json.loads(inventory_file.read_text())['files']
        actual = {p.relative_to(bundle).as_posix(): p for p in bundle.rglob('*') if p.is_file()}
        if set(actual) != {row['path'] for row in recorded}:
            blockers.append('Bundle contents changed after inventory')
        elif any(digest(actual[row['path']]) != row['sha256'] for row in recorded):
            blockers.append('Bundle bytes changed after inventory')
    manifest = json.loads((ROOT / 'packaging/release/source-manifest.json').read_text())
    for entry in manifest['sources']:
        archive = sources / entry['url'].rsplit('/', 1)[-1]
        if not archive.is_file() or digest(archive) != entry['sha256']:
            blockers.append(f"Missing or changed corresponding source: {entry['component']}")
    return blockers


def create_zip(folder, destination):
    with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob('*')):
            if path.is_file():
                archive.write(path, folder.name + '/' + path.relative_to(folder).as_posix())


def package(bundle, sources, evidence, output, approval_path):
    approval = json.loads(approval_path.read_text())
    blockers = publication_blockers(bundle, sources, evidence, approval)
    dump(evidence / 'publication-gate.json', {'approved': not blockers, 'blockers': blockers})
    if blockers:
        raise ValueError('PUBLICATION BLOCKED:\n' + '\n'.join(blockers))
    dump(evidence / 'approved-review.json', approval)
    evidence_files = safe_evidence(evidence)
    output.mkdir(parents=True, exist_ok=True)
    create_zip(bundle, output / f'{APP_NAME}-windows-x64.zip')
    source_package = output / f'{APP_NAME}-corresponding-source.zip'
    # Deliberate source allowlist; no git checkout, recordings, credentials or IDE state.
    with zipfile.ZipFile(source_package, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(sources.iterdir()):
            if path.is_file():
                archive.write(path, 'upstream/' + path.name)
        for path in evidence_files:
            archive.write(path, 'build-info/' + path.name)
        for pattern in ('src/*.py', 'scripts/fetch_release_sources.py', 'scripts/prepare_release.py',
                        'scripts/release_support.py', 'scripts/smoke_windows_build.py',
                        'packaging/hooks/*.py', 'packaging/windows.spec', 'packaging/release/*.json',
                        'tests/test_*.py', 'docs/release/*.md', 'requirements*.txt', 'src/requirements.txt'):
            for path in sorted(ROOT.glob(pattern)):
                if path.is_file():
                    archive.write(path, 'application/' + path.relative_to(ROOT).as_posix())
        for name in ('LICENSE', 'README.md', 'THIRD_PARTY_NOTICES.md'):
            archive.write(bundle / name, 'application/' + name)
        for path in sorted((bundle / 'licenses').rglob('*')):
            if path.is_file():
                archive.write(path, 'application/licenses/' + path.relative_to(bundle / 'licenses').as_posix())
    checksums = [f'{digest(path)}  {path.name}' for path in sorted(output.glob('*.zip'))]
    (output / 'SHA256SUMS.txt').write_text('\n'.join(checksums) + '\n', encoding='utf-8')
    print('Prepared binary ZIP + corresponding-source ZIP + SHA256SUMS; no publication performed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['notices', 'stage', 'package', 'audit'])
    parser.add_argument('--bundle', type=Path, default=ROOT / 'dist' / APP_NAME)
    parser.add_argument('--sources', type=Path, default=ROOT / 'build/corresponding-source')
    parser.add_argument('--evidence', type=Path, default=ROOT / 'build/release-evidence')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist/release')
    parser.add_argument('--approval', type=Path, default=ROOT / 'packaging/release/approval.json')
    args = parser.parse_args()
    if args.action == 'notices':
        records = collect_licenses(ROOT / 'licenses/third-party')
        describe_notices(records, ROOT / 'THIRD_PARTY_NOTICES.md')
    elif args.action == 'stage':
        stage(args.bundle, args.sources, args.evidence)
    elif args.action == 'audit':
        export_audit(args.evidence, ROOT / 'build/public-release-evidence')
    else:
        package(args.bundle, args.sources, args.evidence, args.output, args.approval)
