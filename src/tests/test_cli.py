import os
import subprocess
import sys
import tempfile
import unittest

src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGRAM = '#include <struix.h>\nint twice(int x) { return 2 * x; }\nint main() { PRINT("hi there"); return twice(21); }\n'


class CommandLineTest(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def write(self, name, text):
        with open(os.path.join(self.folder.name, name), 'w', encoding='utf-8') as file:
            file.write(text)

    def run_script(self, script, *args, stdin=''):
        """Run a script from a directory that is unrelated to the interpreter."""
        env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
        result = subprocess.run([sys.executable, os.path.join(src_dir, script), *args], cwd=self.folder.name,
                                input=stdin, capture_output=True, encoding='utf-8', timeout=60, env=env)
        return result.returncode, result.stdout, result.stderr

    def test_compile_and_run(self):
        self.write('example.c', PROGRAM)
        self.assertEqual(self.run_script('struixCC.py', 'example.c', '-o', 'example.sx'), (0, '', ''))
        for script in ('struixTerp.py', 'sxL.py'):
            self.assertEqual(self.run_script(script, 'example.sx'), (0, 'hi there\n42\n', ''))

    def test_execute(self):
        self.write('example.c', PROGRAM)
        self.assertEqual(self.run_script('struixCC.py', '-x', 'example.c'), (0, 'hi there\n42\n', ''))
        self.assertEqual(os.listdir(self.folder.name), ['example.c'])

    def test_compile_to_stdout(self):
        self.write('example.c', 'int main() { return 5; }')
        code, output, _ = self.run_script('struixCC.py', 'example.c')
        self.assertEqual(code, 0)
        self.assertIn('DEF main', output)
        self.assertTrue(output.endswith('main PRINT\n'))

    def test_compile_error_writes_no_file(self):
        self.write('example.c', 'int main() { return b; }')
        code, output, errors = self.run_script('struixCC.py', 'example.c', '-o', 'example.sx')
        self.assertEqual((code, output), (1, ''))
        self.assertEqual(errors.count("Undefined variable 'b'"), 1)
        self.assertNotIn('Traceback', errors)
        self.assertEqual(os.listdir(self.folder.name), ['example.c'])

    def test_program_without_main(self):
        self.write('lib.c', 'int f() { return 5; }')
        code, output, _ = self.run_script('struixCC.py', 'lib.c')
        self.assertEqual(code, 0)
        self.assertNotIn('main', output)
        self.assertEqual(self.run_script('struixCC.py', '-x', 'lib.c')[0], 1)

    def test_missing_file(self):
        for script in ('struixTerp.py', 'struixCC.py'):
            code, _, errors = self.run_script(script, 'missing')
            self.assertEqual(code, 1)
            self.assertIn('missing', errors)
            self.assertNotIn('Traceback', errors)

    def test_failing_program(self):
        self.write('bad.sx', '1 PRINT\nBOGUS\n2 PRINT')
        code, output, errors = self.run_script('struixTerp.py', 'bad.sx')
        self.assertEqual((code, output), (1, '1\n'))
        self.assertIn("'BOGUS' at line 2", errors)

    def test_utf8(self):
        self.write('text.sx', '"\u00e9\u4e16" PRINT')
        self.assertEqual(self.run_script('struixTerp.py', 'text.sx')[1], '\u00e9\u4e16\n')

    def test_library_in_working_directory(self):
        os.mkdir(os.path.join(self.folder.name, 'lib'))
        self.write('lib/mine.sxlib', 'DEF mine 7 END')
        self.write('use.sx', 'IMPORT mine IMPORT random mine PRINT')
        self.assertEqual(self.run_script('struixTerp.py', 'use.sx'), (0, '7\n', ''))

    def test_repl(self):
        code, output, _ = self.run_script('repl.py', stdin='DEF inc\n1 +\nEND\n5 inc PRINT\nEXIT\n')
        self.assertEqual(code, 0)
        self.assertIn('6\n', output)


if __name__ == '__main__':
    unittest.main()
