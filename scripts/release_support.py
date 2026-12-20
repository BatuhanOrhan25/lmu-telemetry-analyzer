"""Release-only inventory, notices and bundle policy. No application changes."""
import fnmatch
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import platform
import re
import shutil
import sys

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from upstream_notices import NOTICE_CONTEXT_PARTS, verified_index

ROOT = Path(__file__).resolve().parents[1]
APP_NAME = 'LMU-Telemetry-Analyzer-v0.3.0'
QT_BINDINGS = {'QtCore', 'QtGui', 'QtWidgets', 'QtSvg'}
QT_LIBRARIES = {'Core', 'Gui', 'Widgets', 'Svg', 'OpenGL'}
QT_PLUGINS = {'qwindows', 'qminimal', 'qoffscreen', 'qjpeg', 'qgif', 'qico', 'qsvg', 'qsvgicon', 'qmodernwindows'}
# No compiler tools, QML, WebEngine, PDF, SQL, multimedia or GPL-only add-ons.
FORBIDDEN_PARTS = {'data', '.git', '.aws', '.codex', '.agents', '.venv', '.release-venv', 'tests', 'examples', '__pycache__'}


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def dependency_distributions():
    """Installed runtime/build closure, respecting environment markers and no extras."""
    pending = []
    for filename in ('requirements.txt', 'requirements-build.txt'):
        for line in (ROOT / filename).read_text().splitlines():
            if not line.strip() or line.startswith(('#', '-')):
                continue
            req = Requirement(line)
            if req.marker is None or req.marker.evaluate({'extra': ''}):
                pending.append(req.name)
    found = {}
    while pending:
        name = canonicalize_name(pending.pop())
        if name in found:
            continue
        dist = metadata.distribution(name)
        found[name] = dist
        for value in dist.requires or []:
            req = Requirement(value)
            if req.marker is None or req.marker.evaluate({'extra': ''}):
                pending.append(req.name)
    return [found[name] for name in sorted(found)]


def is_notice(path):
    parts = path.parts
    name = path.name.lower()
    text_file = path.suffix.lower() not in ('.py', '.pyc', '.so', '.pyd', '.dll', '.lib', '.a', '.cpp', '.c', '.h', '.ttf', '.otf', '.afm')
    legal_dir = any(part.lower() in ('licenses', 'licences', 'license', 'license_files') for part in parts)
    return text_file and (legal_dir or name.startswith(('license', 'licence', 'copying', 'copyright', 'notice', 'authors'))
                          or str(path).replace('\\', '/').endswith('fonts/pdfcorefonts/readme.txt'))


def collect_licenses(output):
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for dist in dependency_distributions():
        name, version = dist.metadata['Name'], dist.version
        directory = f'{canonicalize_name(name)}-{version}'
        files = []
        for item in dist.files or []:
            relative = Path(str(item))
            if relative.is_absolute() or '..' in relative.parts or not is_notice(relative):
                continue
            source = Path(dist.locate_file(item))
            if not source.is_file():
                continue
            destination = output / directory / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            files.append({'path': str(destination.relative_to(output)).replace('\\', '/'), 'sha256': digest(destination)})
        expression = dist.metadata.get('License-Expression') or dist.metadata.get('License') or 'See upstream source notices; review required'
        records.append({'name': name, 'version': version, 'license_metadata': expression,
                        'notice_files': files, 'requires': dist.requires or [],
                        'project_urls': dist.metadata.get_all('Project-URL') or [],
                        'scope': 'Build tool / bootloader' if canonicalize_name(name) in
                        {'pyinstaller', 'pyinstaller-hooks-contrib', 'altgraph', 'pefile', 'pywin32-ctypes', 'setuptools'} else 'Runtime or transitive runtime'})
    dump(output / 'dependency-inventory.json', records)
    return records


