"""Qt legal-path exceptions must be verified, narrow and fail closed."""
from contextlib import contextmanager
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from fetch_release_sources import fetch, sha256
from release_support import dump, inspect_bundle
from upstream_notices import INVENTORY_NAME, copy_verified_notices, notice_filename
from prepare_release import publication_blockers


class UpstreamNoticeTests(unittest.TestCase):
    @contextmanager
    def fixture(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory) / 'repository'
            notices = repository / 'licenses/qt-upstream'
            cache = repository / 'cache'
            cache.mkdir(parents=True)
            archive = cache / 'qtbase.tar.xz'
            contents = {
                'tests/auto/data/LICENSE.txt': b'Copyright Upstream Author\nPermission to redistribute this notice.\n',
                'examples/demo/data/qt_attribution.json': b'{"Copyright": "Upstream Author"}\n',
                'LICENSES/LGPL-3.0-only.txt': b'Synthetic complete license fixture.\n',
                'tests/custom_licenses/LicenseRef-TestLicense.txt': b'Custom license fixture.\n',
                'examples/licensewizard/licensewizard.png': b'not a licensing document',
                'examples/licensewizard/licensewizard.pyproject': b'{"files": []}\n',
            }
            with tarfile.open(archive, 'w:xz') as tar:
                for name, data in contents.items():
                    entry = tarfile.TarInfo('qtbase-source/' + name)
                    entry.size = len(data)
                    tar.addfile(entry, io.BytesIO(data))
            manifest = repository / 'packaging/release/source-manifest.json'
            dump(manifest, {'sources': [{'component': 'qtbase', 'version': 'fixture',
                                        'url': 'https://download.qt.io/qtbase.tar.xz',
                                        'sha256': sha256(archive)}]})
            # A legacy false match is kept in the repository, never deleted to pass.
            legacy = notices / 'qtbase/examples/licensewizard/licensewizard.png'
            legacy.parent.mkdir(parents=True)
            legacy.write_bytes(contents['examples/licensewizard/licensewizard.png'])
            fetch(manifest, cache, notices)
            bundle = Path(directory) / 'bundle'
            copy_verified_notices(repository, bundle / 'licenses/qt-upstream')
            with patch('release_support.ROOT', repository):
                yield repository, bundle, contents

    def test_verified_legal_contexts_pass_and_non_notice_examples_are_not_staged(self):
        with self.fixture() as (repository, bundle, contents):
            self.assertEqual(inspect_bundle(bundle), [])
            for name, content in contents.items():
                source = repository / 'licenses/qt-upstream/qtbase' / name
                target = bundle / 'licenses/qt-upstream/qtbase' / name
                if notice_filename(name):
                    self.assertEqual(target.read_bytes(), content)
                else:
                    self.assertFalse(target.exists())
            self.assertTrue((repository / 'licenses/qt-upstream/qtbase/examples/licensewizard/licensewizard.png').exists())
            self.assertTrue((bundle / 'licenses/qt-upstream' / INVENTORY_NAME).exists())

    def test_project_and_other_license_directories_remain_forbidden(self):
        with self.fixture() as (_, bundle, __):
            for name in ['data/personal.duckdb', 'tests/data/LICENSE.txt', 'examples/COPYING',
                         'licenses/other/tests/COPYING', '.aws/credentials', '.env',
                         'licenses/qt-upstream-other/tests/COPYING']:
                path = bundle / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('not an upstream legal record')
            violations = '\n'.join(inspect_bundle(bundle))
            for name in ('personal.duckdb', 'tests/data/LICENSE.txt', 'examples/COPYING',
                         'licenses/other/tests/COPYING', 'credentials', '.env', 'qt-upstream-other'):
                self.assertIn(name, violations.replace('\\', '/'))

    def test_modified_notice_and_bundle_self_attestation_cannot_pass(self):
        with self.fixture() as (_, bundle, __):
            folder = bundle / 'licenses/qt-upstream'
            changed = folder / 'qtbase/tests/auto/data/LICENSE.txt'
            changed.write_text('unexpected replacement')
            # Editing the bundled index cannot bless a change; only repository evidence is trusted.
            index_path = folder / INVENTORY_NAME
            index = json.loads(index_path.read_text())
            for entry in index['files']:
                if entry['path'] == changed.relative_to(folder).as_posix():
                    entry['sha256'] = sha256(changed)
            dump(index_path, index)
            findings = '\n'.join(inspect_bundle(bundle))
            self.assertIn('Unverified or changed upstream licensing file', findings)
            self.assertIn('LICENSE.txt', findings)
            self.assertIn(INVENTORY_NAME, findings)

    def test_unlisted_and_sensitive_files_cannot_use_the_notice_prefix(self):
        with self.fixture() as (_, bundle, __):
            for name in ('qtbase/tests/data/COPYING', 'qtbase/tests/data/private.duckdb',
                         'qtbase/tests/data/LICENSE.pem', 'qtbase/.aws/credentials',
                         'qtbase/tests/data/.env', 'qtbase/examples/development.py'):
                path = bundle / 'licenses/qt-upstream' / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('not in verified source inventory')
            findings = '\n'.join(inspect_bundle(bundle))
            for value in ('COPYING', 'private.duckdb', 'LICENSE.pem', 'credentials', '.env', 'development.py'):
                self.assertIn(value, findings)
            self.assertIn('Forbidden file:', findings)

    def test_hard_sensitive_directory_stays_forbidden_even_with_index_entry(self):
        with self.fixture() as (repository, bundle, __):
            folder = repository / 'licenses/qt-upstream'
            entry_path = 'qtbase/.aws/COPYING'
            source = folder / entry_path
            source.parent.mkdir(parents=True)
            source.write_text('synthetic source entry cannot override sensitive-directory policy')
            index_path = folder / INVENTORY_NAME
            index = json.loads(index_path.read_text())
            index['files'].append({'path': entry_path, 'sha256': sha256(source), 'kind': 'upstream-notice'})
            dump(index_path, index)
            copy_verified_notices(repository, bundle / 'licenses/qt-upstream')
            findings = '\n'.join(inspect_bundle(bundle))
            self.assertIn('Development/personal directory forbidden:', findings)
            self.assertIn('.aws', findings)

    def test_missing_notices_and_stale_source_binding_fail_closed(self):
        with self.fixture() as (repository, bundle, __):
            (bundle / 'licenses/qt-upstream/qtbase/tests/auto/data/LICENSE.txt').unlink()
            self.assertIn('Missing verified upstream licensing file', '\n'.join(inspect_bundle(bundle)))
            manifest_path = repository / 'packaging/release/source-manifest.json'
            manifest = json.loads(manifest_path.read_text())
            manifest['sources'][0]['sha256'] = '0' * 64
            dump(manifest_path, manifest)
            self.assertIn('does not match the pinned source manifest', '\n'.join(inspect_bundle(bundle)))

    def test_missing_inventory_is_not_a_directory_wide_exception(self):
        with self.fixture() as (repository, bundle, __):
            (repository / 'licenses/qt-upstream' / INVENTORY_NAME).unlink()
            findings = '\n'.join(inspect_bundle(bundle))
            self.assertIn('Invalid upstream notice provenance:', findings)
            self.assertIn('Development/personal directory forbidden:', findings)

    def test_valid_notices_do_not_approve_remaining_publication_requirements(self):
        with self.fixture() as (repository, bundle, __):
            with patch('prepare_release.ROOT', repository):
                findings = publication_blockers(bundle, repository / 'cache', repository / 'evidence',
                                                {'ownership_confirmed': True})
            self.assertIn('Unresolved approval: qt_source_correspondence_review', findings)
            self.assertIn('Unresolved approval: windows_native_and_asset_license_review', findings)
            self.assertIn('Unresolved approval: replacement_validation_review', findings)
            self.assertTrue(any('exact bundle inventory' in entry for entry in findings))


if __name__ == '__main__':
    unittest.main()
