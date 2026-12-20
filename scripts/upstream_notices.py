"""Source-bound Qt notice provenance; this is not a publication approval."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil

INVENTORY_NAME = 'notice-inventory.json'
NOTICE_CONTEXT_PARTS = {'data', 'tests', 'examples'}
NON_NOTICE_SUFFIXES = {'.py', '.pyc', '.cpp', '.c', '.h', '.cmake', '.exe', '.dll',
                      '.pyd', '.so', '.a', '.lib', '.png', '.jpg', '.jpeg', '.svg',
                      '.ttf', '.otf', '.afm', '.duckdb', '.db', '.pem', '.key',
                      '.pfx', '.env', '.spec', '.yaml', '.yml', '.ini', '.pro', '.qrc', '.pyproject'}


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def notice_filename(name):
    """Select legal texts/attributions, not licensewizard examples or build scripts."""
    path = PurePosixPath(name)
    base = path.name.lower()
    if path.suffix.lower() in NON_NOTICE_SUFFIXES:
        return False
    if base in {'qt_attributions.json', 'qt_attribution.json', 'reuse.toml',
                'licenserule.json', 'licensecomment.txt', 'licenseheader.h.in', 'licenseheader.cpp.in'}:
        return True
    if base.startswith('licenseref-') and path.suffix.lower() == '.txt':
        return True
    if any(part.lower() in ('licenses', 'licences') for part in path.parts):
        return True
    return re.search(r'(?:^|[-_])(licen[cs]e|copying|copyright|notice)(?:$|[._-])', base) is not None


def safe_relative(name):
    path = PurePosixPath(name)
    if (path.is_absolute() or '..' in path.parts or not path.parts
            or '\\' in name or ':' in name or path.as_posix() != name):
        raise ValueError(f'Unsafe upstream notice path: {name}')
    return path


def verified_index(repository):
    """Trust the repository's source-bound index, never a bundle's self-attestation."""
    root = repository / 'licenses/qt-upstream'
    registry = root / INVENTORY_NAME
    if registry.is_symlink():
        raise ValueError('Upstream notice inventory must not be a symlink')
    index = json.loads(registry.read_text(encoding='utf-8'))
    manifest = json.loads((repository / 'packaging/release/source-manifest.json').read_text(encoding='utf-8'))
    pinned = {entry['component']: (entry['version'], entry['sha256']) for entry in manifest['sources']}
    indexed = {entry['component']: (entry['version'], entry['archive_sha256']) for entry in index['sources']}
    if index.get('schema') != 1 or indexed != pinned or len(index['sources']) != len(pinned):
        raise ValueError('Qt notice inventory does not match the pinned source manifest')
    if any(not re.fullmatch(r'[0-9a-f]{64}', value[1] or '') for value in pinned.values()):
        raise ValueError('Qt notice source archive is not checksum-pinned')
    files = {}
    for entry in index['files']:
        path = safe_relative(entry['path'])
        if (path.parts[0] not in pinned or not notice_filename(path.as_posix())
                or not re.fullmatch(r'[0-9a-f]{64}', entry['sha256'])
                or entry['kind'] not in {'upstream-notice', 'source-copyright-extract'}
                or path.as_posix() in files):
            raise ValueError(f'Invalid Qt notice inventory entry: {path}')
        files[path.as_posix()] = entry['sha256']
    files[INVENTORY_NAME] = file_hash(registry)
    return files


def copy_verified_notices(repository, destination):
    """Copy source-verified notice records only; leave unrelated repository files alone."""
    root = repository / 'licenses/qt-upstream'
    index = verified_index(repository)
    for name, expected in index.items():
        source = root / Path(*PurePosixPath(name).parts)
        if (source.is_symlink() or any(parent.is_symlink() for parent in source.parents if parent.is_relative_to(root))
                or not source.is_file() or file_hash(source) != expected):
            raise ValueError(f'Missing, changed or linked upstream notice: {name}')
        target = destination / Path(*PurePosixPath(name).parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
