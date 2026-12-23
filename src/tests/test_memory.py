import os
import subprocess
import sys
import tempfile
import unittest

from c_programs import CProgramTest, src_dir


class MemoryTest(CProgramTest):

    def test_out_of_bounds(self):
        for access, message in [('a[3]', "Index 3 is outside 'a', which has elements 0 to 2"),
                                ('a[-1]', "Index -1 is outside 'a'"), ('a[i]', 'Index 7 is outside'),
                                ('a[i] = 1', 'Index 7 is outside'), ('a[-1] = 1', 'Index -1 is outside'),
                                ('a[3]++', 'Index 3 is outside'), ('a[3] += 1', 'Index 3 is outside'),
                                ('b[1]', "Index 1 is outside 'b', which has only element 0"),
                                ('m[1][2]', "Index 2 is outside 'm'"), ('m[2][0]', "Index 2 is outside 'm'"),
                                ('p[3]', "Index 3 is outside 'a'"), ('s[3]', 'Index 3 is outside the string constant')]:
            with self.subTest(access=access):
                self.assert_fault('int main() {\nint a[3] = {0}, b[1] = {0}, m[2][2] = {{0}}, *p = a, i = 7; char *s = "ab";\n'
                                  f'{access};\nreturn 0; }}', message, 3)

    def test_rows_of_arrays(self):
        self.assert_result('''
        int sum(int row[], int n) { int s = 0; while (n) s += row[--n]; return s; }
        void set(int m[][3]) { m[1][0] = 40; }
        int main() { int m[2][3] = {{1, 2, 3}, {4, 5, 6}}; set(m); int *p = m[1]; p[1] = 50; return sum(m[1], 3) + sum(m[0], 3); }
        ''', 102)
        self.assert_fault('int f(int row[]) {\nreturn row[3]; }\nint main() { int m[2][3] = {{0}}; return f(m[0]); }',
                          "Index 3 is outside 'm', which has elements 0 to 2", 2)

    def test_returned_local_array(self):
        self.assert_fault('int *f() { int a[2] = {1, 2}; return a; }\nint main() { int *p = f();\nreturn p[0]; }',
                          "'a' no longer exists, as its function has returned", 3)
        self.assert_fault('char *f() { char s[] = "ab"; return s; }\n#include <stdio.h>\nint main() { puts(f()); }',
                          "puts: 's' no longer", 3)
        self.assert_fault('int *q; void f() { int a[2][2] = {{1}}; q = a[0]; }\nint main() { f();\nq[0] = 1; }',
                          "'a' no longer exists", 3)
        self.assert_result('int a[2] = {1, 2}; int *f() { return a; } int main() { int *p = f(); return p[1]; }', 2)

    def test_array_of_a_loop_turn(self):
        self.assert_fault('int main() { int *p = 0; for (int i = 0; i < 2; i++) {\nint a[1] = {5}; if (p) return p[0]; p = a; } }',
                          "'a' no longer exists", 2)
        self.assert_result('int main() { int s = 0; for (int i = 0; i < 3; i++) { int a[2] = {i}; s += a[0] + a[1]; } return s; }', 3)

    def test_string_constants(self):
        self.assert_fault('int main() { char *s = "ab";\ns[0] = 65; return 0; }', 'A string constant cannot be changed', 2)
        self.assert_fault('#include <string.h>\nint main() { strcpy("abc", "x"); }',
                          'strcpy: A string constant cannot be changed', 2)
        self.assert_result('int main() { char s[] = "ab"; s[0] = 65; return s[0]; }', 65)

    def test_values_that_are_not_set(self):
        for code, message in [('int x; int y = 1;\nreturn x;', "Variable 'x' is used before it has a value"),
                              ('int x;\nx++;', "Variable 'x' is used"), ('int x; { int x;\nx += 2; }', "Variable 'x' is used"),
                              ('int a[2];\nreturn a[1];', "Element 1 of 'a' is used before it has a value"),
                              ('int m[2][2]; m[1][0] = 1;\nreturn m[1][1];', "Element 1 of 'm' is used"),
                              ('int *p;\nreturn p[0];', "Variable 'p' is used"),
                              ('int *p = 0;\nreturn p[0];', 'Null pointer used')]:
            with self.subTest(code=code):
                self.assert_fault(f'int main() {{ {code} }}', message, 2)
        # Not even a value from the call before
        self.assert_fault('int f(int set) { int x; if (set) x = 1;\nreturn x; }\nint main() { f(1); return f(0); }',
                          "Variable 'x' is used", 2)
        self.assert_result('int g, a[2]; float f; int main() { int b[3] = {1}; int x; if (g == 0) x = 4; '
                           'return x + a[1] + b[2] + f; }', 4)

    def test_recursion_with_a_local_array(self):
        self.assert_result('''
        int f(int n, int before[]) {
            int a[2] = {n, 0}; if (n == 0) return before[0];
            int r = f(n - 1, a); return r * 10 + a[0] + before[1];
        }
        int main() { int a[2] = {9, 0}; return f(3, a); }
        ''', 1123)

    def test_index_types(self):
        self.assert_rejected('int main() { int a[2] = {1}; return a[1.5]; }', 'An array index must be an integer')
        self.assert_rejected('int main() { int a = 1; return a[0]; }', 'Only arrays and pointers can be indexed')

    def test_arrays_in_expressions(self):
        self.assert_result('int main() { int a[2] = {1, 2}, b[2] = {3, 4}; int *p = a[0] ? b : a; if (a && !!b) return p[1]; }', 4)

    def test_struixlang_words(self):
        self.assert_result('#include <struix.h>\nint COUNT(int *a); int *LISTS(void);\nint main() { int a[4] = {1}; int *p = a; '
                           'int *q = LISTS(); q[0]++; return COUNT(a) * 100 + COUNT(p) * 10 + q[0]; }', 446,
                           setup='DEF COUNT LENGTH END DEF LISTS [ 5 6 ] COPY END')

    def test_error_without_a_file_name(self):
        from struixCC import StruixCC
        self.assertIn('M.ITEM 1\n', StruixCC().compile('int main() { int a[1] = {1}; return a[0]; }') + '\n')
        self.assertIn('M.ITEM my%20file.c:1\n', StruixCC().compile('int main() { int a[1] = {1}; return a[0]; }', 'my file.c'))


