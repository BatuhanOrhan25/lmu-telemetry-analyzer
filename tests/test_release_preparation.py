"""Release safety: source integrity, personal-data exclusion and fail-closed approval."""
from pathlib import Path
import io
import json
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from release_support import digest, dump, filter_qt_entries, inspect_bundle, inventory, is_notice
from fetch_release_sources import collect_source_notices, fetch
from prepare_release import publication_blockers, package, safe_evidence, export_audit
from smoke_windows_build import create_recording


class ReleasePreparationTests(unittest.TestCase):
    def test_private_data_and_unapproved_qt_components_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            paths = ['_internal/Qt6Core.dll', '_internal/Qt6Graphs.dll',
                     '_internal/PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll',
                     'data/private.duckdb', '.aws/credentials', '.release-venv/settings.txt']
            for name in paths:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('synthetic')
            findings = '\n'.join(inspect_bundle(root))
            self.assertIn('private.duckdb', findings)
            self.assertIn('credentials', findings)
            self.assertIn('Qt6Graphs', findings)
            self.assertIn('qtvirtualkeyboardplugin', findings)
            self.assertIn('.release-venv', findings)
            self.assertNotIn('Qt6Core', findings)
            evidence = root / 'evidence'
            evidence.mkdir()
            (evidence / 'unrelated-private-file.txt').write_text('synthetic private input')
            report = evidence / 'pip-install-report.json'
            dump(report, {'install': [{'download_info': {'url': 'https://example.invalid/file.whl?token=synthetic-test-only'}}]})
            with self.assertRaisesRegex(ValueError, 'credential-bearing'):
                safe_evidence(evidence)
            public = root / 'public'
            export_audit(evidence, public)
            self.assertFalse((public / report.name).exists())
            self.assertFalse((public / 'unrelated-private-file.txt').exists())
            self.assertTrue((public / 'audit-export-status.json').exists())

    def test_optional_plugins_are_removed_before_dependency_analysis(self):
        paths = ['PySide6/Qt/plugins/platforms/qwindows.dll',
                 'PySide6/Qt/plugins/platforms/libqoffscreen.so',
                 'PySide6/Qt/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll',
                 'PySide6/Qt/qml/QtQuick/big.qml',
                 'PySide6/Qt/plugins/imageformats/qsvg.dll',
                 'PySide6/Qt/plugins/imageformats/qpdf.dll']
        entries = [(path, 'synthetic', 'BINARY') for path in paths]
        kept = [entry[0] for entry in filter_qt_entries(entries)]
        self.assertEqual(kept, [paths[0], paths[1], paths[4]])
        self.assertTrue(is_notice(Path('fonttools.dist-info/licenses/LICENSE.external')))
        self.assertFalse(is_notice(Path('packaging/licenses/__init__.py')))

    def test_unreviewed_or_changed_artifacts_never_produce_a_release_zip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle, sources, evidence, output = (root / name for name in ('bundle', 'sources', 'evidence', 'output'))
            bundle.mkdir(); sources.mkdir(); evidence.mkdir()
            file = bundle / 'application.txt'
            file.write_text('synthetic release')
            inventory(bundle, evidence / 'bundle-inventory.json')
            approval = root / 'approval.json'
            dump(approval, {'ownership_confirmed': True})
            with self.assertRaisesRegex(ValueError, 'PUBLICATION BLOCKED'):
                package(bundle, sources, evidence, output, approval)
            self.assertFalse(output.exists())
            file.write_text('unexpected modified payload')
            findings = publication_blockers(bundle, sources, evidence, {'ownership_confirmed': True})
            self.assertTrue(any('bytes changed' in value for value in findings))
            self.assertTrue(any('source' in value.lower() for value in findings))

    def test_source_archives_verify_pinned_hashes_and_never_extract_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / 'upstream.tar.xz'
            with tarfile.open(archive, 'w:xz') as tar:
                value = b'Unmodified upstream license\nCopyright Example Author\n'
                info = tarfile.TarInfo('upstream/LICENSES/MIT.txt')
                info.size = len(value)
                tar.addfile(info, io.BytesIO(value))
            notices = root / 'notices'
            collect_source_notices(archive, 'component', notices)
            self.assertEqual((notices / 'component/LICENSES/MIT.txt').read_bytes(), value)
            manifest = root / 'manifest.json'
            dump(manifest, {'sources': [{'component': 'example', 'url': 'https://download.qt.io/upstream.tar.xz',
                                        'sha256': '0' * 64}]})
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                fetch(manifest, root, notices)
            with tarfile.open(archive, 'w:xz') as tar:
                info = tarfile.TarInfo('../../LICENSE')
                info.size = len(value)
                tar.addfile(info, io.BytesIO(value))
            with self.assertRaisesRegex(ValueError, 'Unsafe'):
                collect_source_notices(archive, 'component', notices)

    def test_frozen_smoke_fixture_has_valid_laps_and_real_recorded_sector_events(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
        from data_extract import extract_data
        from session_analysis import analyze_session, sector_navigation_ranges
        from data_process import get_laps
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'synthetic.duckdb'
            create_recording(path)
            data = extract_data(path)
            result = analyze_session(data)
            self.assertEqual(result.valid_count, 2)
            self.assertEqual(result.laps[1].sectors, (.5, .75, .75))
            ranges = sector_navigation_ranges(data, get_laps(data)[1])
            self.assertTrue(all(value is not None for value in ranges))


if __name__ == '__main__':
    unittest.main()