def describe_notices(records, output, windows=False):
    rows = []
    for record in records:
        expression = record['license_metadata'].splitlines()[0].replace('|', '\\|')
        if len(expression) > 100:
            expression = 'See complete upstream text and metadata'
        link = f"licenses/third-party/{canonicalize_name(record['name'])}-{record['version']}"
        notice = f'[{len(record["notice_files"])} complete files]({link})' if record['notice_files'] else 'Qt upstream source notices + LGPL/GPL texts; wheel omits license files'
        rows.append(f"| {record['name']} | {record['version']} | {record['scope']} | {expression} | {notice} |")
    text = '''# Third-party notices

The MIT License in `LICENSE` applies to original LMU Telemetry Analyzer code only.
Third-party code, native libraries, plugins, fonts and data retain their own licenses,
copyrights, attribution requirements and warranty disclaimers. MIT does not replace them.

## Selected Qt route

Qt Core/Gui/Widgets and SVG, PySide6 Essentials and Shiboken6 are used under the
LGPLv3 option, subject to the complete terms in [LGPL-3.0](licenses/LGPL-3.0.txt)
and its incorporated [GPL-3.0](licenses/GPL-3.0.txt). Copyright notices from upstream
are preserved in `licenses/qt-upstream/`, including source headers and attribution
metadata. The exact corresponding-source archives must accompany each binary release;
see [source and replacement instructions](docs/release/CORRESPONDING_SOURCE.md).
No restriction is imposed on modifying these libraries or reverse engineering for
debugging modifications to them. No warranty is provided by the original authors.

The GPLv3 text is included because LGPLv3 incorporates it; this does not relicense
our application as GPL. GPL-only Qt add-ons are not selected for the binary bundle.
The source archives may contain GPL tools/tests/examples not bundled as executables.
Qt's own third-party components retain their separate licenses.

## Snapshot and binary-specific notices

This checked-in inventory was generated from the Ubuntu development environment.
It is evidence about those installed distributions, **not approval of a Windows binary**.
The Windows workflow regenerates this file and the complete `licenses/third-party/`
tree from its exact installed distributions. It also records per-file hashes,
PyInstaller source provenance, PE imports and a mandatory native/font/asset review.
A package license classifier alone is not a licensing determination.

| Distribution | Version | Scope | License metadata (not a substitute for full text) | Preserved notices |
| --- | --- | --- | --- | --- |
''' + '\n'.join(rows) + '''

## Native code, fonts and assets

* Matplotlib includes its license and the DejaVu and STIX font licenses. PDF core
  AFM metrics retain Adobe copyright notices and their unmodified companion readme.
  The main Matplotlib license also includes the complete BaKoMa and Last Resort
  terms. Font/icon file hashes and the actual Windows asset set still require review.
* Pillow's complete license includes notices for bundled codec/native components;
  the actual Windows wheel contents must still be matched to that notice set.
* NumPy/Pandas, ContourPy, Kiwi and DuckDB include vendored code with additional
  licenses. All installed legal files are retained, not just the top-level label.
  Windows OpenBLAS/compiler runtime DLLs must be matched to applicable notices.
* CPython and its bundled libraries, Windows VC runtime redistributables, Qt's
  native third parties and optional graphics DLLs require explicit per-artifact
  provenance and redistribution review. System libraries that are not distributed
  are distinguished from DLLs copied into the application.
* PyInstaller's bootloader exception permits distributing an application under its
  own license while retaining dependency obligations. Its complete COPYING file
  and the hook project's license are included as build provenance.
* No external fonts, game artwork, logos, proprietary circuit layouts or online map
  assets are intentionally added. OS-installed fonts are not copied into the bundle.

**Publication is blocked** while `docs/release/RELEASE_STATUS.md` lists unresolved
mandatory checks. Read `licenses/third-party/dependency-inventory.json` for original
metadata, file paths and SHA-256 hashes; complete license text files remain unmodified.
'''
    if windows:
        text = text.replace('This checked-in inventory was generated from the Ubuntu development environment.\nIt is evidence about those installed distributions, **not approval of a Windows binary**.\nThe Windows workflow regenerates this file and the complete `licenses/third-party/`\ntree from its exact installed distributions.',
                            'This binary-specific inventory was generated from the exact Windows build environment.\nIt records those installed distributions, **not an independent approval of the binary**.\nThe complete `licenses/third-party/` tree was collected from those same distributions.')
    output.write_text(text, encoding='utf-8')


def owner_map():
    result = {}
    for dist in dependency_distributions():
        for item in dist.files or []:
            result[str(Path(dist.locate_file(item)).resolve()).lower()] = f"{dist.metadata['Name']}=={dist.version}"
    return result


def record_analysis(analysis, destination):
    owners = owner_map()
    records = []
    for kind in ('binaries', 'datas', 'pure', 'scripts'):
        for entry in getattr(analysis, kind):
            target, original, typecode = entry[:3]
            source = Path(original)
            if not source.is_file():
                continue
            owner = owners.get(str(source.resolve()).lower())
            if owner is None:
                if source.resolve().is_relative_to((ROOT / 'src').resolve()):
                    owner = 'LMU original application'
                elif source.resolve().is_relative_to(Path(sys.base_prefix).resolve()):
                    owner = 'CPython / interpreter distribution (native subcomponents require review)'
                else:
                    owner = 'Unattributed native/system dependency; publication review required'
            records.append({'path': target.replace('\\', '/'), 'type': typecode, 'kind': kind,
                            'owner': owner, 'source_filename': source.name, 'source_sha256': digest(source)})
    dump(destination, records)


