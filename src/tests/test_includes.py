import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from struixCC import CompilationError, LIBRARY_FUNCTIONS, StruixCC, find_words
from struixCPP import INCLUDE_DIR
from struixLang.struixCLib import libraryWords
from struixLang.struixPrimitives import AddWords
from struixLang.struixTerp import Terp


def open_text(path):
    """Return the contents of a file."""
    with open(path, encoding='utf-8') as file:
        return file.read()


class ProgramTest(unittest.TestCase):
    """Compiles programs from files in a temporary working directory."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def write(self, **files):
        """Write files. In the names, __ stands for a slash and _ for a dot."""
        for name, text in files.items():
            path = name.replace('__', '/').replace('_', '.')
            os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
            with open(path, 'w', encoding='utf-8') as file:
                file.write(text)

    def compile(self, *paths, include_paths=()):
        """Compile files. Returns the compiler and the code."""
        sources = []
        for path in paths or ['main.c']:
            with open(path, encoding='utf-8') as file:
                sources.append((path, file.read()))
        compiler = StruixCC()
        with contextlib.redirect_stderr(io.StringIO()):
            return compiler, compiler.compile_files(sources, include_paths)

    def run_files(self, *paths, include_paths=(), stdin='', setup=''):
        """Compile and run files. Returns the result of main and the printed text."""
        _, code = self.compile(*paths, include_paths=include_paths)
        terp = Terp()
        AddWords(terp)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch('sys.stdin', io.StringIO(stdin)):
            terp.run(f'{setup}\n{code}\nmain')
        return terp.stack.pop(), printed.getvalue()

    def run_main(self, code, **options):
        """Compile and run one file."""
        self.write(main_c=code)
        return self.run_files(**options)

    def assert_error(self, expected, *paths, **options):
        """Check that the program does not compile, and that a message has the expected text."""
        with self.assertRaises(CompilationError) as context:
            self.compile(*paths, **options)
        self.assertIn(expected, str(context.exception))
        return str(context.exception)


class HeaderTest(ProgramTest):

    def test_macro_and_prototype(self):
        # The example of the specification
        self.write(utils_h='#define PI 3.14\nint add(int a, int b);\n')
        code = '#include "utils.h"\nint main() { int x = add(5, 10); return x + (PI > 3); }\n'
        self.assertEqual(self.run_main(code + 'int add(int a, int b) { return a + b; }')[0], 16)

    def test_header_included_twice(self):
        body = 'int counter = 4;\n'
        for header in (f'#ifndef A_H\n#define A_H\n{body}#endif\n', f'#pragma once\n{body}'):
            with self.subTest(header=header):
                self.write(a_h=header, b_h='#include "a.h"\n')
                code = '#include "a.h"\n#include "b.h"\n#include "a.h"\nint main() { return counter; }'
                self.assertEqual(self.run_main(code)[0], 4)

    def test_guard_with_else(self):
        self.write(a_h='#ifndef A\n#define A\nint x = 1;\n#else\nint y = 2;\n#endif\n')
        self.assertEqual(self.run_main('#include "a.h"\n#include "a.h"\nint main() { return x + y; }')[0], 3)

    def test_nested_and_relative(self):
        self.write(lib__a_h='#include "inner/b.h"\n#include "c.h"\n', lib__inner__b_h='#include "../d.h"\n',
                   lib__c_h='#define C 2\n', lib__d_h='#define D 30\n', c_h='#define C 9\n')
        self.assertEqual(self.run_main('#include "lib/a.h"\nint main() { return C + D; }')[0], 32)

    def test_source_in_a_folder(self):
        self.write(project__main_c='#include "a.h"\nint main() { return A; }', project__a_h='#define A 6\n')
        self.assertEqual(self.run_files('project/main.c')[0], 6)

    def test_search_order(self):
        self.write(x_h='#define X 1\n', one__x_h='#define X 2\n', two__x_h='#define X 3\n', two__math_h='#define X 4\n')
        for name, folders, result in [('"x.h"', ['one', 'two'], 1), ('<x.h>', ['one', 'two'], 2),
                                      ('<x.h>', ['two', 'one'], 3), ('<math.h>', ['one', 'two'], 4)]:
            with self.subTest(name=name, folders=folders):
                code = f'#include {name}\nint main() {{ return X; }}'
                self.assertEqual(self.run_main(code, include_paths=folders)[0], result)

    def test_restricted_includes(self):
        self.write(secret_h='int secret;\n', ok__a_h='#include "sub/b.h"\n', ok__sub__b_h='#pragma once\nint b = 4;\n',
                   ok__out_h='#include "../secret.h"\n', ok2__c_h='int c;\n')
        options = {'include_paths': ['ok'], 'restrict_includes': True}

        def compile_main(code):
            with contextlib.redirect_stderr(io.StringIO()):
                return StruixCC().compile(code, 'main.c', **options)
        self.assertIn('VAR b', compile_main('#include <a.h>\n#include <stdio.h>\n#include "sub/../a.h"\n'))
        secret = os.path.realpath('secret.h').replace(os.sep, '/')
        for name in ('"secret.h"', f'"{secret}"', f'<{secret}>', '<../secret.h>', '<out.h>', '<../ok2/c.h>',
                     '"none.h"', '"../none.h"'):
            with self.subTest(name=name), self.assertRaises(CompilationError) as context:
                compile_main(f'#include {name}\n')
            self.assertIn('not found in the allowed folders', str(context.exception))
            self.assertNotIn(INCLUDE_DIR, str(context.exception))
        try:
            os.symlink(secret, 'ok/link.h')
        except OSError:
            return  # Windows can forbid links
        with self.assertRaises(CompilationError):
            compile_main('#include <link.h>\n')

    def test_restricted_includes_open_no_other_path(self):
        """Even looking for a network path opens a connection, so the program must not reach the file system with it."""
        self.write(ok__a_h='int a;\n')
        paths = []

        def record(function):
            def recorder(path, *args, **kwargs):
                paths.append(os.fspath(path) if not isinstance(path, int) else '')
                return function(path, *args, **kwargs)
            return recorder
        names = ['//host/share/x.h', '//?/UNC/host/share/x.h', '../../host/x.h', 'sub/../../host/x.h']
        if os.sep == '\\':  # Elsewhere, this is the name of a file in the allowed folder
            names.append(r'\\host\share\x.h')
        codes = [f'#include {quotes[0]}{name}{quotes[1]}\n' for name in names for quotes in ('""', '<>')]
        codes += ['#define H "//host/share/x.h"\n#include H\n', '#line 1 "//host/share/x.h"\nint f(void);\nint f(int x);\n']
        for code in codes:
            with self.subTest(code=code), contextlib.redirect_stderr(io.StringIO()), \
                    mock.patch('os.path.realpath', record(os.path.realpath)), mock.patch('os.path.isfile', record(os.path.isfile)), \
                    mock.patch('os.stat', record(os.stat)), mock.patch('builtins.open', record(open)):
                with self.assertRaises(CompilationError):
                    StruixCC().compile(code, 'main.c', include_paths=['ok'], restrict_includes=True)
            self.assertEqual([path for path in paths if 'host' in path], [])
        self.assertTrue(paths)

    def test_restricted_includes_hide_folders(self):
        self.write(ok__a_h='int a\nint b;\n', ok__b_h='int b = c;\n')
        for code, expected in [('#define size_t 5 +\n#include <stddef.h>\n', '<stddef.h>:'), ('#include <a.h>\n', 'Syntax error: a.h:'),
                               ('#include <b.h>\n', '(b.h, line 1)')]:
            with self.subTest(code=code), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(CompilationError) as context:
                    StruixCC().compile(code, 'main.c', include_paths=[os.path.realpath('ok')], restrict_includes=True)
                self.assertIn(expected, str(context.exception))
                self.assertNotIn(INCLUDE_DIR, str(context.exception))
                self.assertNotIn('ok/', str(context.exception))

    def test_restricted_includes_on_the_command_line(self):
        self.write(main_c='#include "a.h"\nint main() { return A; }', a_h='#define A 5\n')

        def run_script(*args):
            result = subprocess.run([sys.executable, os.path.join(src_dir, 'struixCC.py'), 'main.c', '-x', *args],
                                    capture_output=True, encoding='utf-8', timeout=60)
            return result.returncode, result.stdout
        self.assertEqual(run_script('--restrict-includes'), (1, ''))
        self.assertEqual(run_script('--restrict-includes', '-I', '.'), (0, '5\n'))

    def test_include_from_macro(self):
        self.write(x_h='#define X 5\n')
        self.assertEqual(self.run_main('#define H "x.h"\n#include H\nint main() { return X; }')[0], 5)

    def test_missing_header(self):
        self.write(main_c='#include "a.h"\n', a_h='\n#include "none.h"\n')
        message = self.assert_error("Header 'none.h' not found in ", include_paths=['extra'])
        self.assertIn('(a.h, line 2)', message)
        self.assertIn('/extra, ', message)
        self.assertIn(INCLUDE_DIR, message)

    def test_include_cycle(self):
        self.write(main_c='#include "a.h"\n', a_h='#include "b.h"\n#include "b.h"\n', b_h='#include "a.h"\n')
        self.assertRegex(self.assert_error('nested too deeply'), r'a\.h -> b\.h -> a\.h|b\.h -> a\.h -> b\.h')

    def test_guarded_cycle(self):
        self.write(a_h='#pragma once\n#include "b.h"\n#define A 1\n', b_h='#pragma once\n#include "a.h"\n#define B 2\n')
        self.assertEqual(self.run_main('#include "a.h"\nint main() { return A + B; }')[0], 3)

    def test_error_positions(self):
        self.write(bad_h='int f(void);\nint g(int;\n', main_c='#include "bad.h"\nint main() { return 0; }')
        self.assert_error('Syntax error: bad.h:2')
        self.write(ok_h='#define A 1\nint f(void);\n',
                   main_c='#include "ok.h"\n/* one\n two\n three */ int g; // "\nint main() {\n  return b;\n}')
        self.assert_error("Undefined variable 'b' (main.c, line 6)")
        self.write(main_c='#include "ok.h"\nint a; /* one\n two\n three */ struct S t;')
        self.assert_error("(main.c, line 4)")
        # Without a file name, only the line is known
        with self.assertRaises(CompilationError) as context, contextlib.redirect_stderr(io.StringIO()):
            StruixCC().compile('#include "ok.h"\nint main() { return b; }')
        self.assertIn("Undefined variable 'b' (line 2)", str(context.exception))

    def test_macros(self):
        code = r'''
        #define SQUARE(x) ((x) * (x))
        #define JOIN(a, b) a##b
        #define TEXT(x) #x
        #define LONG 1 + /* a
            comment */ \
            2
        #if SQUARE(3) == 9 && !defined(OTHER)
        int JOIN(val, ue) = LONG;
        #else
        #error unreachable
        #endif
        int main() { char *s = TEXT(a "\x41" b); return value * 100 + s[3]; }
        '''
        self.assertEqual(self.run_main(code)[0], 392)

    def test_directive_errors(self):
        for code, message in [('#error too old', '#error too old (main.c, line 1)'), ('#bogus', "'#bogus'"),
                              ('#if 1', 'Unterminated'), ('#endif', 'Misplaced'), ('#if', "'#if'"),
                              ('#include', 'Malformed #include'), ('#include <a', 'Malformed #include'),
                              ('#define', "'#define'"), ('#define F(a, b) a\nint x = F(1);', 'requires 2 arguments')]:
            with self.subTest(code=code):
                self.write(main_c=code + '\n')
                self.assert_error(message)

    def test_constant_expressions(self):
        code = '#define N 21\nint a[N / 2 % 7]; int main() { switch (-3) { case -7 / 2: return 1; } return 0; }'
        self.assertEqual(self.run_main(code)[0], 1)


class DeclarationTest(ProgramTest):

    def test_two_files(self):
        self.write(utils_h='#pragma once\nextern int calls;\ntypedef int Number;\nNumber add(Number a, Number b);\n',
                   utils_c='#include "utils.h"\nint calls = 0;\nint add(int a, int b) { calls++; return a + b; }\n',
                   main_c='#include "utils.h"\nint main() { add(1, 2); return add(3, 4) * 10 + calls; }\n')
        for paths in (['main.c', 'utils.c'], ['utils.c', 'main.c']):
            self.assertEqual(self.run_files(*paths)[0], 72)

    def test_static_names(self):
        self.write(a_c='static int n = 1; static int helper() { return n; } int a() { return helper(); }',
                   main_c='int a(void); static int n = 20; static int helper(void);\n'
                          'int main() { return a() + helper(); } static int helper() { return n; }')
        self.assertEqual(self.run_files('a.c', 'main.c')[0], 21)

    def test_link_errors(self):
        for a, b, message in [
                ('int f() { return 1; }', 'int f() { return 2; }', "'f' is already defined (a.c, line 1)"),
                ('int x = 1;', 'int x = 2;', "'x' is already defined (a.c, line 1)"),
                ('int f(int a) { return a; }', 'int f(float a);', "'f' does not match"),
                ('int f(int a) { return a; }', 'float f(int a);', "'f' does not match"),
                ('int f(int a) { return a; }', 'int f(int a, int b);', "'f' does not match"),
                ('int f(char *a) { return 0; }', 'int f(int *a);', "'f' does not match"),
                ('int x;', 'extern float x;', "'x' does not match"),
                ('int x;', 'int x() { return 1; }', "'x' is already declared as a function"),
                ('int f() { return 1; }', 'int g() { return f(); }', 'not declared in this one (b.c, line 1)'),
                ('', 'extern int x; int g() { return x; }', 'no file defines it (b.c, line 1)')]:
            with self.subTest(a=a, b=b):
                self.write(a_c=a, b_c=b)
                self.assert_error(message, 'a.c', 'b.c')

    def test_conflicts_in_one_file(self):
        for code, message in [('int f(int a); int f(float a) { return 0; }', 'does not match'),
                              ('int x; int x;', "'x' is already defined"),
                              ('int f(); static int f() { return 1; }', "without 'static'"),
                              ('extern int x; static int x;', "without 'static'"),
                              ('typedef int T; typedef float T;', 'already defined differently')]:
            with self.subTest(code=code):
                self.write(main_c=code)
                self.assert_error(message)

    def test_error_in_shared_header_is_reported_once(self):
        self.write(a_h='struct S { int x; };\n', a_c='#include "a.h"\n', b_c='#include "a.h"\n')
        self.assertEqual(self.assert_error("'Struct'", 'a.c', 'b.c').count('Struct'), 1)

    def test_extern(self):
        self.assertEqual(self.run_main('extern int x, unused; extern int a[]; int main() { return x + a[1]; }\n'
                                       'int x = 5; extern int x; int a[2] = {1, 2};')[0], 7)

    def test_typedef(self):
        code = '''
        typedef int Number, Row[3]; typedef char Letter; typedef Letter *Text; typedef Number *Pointer;
        int sum(Row r) { Number i, s = 0; for (i = 0; i < 3; i++) s += r[i]; return s; }
        int first(Pointer p) { return p[0]; }
        int main() {
            Row grid[2] = {{1, 2, 3}, {4, 5, 6}}; Text t = "AB"; Letter name[] = "C";
            typedef float Number; Number half = 1; half /= 2;
            { int Text = 1; half += Text; }
            return sum(grid[1]) * 1000 + first(grid[0]) * 100 + t[1] + name[0] - 133 + (half == 1.5) * 5;
        }
        '''
        self.assertEqual(self.run_main(code)[0], 15105)

    def test_array_parameters_are_pointers(self):
        code = '''
        int last(int a[], int n) { int b[1] = {7}; int r = a[n - 1]; a = b; return r * 10 + a[0]; }
        int corner(int m[][2], int k[9]) { return m[1][1] + k[0]; }
        int last(int *a, int n);
        int main() { int a[2] = {1, 2}; int m[2][2] = {{1, 2}, {3, 4}}; return last(a, 2) * 100 + corner(m, a) + a[0]; }
        '''
        self.assertEqual(self.run_main(code)[0], 2706)

    def test_trace(self):
        self.write(a_h='typedef int T;\nextern int data[];\nT a(T x);\n',
                   a_c='#include "a.h"\nint data[2] = {1, 2};\nstatic T f(T n) { typedef T U; U i = n; return data[i]; }\n'
                       'T a(T x) { return f(x); }\n',
                   main_c='#include "a.h"\nstatic T f(T m) { return a(m); }\nint main() { return f(1); }\n')
        sources = [(path, open_text(path)) for path in ('main.c', 'a.c')]
        compiler, steps = StruixCC(), []
        code = compiler.compile_files(sources, trace=True)
        terp = Terp()
        AddWords(terp)
        terp.addWords({'V.STEP': lambda terp: steps.append(compiler.trace.steps[terp.stack.pop()])})
        terp.run(f'{code}\nmain')
        self.assertEqual(terp.stack.pop(), 2)
        self.assertEqual([(step['file'], step['line'], step['function']) for step in steps if step['kind'] == 'call'],
                         [('main.c', 3, 'main'), ('main.c', 2, 'f$2'), ('a.c', 4, 'a'), ('a.c', 3, 'f$3')])
        self.assertEqual(compiler.trace.variables['']['data']['type'], ('array', 'int', 2))
        self.assertEqual([list(compiler.trace.variables[name]) for name in ('f$2', 'f$3')], [['m'], ['n', 'i']])
        # A single file takes the same arguments
        compiler = StruixCC()
        compiler.compile(open_text('a.c'), 'a.c', trace=True)
        self.assertEqual(compiler.trace.steps[-1]['file'], 'a.c')

    def test_undefined_prototype_is_a_word(self):
        self.write(main_c='#include <struix.h>\nvoid SHOW(char *s); int unused(int x);\nint main() { SHOW("a"); SHOW("b"); return 0; }')
        compiler, _ = self.compile()
        self.assertEqual(compiler.warnings,
                         ["Function 'SHOW' is not defined, it has to be a struixLang word (main.c, line 3)"])
        self.assertEqual(self.run_files(setup='DEF SHOW PRINT END'), (0, 'a\nb\n'))


class LibraryTest(ProgramTest):

    def run_body(self, body, **options):
        """Run statements in a main function with all headers."""
        headers = ''.join(f'#include <{name}>\n' for name in sorted(os.listdir(INCLUDE_DIR)))
        return self.run_main(f'{headers}int main(void) {{ {body} }}', **options)

    def test_headers_match_the_library(self):
        self.assertEqual({f'C.{name.upper()}' for name in LIBRARY_FUNCTIONS}, set(libraryWords()))
        for header in os.listdir(INCLUDE_DIR):
            self.assertEqual(self.run_main(f'#include <{header}>\n#include <{header}>\nint main() {{ return 3; }}')[0], 3)

    def test_printf(self):
        # The expected text is that of glibc
        for args, text in [('"plain"', 'plain'), ('"%d|%i|%5d|%-5d|%05d|%+d", 1, -2, 3, 4, -5, 6', '1|-2|    3|4    |-0005|+6'),
                           (r'"%5.2f|%f|%.0f|%8.3e|%g\n", 3.14159, 0.5, 2.5, 12345.678, 0.0001', ' 3.14|0.500000|2|1.235e+04|0.0001\n'),
                           ('"%s|%6s|%-6s|%.2s", "abc", "abc", "abc", "abc"', 'abc|   abc|abc   |ab'),
                           (r'"%c%c|%3c|%%|100%%", 72, 105, 33', 'Hi|  !|%|100%'),
                           ('"%x|%X|%#x|%o|%u|%x", 255, 255, 255, 8, 7, -1', 'ff|FF|0xff|10|7|ffffffff'),
                           ('"%ld %lu %zu %lx", 5L, 6UL, strlen("four"), -1L', '5 6 4 ffffffffffffffff'),
                           ('"%*d|%-*d|%.*f", 4, 7, 3, 8, 1, 2.25', '   7|8  |2.2'),
                           ('"%05.3d|%.0d|%#x|%05s", 7, 0, 0, "a"', '  007||0|    a'),
                           ('"%d %d", 3 > 2, true', '1 1'), ('"é%2s", "é"', 'éé'), ('"%f", -log(0)', 'inf'),
                           ('"a" "b\\0c"', 'ab')]:
            with self.subTest(args=args):
                self.assertEqual(self.run_body(f'return printf({args});'), (len(text.encode('utf-8')), text))

    def test_printf_errors(self):
        for args, message in [('"%d"', 'takes 1 argument(s), got 0'), ('"x", 1', 'takes 0 argument(s), got 1'),
                              ('"%d", 1.5', "'%d' in the format of 'printf' needs an integer, got a floating"),
                              ('"%f", 1', 'needs a floating-point number, got an integer'),
                              ('"%s", 1', 'needs a string, got an integer'), ('"%d", "a"', 'needs an integer, got a string'),
                              ('"%q", 1', "Unsupported conversion '%q'"), ('"50%"', 'Incomplete conversion'),
                              ('', 'expects at least 1 argument(s), got 0')]:
            with self.subTest(args=args):
                self.write(main_c=f'#include <stdio.h>\nint main() {{ printf({args}); return 0; }}')
                self.assert_error(message)
        with self.assertRaisesRegex(Exception, "printf: '%d' needs an integer, got 1.5"):
            self.run_body('char *f = "%d"; printf(f, 1.5); return 0;')

    def test_words_as_arguments(self):
        self.assertEqual(self.run_body('printf("%s %d", CHOICE(), 5); return strlen(CHOICE());', setup='DEF CHOICE "Bob" END'),
                         (3, 'Bob 5'))

    def test_input_and_output(self):
        body = 'int c; while ((c = getchar()) != EOF) putchar(c == 97 ? 65 : c); puts("!"); return c;'
        self.assertEqual(self.run_body(body, stdin='aé\nb'), (-1, 'Aé\nb!\n'))

    def test_strings(self):
        body = '''
        char a[12] = "ab"; char b[12]; strcpy(b, a); strcat(b, "cd"); strcat(b, b); a[0] = 'z';
        printf("%s %d %d", b, (int)strlen(b), strcmp("a", "b") * 100 + strcmp("b", "a") * 10 + strcmp(a, a));
        return strlen(strcpy(a, "")) + (NULL == 0);
        '''
        self.assertEqual(self.run_body(body), (1, 'abcdabcd 8 -90'))
        for body, message in [('char a[3]; strcpy(a, "abc");', 'strcpy: The string needs 4 characters, the array has 3'),
                              ('char a[4] = "ab"; strcat(a, "cd");', 'strcat: The string needs 5'),
                              ('char *s = NULL; strlen(s);', 'strlen: Null pointer'),
                              ('char a[2] = "ab"; puts(a);', 'puts: String without a terminating zero')]:
            with self.subTest(body=body), self.assertRaisesRegex(Exception, message):
                self.run_body(body + ' return 0;')

    def test_stdlib(self):
        body = '''
        int i, ok = 1, a, b; a = rand(); b = rand(); srand(5); int c = rand(); srand(5);
        for (i = 0; i < 20; i++) { int r = rand(); if (i == 0) ok = r == c; if (r < 0 || r > RAND_MAX) ok = 0; }
        return ok * 10 + abs(-3) + (a == b);
        '''
        self.assertEqual(self.run_body(body)[0], 13)
        with self.assertRaises(SystemExit) as context:
            self.run_body('exit(EXIT_FAILURE + 2); return 0;')
        self.assertEqual(context.exception.code, 3)

    def test_math(self):
        for expression, result in [
                ('sqrt(16)', '4.000'), ('pow(2, 10)', '1024.000'), ('pow(-10, 999)', '-inf'), ('pow(0, -1)', 'inf'),
                ('exp(1) - M_E', '0.000'), ('exp(1000)', 'inf'), ('log(M_E)', '1.000'), ('log10(1000)', '3.000'),
                ('log2(8)', '3.000'), ('sin(M_PI / 2)', '1.000'), ('cos(0)', '1.000'), ('tan(0)', '0.000'),
                ('asin(1) * 2 - M_PI', '0.000'), ('acos(1)', '0.000'), ('atan(1) * 4', '3.142'), ('atan2(1, -1)', '2.356'),
                ('fabs(-2)', '2.000'), ('fmod(-7, 3)', '-1.000'), ('floor(-1.5)', '-2.000'), ('ceil(1.2)', '2.000'),
                ('trunc(-1.7)', '-1.000'), ('round(2.5)', '3.000'), ('round(-0.5)', '-1.000'), ('sqrt(-1)', 'nan')]:
            with self.subTest(expression=expression):
                self.assertEqual(self.run_body(f'printf("%.3f", {expression}); return 0;')[1], result)

    def test_constants(self):
        self.assertEqual(self.run_body('return INT_MAX + INT_MIN == -1 && CHAR_BIT == 8 && LLONG_MIN < LONG_MAX;')[0], 1)

    def test_bool(self):
        self.assertEqual(self.run_body('bool a = 5, b, c[2] = {0.5}; b = "x"; a += 3; size_t n = a + b + c[0];'
                                       'printf("%d", a); return n * 10 + !false;'), (31, '1'))

    def test_missing_header(self):
        self.write(main_c='#include <stdio.h>\nint main() { printf("a"); return sqrt(4); }')
        self.assert_error("Function 'sqrt' needs '#include <math.h>' (main.c, line 2)")
        self.write(main_c='int printf(const char *f, ...); int main() { printf("a"); }')
        self.assert_error("Function 'printf' needs '#include <stdio.h>'")
        self.write(a_c='#include <stdio.h>\nvoid f(void) { puts("a"); }', main_c='int main() { puts("b"); }')
        self.assert_error("'#include <stdio.h>' (main.c, line 1)", 'a.c', 'main.c')

    def test_own_function_replaces_the_library(self):
        for header in ('', '#include <string.h>\n'):
            code = f'{header}int strlen(char *s) {{ return 42; }} int main() {{ return strlen("a"); }}'
            self.assertEqual(self.run_main(code)[0], 42)

    def test_sort_program(self):
        code = '''
        #include <stdio.h>
        #define SIZE 6

        void sort(int values[], int n) {
            for (int i = 0; i < n - 1; i++)
                for (int j = 0; j < n - 1 - i; j++)
                    if (values[j] > values[j + 1]) {
                        int t = values[j]; values[j] = values[j + 1]; values[j + 1] = t;
                    }
        }

        int main(void) {
            int values[SIZE] = {5, 2, 9, -1, 7, 0};
            sort(values, SIZE);
            for (int i = 0; i < SIZE; i++) printf("%d%s", values[i], i < SIZE - 1 ? ", " : "\\n");
            return 0;
        }
        '''
        self.assertEqual(self.run_main(code), (0, '-1, 0, 2, 5, 7, 9\n'))

    def test_command_line(self):
        self.write(include__utils_h='int add(int a, int b);\n',
                   utils_c='#include "utils.h"\nint add(int a, int b) { return a + b; }\n',
                   main_c='#include <stdio.h>\n#include "utils.h"\nint main() { printf("%d\\n", add(2, 3)); return 0; }\n')
        env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}

        def run_script(*args):
            result = subprocess.run([sys.executable, os.path.join(src_dir, args[0]), *args[1:]], capture_output=True,
                                    encoding='utf-8', timeout=60, env=env)
            return result.returncode, result.stdout, result.stderr
        self.assertEqual(run_script('struixCC.py', 'main.c', 'utils.c', '-I', 'include', '-x'), (0, '5\n0\n', ''))
        self.assertEqual(run_script('struixCC.py', '-Iinclude', 'main.c', 'utils.c', '-o', 'out.sx'), (0, '', ''))
        self.assertEqual(run_script('struixTerp.py', 'out.sx'), (0, '5\n0\n', ''))
        code, _, errors = run_script('struixCC.py', 'main.c', 'utils.c', '-x')
        self.assertEqual(code, 1)
        self.assertRegex(errors, re.escape("Header 'utils.h' not found"))
        self.assertNotIn('Traceback', errors)



class WordTest(ProgramTest):
    """The use of struixLang words, and of C names that match one of them."""

    ERROR = "struixLang word 'PRINT' needs '#include <struix.h>'"

    def test_words_need_the_header(self):
        body = 'int main() { PRINT("a"); return 0; }'
        for line in ('#include <struix.h>', '#include "struix.h"', '#include <struix.h>\n#include <struix.h>',
                     '#include <stdio.h>\n#include <struix.h>\nvoid PRINT(char *s);'):
            with self.subTest(line=line):
                self.assertEqual(self.run_main(f'{line}\n{body}'), (0, 'a\n'))
        for line in ('', '#include <stdio.h>', 'void PRINT(char *s);', '#if 0\n#include <struix.h>\n#endif'):
            with self.subTest(line=line):
                self.write(main_c=f'{line}\n{body}')
                self.assert_error(self.ERROR)
        # A prototype alone calls nothing
        self.assertEqual(self.run_main('void PRINT(char *s); int main() { return 4; }')[0], 4)

    def test_header_in_an_own_header(self):
        self.write(a_h='#pragma once\n#include "b.h"\n', b_h='#include <struix.h>\n')
        self.assertEqual(self.run_main('#include "a.h"\nint main() { PRINT("a"); return 0; }'), (0, 'a\n'))

    def test_header_counts_for_one_file(self):
        include = '#include <struix.h>\n'
        a, main = 'void a() { PRINT("a"); }', 'void a(); int main() { a(); PRINT("m"); return 0; }'
        for a_include, main_include in ((include, include), (include, ''), ('', include)):
            self.write(a_c=a_include + a, main_c=main_include + main)
            for paths in (['a.c', 'main.c'], ['main.c', 'a.c']):
                with self.subTest(a=a_include, main=main_include, paths=paths):
                    if a_include and main_include:
                        self.assertEqual(self.run_files(*paths), (0, 'a\nm\n'))
                    else:
                        self.assert_error(f"{self.ERROR} ({'main.c' if a_include else 'a.c'}, line 1)", *paths)

    def test_built_in_headers_do_not_enable_words(self):
        folder = os.path.realpath('built-in').replace(os.sep, '/')
        self.write(**{'built-in__struix_h': 'void PRINT();\n', 'built-in__lib_h': '#include <struix.h>\n'})
        words_header = f'{folder}/struix.h'
        with mock.patch('struixCPP.INCLUDE_DIR', folder), mock.patch('struixCPP.WORDS_HEADER', words_header):
            self.write(main_c='#include <lib.h>\nint main() { PRINT("a"); return 0; }')
            self.assert_error(self.ERROR)
            self.write(main_c='#include <lib.h>\n#include <struix.h>\nint main() { PRINT("a"); return 0; }')
            self.assertEqual(self.run_files(), (0, 'a\n'))

    def test_undeclared_functions(self):
        for include in ('', '#include <struix.h>\n'):
            self.write(main_c=include + 'int main() { return prinft(1); }')
            self.assert_error("Function 'prinft' is not declared")
        self.write(main_c='int f(int x); int main() { return f(1); }')
        self.assert_error("Function 'f' is declared, but not defined")

    def test_reserved_words_cannot_be_called(self):
        for word in ('CONST', 'NEXT', 'TIMES', 'RUN', 'IFFALSE', 'MAP', 'FOREACH', 'INCR', 'DECR', 'DUP', 'WHILE'):
            for include in ('', '#include <struix.h>\n'):
                with self.subTest(word=word, include=include):
                    self.write(main_c=f'{include}int main() {{ int x = 1; {word}(5); x = 2; return x; }}')
                    message = self.assert_error(f"struixLang word '{word}' cannot be called from C")
                    self.assertNotIn('struix.h', message)

    def test_prototypes_of_words(self):
        with open(os.path.join(INCLUDE_DIR, 'struix.h'), encoding='utf-8') as file:
            names = re.findall(r'^\w[\w *]*?(\w+)\([^()]*\);$', file.read(), flags=re.MULTILINE)
        self.assertGreater(len(names), 20)
        self.assertLessEqual(set(names), find_words())
        code = r"""
        #include <stdio.h>
        #include <struix.h>
        int main() {
            int r = RANDINT(3, 3), n; char *s = STRCAT("ab", SUBSTR("xcdx", 1, 3));
            n = INPUT(); double t = RANDOM();
            printf("%s %d %.1f %d %d", s, STRLEN(s), SIN(0) + COS(0) + TAN(0) + LOG(1) + EXP(0), n, t < 1);
            printf(" %d", CURRENT_TIME() > 0 && FORMAT_TIME(0, "%Y")[0]); SLEEP(0);
            return SHL(r, 2) + SHR(8, 3) + BITAND(6, 3) + BITOR(1, 2) + BITXOR(3, 1);
        }
        """
        self.assertEqual(self.run_main(code, stdin='7\n'), (20, 'abcd 4 2.0 7 1 1'))
        self.write(main_c='#include <struix.h>\nint main() { return RANDINT(1); }')
        self.assert_error("'RANDINT' expects 2 argument(s), got 1")

    def test_every_word_as_a_name(self):
        """Each word can name a function, parameter, local variable, global variable and array."""
        words = sorted(word for word in find_words() if re.fullmatch(r'[A-Za-z_]\w*', word))
        self.assertTrue({'PRINT', 'DUP', 'COPY', 'FOR', 'SWAP', 'END', 'VAR', 'STRLEN', 'TRUE'} <= set(words))
        for include in ('', '#include <struix.h>\n'):
            functions = ''.join(f'int {word}(int {word}) {{ return {word} + {index}; }}\n'
                                for index, word in enumerate(words))
            calls = ' + '.join(f'{word}(1)' for word in words)
            self.assertEqual(self.run_main(f'{include}{functions}int main() {{ return {calls}; }}')[0],
                             sum(index + 1 for index in range(len(words))))
            variables = ''.join(f'int {word} = {index}; ' for index, word in enumerate(words))
            total = ' + '.join(words)
            result = sum(range(len(words)))
            self.assertEqual(self.run_main(f'{include}{variables} int main() {{ return {total}; }}')[0], result)
            self.assertEqual(self.run_main(f'{include}int main() {{ {variables} return {total}; }}')[0], result)
            arrays = ''.join(f'int {word}[2] = {{0, {index}}}; ' for index, word in enumerate(words))
            total = ' + '.join(f'{word}[1]' for word in words)
            self.assertEqual(self.run_main(f'{include}int main() {{ {arrays} return {total}; }}')[0], result)

    def test_names_in_a_program(self):
        code = """
        #include <stdio.h>
        #include <string.h>
        int SWAP[2] = {1, 2};
        int COPY(int DUP[], int END) { int FOR, ITEM = 0; for (FOR = 0; FOR < END; FOR++) ITEM += DUP[FOR]; return ITEM; }
        int RETURN(int WHILE) { return WHILE < 2 ? 1 : WHILE * RETURN(WHILE - 1); }
        void PRINT(char *TOSTR) { int STORE = strlen(TOSTR); printf("<%s %d>", TOSTR, STORE); }
        int main() {
            int DUP = 3; DUP++; { int DUP = 9; DUP--; }
            switch (DUP) { case 4: SWAP[0] += 10; break; default: SWAP[0] = 0; }
            PRINT("word"); PRINT("a");
            return COPY(SWAP, 2) * 1000 + RETURN(5) + DUP;
        }
        """
        for include in ('', '#include <struix.h>\n'):
            self.assertEqual(self.run_main(include + code), (13124, '<word 4><a 1>'))

    def test_names_of_the_library(self):
        """The program's own definition wins, also over a function that an included header declares."""
        code = """
        #include <stdio.h>
        #include <string.h>
        #include <stdlib.h>
        int puts(const char *s) { return printf("[%s]", s); }
        size_t strlen(const char *s) { return 42; }
        int STRLEN(int PRINTF) { int abs = 1; return PRINTF + abs; }
        int main() { puts("own"); return strlen("a") * 100 + STRLEN(4) + abs(-20); }
        """
        self.assertEqual(self.run_main(code), (4225, '[own]'))

    def test_names_in_several_files(self):
        self.write(a_c='int DUP = 5; static int PRINT(int x) { return x + DUP; } int EXIT(int x) { return PRINT(x); }',
                   main_c='#include <struix.h>\nextern int DUP; int EXIT(int x);\n'
                          'int main() { PRINT("word"); DUP++; return EXIT(1); }')
        for paths in (['a.c', 'main.c'], ['main.c', 'a.c']):
            self.assertEqual(self.run_files(*paths), (7, 'word\n'))

    def test_own_print_and_the_command_line(self):
        # The command line uses the word PRINT to show the result of main
        self.write(main_c='int PRINT(int x) { return x; } int main() { return PRINT(6); }')
        result = subprocess.run([sys.executable, os.path.join(src_dir, 'struixCC.py'), 'main.c', '-x'],
                                capture_output=True, encoding='utf-8', timeout=60)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '6\n', ''))


if __name__ == '__main__':
    unittest.main()
