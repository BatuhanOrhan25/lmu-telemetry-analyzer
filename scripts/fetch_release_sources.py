"""Fetch exact versioned upstream archives, verify pinned hashes, preserve license files.

Network access is build-time only. Archives remain compressed for side-by-side
source delivery. Never execute upstream build scripts or extract archive paths.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def license_file(name):
    path = PurePosixPath(name)
    base = path.name.lower()
    return (any(token in base for token in ('license', 'licence', 'copying', 'copyright', 'notice'))
            or any(part.lower() in ('licenses', 'licences') for part in path.parts)
            or base in {'qt_attributions.json', 'qt_attribution.json', 'reuse.toml'}) and path.suffix.lower() not in {'.py', '.cpp', '.h', '.cmake'}


def open_url(url):
    try:
        return urllib.request.urlopen(url, timeout=120)
    except urllib.error.HTTPError as error:
        if error.code != 403:
            raise
        # Some automatic mirrors deny requests; use Qt's origin with identical paths.
        return urllib.request.urlopen(url.replace('https://download.qt.io/', 'https://master.qt.io/', 1), timeout=120)


def collect_source_notices(archive, component, destination):
    """Preserve complete notice files, SPDX attribution metadata and copyright lines."""
    copyrights = set()
    with tarfile.open(archive, 'r:*') as tar:
        for member in tar:
            if not member.isfile():
                continue
            path = PurePosixPath(member.name)
            if path.is_absolute() or '..' in path.parts or '\\' in member.name or ':' in member.name:
                raise ValueError(f'Unsafe source archive path: {path}')
            # Avoid arbitrary archive expansion: copy only bounded notice/text inputs.
            if member.size > 8 * 1024 * 1024:
                continue
            notice = license_file(member.name)
            source = path.suffix.lower() in {'.cpp', '.h', '.py', '.c', '.txt', '.md', '.json', '.rst'}
            if not notice and not source:
                continue
            content = tar.extractfile(member).read()
            if notice:
                target = destination / component / Path(*path.parts[1:])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            if source:
                text = content.decode('utf-8', errors='replace')
                for line in text.splitlines()[:100]:
                    if re.search(r'copyright|SPDX-FileCopyrightText', line, re.I):
                        copyrights.add(line.strip())
    output = destination / component / 'SOURCE-COPYRIGHT-LINES.txt'
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('Copyright lines retained from upstream source headers; full context remains in the source archive.\n\n'
                      + '\n'.join(sorted(copyrights)) + '\n', encoding='utf-8')


def fetch(manifest_path, output, notices, discover=False):
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for entry in manifest['sources']:
        url = entry['url']
        if not url.startswith('https://download.qt.io/'):
            raise ValueError('Only official HTTPS Qt downloads are accepted')
        expected = entry['sha256']
        if not discover and not re.fullmatch(r'[0-9a-f]{64}', expected or ''):
            raise ValueError(f"Unpinned corresponding source: {entry['component']}")
        archive = output / url.rsplit('/', 1)[-1]
        if not archive.exists():
            partial = archive.with_suffix(archive.suffix + '.part')
            with open_url(url) as response, partial.open('wb') as target:
                while block := response.read(1024 * 1024):
                    target.write(block)
            partial.replace(archive)
        actual = sha256(archive)
        if expected and expected != actual:
            raise ValueError(f'Source checksum mismatch: {archive.name}')
        if discover:
            # Upstream sidecar authenticates the pin against its published checksum.
            with open_url(url + '.sha256') as response:
                upstream = response.read().decode().split()[0].lower()
            if upstream != actual:
                raise ValueError(f'Upstream checksum mismatch: {archive.name}')
            entry['sha256'] = actual
        collect_source_notices(archive, entry['component'], notices)
        results.append({**entry, 'file': archive.name, 'sha256': actual})
        print(entry['component'], archive.name, actual, flush=True)
    (output / 'source-inventory.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    if discover:
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, default=ROOT / 'packaging/release/source-manifest.json')
    parser.add_argument('--output', type=Path, default=ROOT / 'build/corresponding-source')
    parser.add_argument('--notices', type=Path, default=ROOT / 'licenses/qt-upstream')
    parser.add_argument('--discover', action='store_true', help='Verify upstream sidecar hashes and pin the manifest; maintainer preparation only')
    args = parser.parse_args()
    fetch(args.manifest, args.output, args.notices, args.discover)