def filter_qt_entries(entries):
    """Only remove optional Qt plugin/QML data, never silently remove required DLLs."""
    kept = []
    for entry in entries:
        destination = entry[0].replace('\\', '/')
        lower = destination.lower()
        if 'pyside6/' in lower:
            if '/qml/' in lower or '/translations/' in lower or '/libexec/' in lower or '/resources/' in lower:
                continue
            if '/plugins/' in lower:
                name = Path(lower).stem.removeprefix('lib')
                if name not in QT_PLUGINS:
                    continue
        kept.append(entry)
    return kept


def inspect_bundle(folder):
    violations = []
    upstream_prefix = ('licenses', 'qt-upstream')
    notices = {}
    present_notices = set()
    if (folder / 'licenses/qt-upstream').exists():
        try:
            notices = verified_index(ROOT)
        except (OSError, ValueError, KeyError, TypeError) as error:
            violations.append(f'Invalid upstream notice provenance: {error}')
    for path in folder.rglob('*'):
        relative = path.relative_to(folder)
        if path.is_symlink():
            violations.append(f'Symlink forbidden in Windows release: {relative}')
            continue
        if not path.is_file():
            continue
        verified_notice = False
        if relative.parts[:2] == upstream_prefix:
            name = Path(*relative.parts[2:]).as_posix()
            present_notices.add(name)
            expected = notices.get(name)
            verified_notice = expected is not None and digest(path) == expected
            if not verified_notice:
                violations.append(f'Unverified or changed upstream licensing file: {relative}')
        forbidden = {part.lower() for part in relative.parts} & FORBIDDEN_PARTS
        if forbidden and not (verified_notice and forbidden <= NOTICE_CONTEXT_PARTS):
            violations.append(f'Development/personal directory forbidden: {relative}')
        if path.name.lower() == '.env' or path.suffix.lower() in {'.duckdb', '.db', '.pem', '.key', '.pfx', '.env', '.spec', '.pyc'}:
            violations.append(f'Forbidden file: {relative}')
        # Qt libraries are an allowlist; newly introduced modules stop the build.
        match = re.fullmatch(r'Qt6([A-Za-z0-9]+)\.dll', path.name, re.I)
        if match and match.group(1).lower() not in {name.lower() for name in QT_LIBRARIES}:
            violations.append(f'Unapproved Qt module: {relative}')
        if ('PySide6' in relative.parts and path.suffix.lower() == '.pyd'
                and path.name.startswith('Qt') and path.name.split('.')[0] not in QT_BINDINGS):
            violations.append(f'Unapproved Qt Python binding: {relative}')
        if 'plugins' in relative.parts and 'PySide6' in relative.parts and path.suffix.lower() == '.dll' and path.stem.lower() not in QT_PLUGINS:
            violations.append(f'Unapproved Qt plugin: {relative}')
    for name in sorted(notices.keys() - present_notices):
        violations.append(f'Missing verified upstream licensing file: licenses/qt-upstream/{name}')
    return violations


def inventory(folder, output):
    rows = []
    for path in sorted(folder.rglob('*')):
        if not path.is_file():
            continue
        row = {'path': path.relative_to(folder).as_posix(), 'size': path.stat().st_size, 'sha256': digest(path)}
        if path.suffix.lower() in {'.ttf', '.otf'}:
            from fontTools.ttLib import TTFont
            with TTFont(path) as font:
                row['font_notices'] = {str(field): sorted({item.toUnicode() for item in font['name'].names if item.nameID == field})
                                       for field in (0, 13, 14)}
        if path.suffix.lower() in {'.exe', '.dll', '.pyd'} and sys.platform == 'win32':
            import pefile
            pe = pefile.PE(str(path), fast_load=True)
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT'],
                                                  pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT'],
                                                  pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
            row['imports'] = sorted({item.dll.decode('ascii', errors='replace') for key in
                                     ('DIRECTORY_ENTRY_IMPORT', 'DIRECTORY_ENTRY_DELAY_IMPORT') for item in getattr(pe, key, [])})
            strings = {}
            for group in getattr(pe, 'FileInfo', []):
                for entry in group:
                    if entry.Key == b'StringFileInfo':
                        for table in entry.StringTable:
                            strings.update({key.decode('utf-8', errors='replace'): value.decode('utf-8', errors='replace')
                                            for key, value in table.entries.items()})
            row['version_copyright_strings'] = strings
            pe.close()
        rows.append(row)
    dump(output, {'python': sys.version, 'platform': platform.platform(), 'files': rows})
    return rows
