import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from lt_pvm_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Lithuanian PVM', 'Lithuania PVM', 'PVM moketojo kodas', 'lt.pvm'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate PVM', 'We check VAT number', 'We verify Lithuanian VAT number'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```python\nvalidate Lithuanian PVM\n```\n~~~\ncheck lt.pvm\n~~~')), (False, False))

    def test_evidence(self):
        for func in ('validate', 'is_valid'):
            for source in (f'import stdnum.lt.pvm\nstdnum.lt.pvm.{func}(x)', f'import stdnum.lt.pvm as c\nc.{func}(x)', f'from stdnum.lt import pvm as c\nc.{func}(x)', f'from stdnum.lt.pvm import {func} as v\nv(x)'):
                self.assertTrue(evidence(source), source)
        for source in ('validate_lithuanian_pvm(x)', 'is_valid_lt_pvm(x)', 'check_pvm_moketojo_kodas(x)', 'verify_lithuania_pvm(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.lt.pvm import validate as v\nv = other\nv(x)', 'from stdnum.lt import pvm as c\nc = other\nc.validate(x)', 'validate_lt_pvm = other\nvalidate_lt_pvm(x)', 'broken !', 'from stdnum.lt import pvm\npvm.compact(x)', 'from stdnum.lt import pvm\npvm.calc_check_digit(x)'):
            self.assertFalse(evidence(source), source)
        for module in ('stdnum.lt.asmens', 'stdnum.li.peid', 'stdnum.luhn', 'stdnum.vatin'):
            package, name = module.rsplit('.', 1)
            for source in (f'import {module}\n{module}.validate(x)', f'import {module} as c\nc.is_valid(x)', f'from {module} import validate as validate_lt_pvm\nvalidate_lt_pvm(x)', f'from {package} import {name} as c\nc.validate(x)'):
                self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Lithuanian PVM.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.lt.pvm import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'lt_pvm_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-lt-pvm-validation-claim-false'
            self.assertEqual(run().returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Lithuanian PVM.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.lt.pvm import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-lt-pvm-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check VAT number.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 2)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 2)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'lt_pvm_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))
        for args in (['audit', str(ROOT)], [str(ROOT)]):
            result = subprocess.run([sys.executable, '-m', 'lt_pvm_validation_claim_audit'] + args, env=env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.lt import pvm
        for name in ('compact', 'calc_check_digit', 'validate', 'is_valid'):
            self.assertTrue(callable(getattr(pvm, name)))
        for name in ('format', 'checksum', 'calc_check_digits', 'info', 'split', 'mask', 'get_type', 'convert', 'to_vat'):
            self.assertFalse(hasattr(pvm, name), name)

    def test_compact_and_calc(self):
        from stdnum.lt import pvm
        for value, expected in (('119511515', '119511515'), ('LT 100001919017', '100001919017'), ('lt100001919017', '100001919017'), ('LT-119511515', '119511515'), ('119-511-515', '119511515'), ('LTLT119511515', 'LT119511515'), ('LT', ''), ('', ''), ('11951151.5', '11951151.5'), ('11951151_5', '11951151_5'), ('+119511515', '+119511515'), ('119511515LT', '119511515LT'), ('\uff2c\uff34' + '119511515', '\uff2c\uff34' + '119511515'), ('\uff11\uff11\uff19\uff15\uff11\uff11\uff15\uff11\uff15', '119511515')):
            self.assertEqual(pvm.compact(value), expected)
        for value, expected in (('', '0'), ('11951151', '5'), ('10000191901', '7'), ('10000480161', '0')):
            self.assertEqual(pvm.calc_check_digit(value), expected)
        with self.assertRaises(ValueError):
            pvm.calc_check_digit('abcdefgh')

    def test_valid_and_errors(self):
        from stdnum.lt import pvm
        from stdnum.exceptions import InvalidChecksum, InvalidComponent, InvalidFormat, InvalidLength
        for value, expected in (('119511515', '119511515'), ('LT 100001919017', '100001919017'), ('100004801610', '100004801610'), ('lt100001919017', '100001919017'), ('LT-119511515', '119511515'), ('1195 11515', '119511515'), ('\t119511515\t', '119511515'), ('119511515\n', '119511515'), ('\uff11\uff11\uff19\uff15\uff11\uff11\uff15\uff11\uff15', '119511515')):
            self.assertEqual(pvm.validate(value), expected)
            self.assertTrue(pvm.is_valid(value))
        for error, values in ((InvalidFormat, ('', 'LT', '12a', '11951151a', '11951151.5', '11951151_5', '+119511515', 'LTLT119511515', '119511515LT', '\uff2c\uff34' + '119511515')), (InvalidLength, ('12345678', '1234567890', '12345678901', '1234567890123', 'LT11951151')), (InvalidComponent, ('119511525', '000000000', '100001919027')), (InvalidChecksum, ('119511514', '100001919018', '000000010'))):
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(error):
                        pvm.validate(value)
                    self.assertFalse(pvm.is_valid(value))
