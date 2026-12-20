"""Release safety: source integrity, personal-data exclusion and fail-closed approval."""
from pathlib import Path
import io
import json
import os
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


class WindowsEvidenceTests(unittest.TestCase):
    def test_bare_python_uses_wrapper_interpreter_despite_conflicting_path(self):
        from run_validation_step import run_step, resolve_command
        with tempfile.TemporaryDirectory(prefix='lmu interpreter test ') as directory:
            root = Path(directory)
            fake = root / 'wrong Python'
            fake.mkdir()
            executable = fake / 'python'
            executable.write_text('#!/bin/sh\nexit 97\n')
            executable.chmod(0o755)
            (fake / 'python.exe').write_text('Not a Python executable')
            evidence = root / 'evidence'
            with patch.dict(os.environ, {'PATH': str(fake)}):
                os.environ.pop('LMU_PYTHON', None)
                code = run_step('regression', ['python', '-c',
                    'import json,sys; print(json.dumps({"child_executable":sys.executable,"prefix":sys.prefix}))'], evidence)
            self.assertEqual(code, 0)
            text = (evidence / 'regression.log').read_text()
            child = json.loads(text.splitlines()[-1])
            self.assertEqual(child['child_executable'], sys.executable)
            self.assertEqual(child['prefix'], sys.prefix)
            report = json.loads((evidence / 'validation-steps.json').read_text())['regression']
            self.assertEqual(report['command_executable'], sys.executable)
            self.assertEqual(resolve_command(['python.exe', '-m', 'PyInstaller'])[0], sys.executable)
            self.assertEqual(resolve_command(['portable-app.exe']), ['portable-app.exe'])

    def test_interpreter_diagnostics_are_exported_and_wrong_interpreter_fails(self):
        from run_validation_step import write_python_diagnostics, run_step
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.dict(os.environ):
                os.environ.pop('LMU_PYTHON', None)
                self.assertEqual(write_python_diagnostics(root), 0)
            report = json.loads((root / 'python-environment.json').read_text())
            self.assertEqual(report['executable'], sys.executable)
            self.assertEqual(report['missing_dependencies'], [])
            export_audit(root, root / 'export')
            self.assertTrue((root / 'export/python-environment.json').exists())
            with patch.dict(os.environ, {'LMU_PYTHON': str(root / 'wrong/python.exe')}):
                self.assertEqual(write_python_diagnostics(root), 1)
                with patch('run_validation_step.subprocess.Popen') as popen:
                    self.assertNotEqual(run_step('regression', ['python', '-c', 'pass'], root), 0)
                    popen.assert_not_called()

    def test_step_failure_keeps_log_and_exit_status(self):
        from run_validation_step import run_step
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            code = run_step('portable-smoke', [sys.executable, '-c', "print('synthetic failure detail'); raise SystemExit(7)"], root)
            self.assertEqual(code, 7)
            self.assertIn('synthetic failure detail', (root / 'portable-smoke.log').read_text())
            report = json.loads((root / 'validation-steps.json').read_text())
            self.assertFalse(report['portable-smoke']['passed'])
            self.assertEqual(report['portable-smoke']['exit_code'], 7)
            target = root / 'export'
            export_audit(root, target)
            self.assertTrue((target / 'portable-smoke.log').is_file())
            self.assertTrue((target / 'validation-steps.json').is_file())

    def test_preinspection_retains_inventory_notices_and_source_failures(self):
        from prepare_release import inspect_distribution, stage, check_publication
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundle, sources, evidence = (root / key for key in ('bundle', 'sources', 'evidence'))
            (bundle / 'data').mkdir(parents=True)
            (bundle / 'data/private.duckdb').write_text('synthetic policy violation')
            sources.mkdir()
            inspect_distribution(bundle, sources, evidence)
            policy = json.loads((evidence / 'prestage-bundle-policy.json').read_text())
            self.assertFalse(policy['approved'])
            self.assertTrue(policy['violations'])
            self.assertTrue((evidence / 'prestage-bundle-inventory.json').is_file())
            self.assertTrue((evidence / 'windows-notices.zip').is_file())
            source_report = json.loads((evidence / 'source-verification.json').read_text())
            self.assertFalse(source_report['all_archives_verified'])
            self.assertFalse(source_report['wheel_source_correspondence_approved'])
            with self.assertRaisesRegex(ValueError, 'private.duckdb'):
                stage(bundle, sources, evidence)
            approval = root / 'approval.json'
            dump(approval, {'ownership_confirmed': True})
            self.assertEqual(check_publication(bundle, sources, evidence, approval), 1)
            self.assertFalse(json.loads((evidence / 'publication-gate.json').read_text())['approved'])
            output = root / 'public-evidence'
            export_audit(evidence, output)
            self.assertTrue((output / 'source-verification.json').exists())
            self.assertTrue((output / 'windows-notices.zip').exists())
            self.assertFalse(list(output.glob('*.exe')))
            self.assertFalse((output / 'data').exists())

    def test_failed_validation_cannot_be_ignored_by_publication_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'bundle').mkdir()
            (root / 'sources').mkdir()
            evidence = root / 'evidence'
            dump(evidence / 'validation-steps.json', {'regression': {'passed': False, 'exit_code': 2}})
            blockers = publication_blockers(root / 'bundle', root / 'sources', evidence, {})
            self.assertIn('Failed validation step: regression', blockers)


if __name__ == '__main__':
    unittest.main()
