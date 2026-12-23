"""Helpers for the tests that run C programs."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from struixCC import CompilationError, StruixCC
from struixLang.struixPrimitives import AddWords
from struixLang.struixTerp import ProgramError, Terp


class CProgramTest(unittest.TestCase):
    """Runs C programs given as text. Line 1 is the first line after a leading line break."""

    def run_c(self, code, stdin='', setup=''):
        """Compile and run a program. Returns the result of main and the printed text."""
        with contextlib.redirect_stderr(io.StringIO()):
            program = StruixCC().compile(code.lstrip('\n'), 'main.c')
        terp = Terp()
        AddWords(terp)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch('sys.stdin', io.StringIO(stdin)):
            terp.run(f'{setup}\n{program}\nmain')
        return terp.stack.pop(), printed.getvalue()

    def assert_result(self, code, expected, **options):
        """Check the result of main."""
        self.assertEqual(self.run_c(code, **options)[0], expected)

    def assert_fault(self, code, message, line, **options):
        """Check that a program compiles, but stops with a message that ends with the C line."""
        with self.assertRaises(ProgramError) as context:
            self.run_c(code, **options)
        self.assertIn(message, str(context.exception))
        self.assertTrue(str(context.exception).endswith(f'(main.c, line {line})'), str(context.exception))

    def assert_rejected(self, code, message):
        """Check that a program does not compile."""
        with self.assertRaises(CompilationError) as context:
            self.run_c(code)
        self.assertIn(message, str(context.exception))


def run_command_line(code):
    """Run a program with struixCC.py -x. Returns the exit status, the output and the error output."""
    with tempfile.TemporaryDirectory() as folder:
        with open(os.path.join(folder, 'my file.c'), 'w', encoding='utf-8') as file:
            file.write(code)
        result = subprocess.run([sys.executable, os.path.join(src_dir, 'struixCC.py'), '-x', 'my file.c'], cwd=folder,
                                capture_output=True, encoding='utf-8', timeout=60)
    return result.returncode, result.stdout, result.stderr