class CommandLineTest(unittest.TestCase):

    def run_program(self, code):
        """Run a program with struixCC.py -x."""
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, 'my file.c'), 'w', encoding='utf-8') as file:
                file.write(code)
            result = subprocess.run([sys.executable, os.path.join(src_dir, 'struixCC.py'), '-x', 'my file.c'], cwd=folder,
                                    capture_output=True, encoding='utf-8', timeout=60)
        return result.returncode, result.stdout, result.stderr

    def test_error(self):
        self.assertEqual(self.run_program('int main() {\nint a[2] = {0};\nreturn a[2]; }'),
                         (1, '', "Error: Index 2 is outside 'a', which has elements 0 to 1 (my file.c, line 3)\n"))

    def test_deep_recursion(self):
        code = 'int f(int n) { if (n > 0) { if (n > 1) { return 1 + f(n - 1); } } return 1; } int main() { return f(%d); }'
        self.assertEqual(self.run_program(code % 2000), (0, '2000\n', ''))
        code, _, errors = self.run_program(code % 1000000)
        self.assertEqual(code, 1)
        self.assertIn('recursion depth', errors)
        self.assertLess(len(errors), 1000)

    def test_exit_status(self):
        self.assertEqual(self.run_program('#include <stdlib.h>\nint main() { exit(3); }'), (3, '', ''))


if __name__ == '__main__':
    unittest.main()
