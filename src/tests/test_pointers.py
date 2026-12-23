import unittest

from c_programs import CProgramTest


class PointerTest(CProgramTest):

    def test_swap(self):
        self.assert_result('''
        void swap(int *a, int *b) { int t = *a; *a = *b; *b = t; }
        int g = 7;
        int main() { int x = 1, y = 2, a[2] = {3, 4}; swap(&x, &y); swap(&a[0], a + 1); swap(&g, &x);
                     return g * 10000 + x * 1000 + y * 100 + a[0] * 10 + a[1]; }
        ''', 27143)

    def test_local_of_a_caller_in_a_recursion(self):
        self.assert_result('''
        void count(int n, int *total) { int own = n; if (n == 0) return; count(n - 1, total); *total += own; count(0, &own); }
        int depth(int n, int *outer) { int own = n; if (n) { depth(n - 1, &own); } (*outer) += 100; return own; }
        int main() { int total = 0, x = 1; count(4, &total); return depth(2, &x) * 10000 + x * 10 + total; }
        ''', 1021020)

    def test_walk_over_a_string(self):
        self.assert_result('''
        int length(const char *s) { const char *start = s; while (*s++); return s - start - 1; }
        void copy(char *to, char *from) { while (*to++ = *from++) ; }
        void reverse(char *s) { char *e = s; while (*e) e++; while (s < --e) { char t = *s; *s++ = *e; *e = t; } }
        int main() { char a[6]; copy(a, "abcd"); reverse(a); return length(a) * 1000 + a[0] * 10 + (*a == 'd') + *(a + 4); }
        ''', 5001)

    def test_operators(self):
        for expression, result in [('*(a + 2)', 30), ('*(2 + a)', 30), ('*&a[1]', 20), ('p[1]', 30), ('*(p - 1)', 10), ('&a[3] - p', 2),
                                   ('p == a + 1', 1), ('p != &a[1]', 0), ('p > a', 1), ('a <= p', 1), ('a < a', 0), ('p == q', 0),
                                   ('p != 0', 1), ('q == 0', 1), ('*p++ + *p', 50), ('*++p', 30), ('*--p', 10), ('++*p', 21),
                                   ('(*p)++ + *p', 41), ('*(p += 1)', 30), ('(p -= 1) == a', 1), ('*p = 5', 5), ('*p += 5', 25),
                                   ('!p', 0), ('p && !q', 1), ('*(p ? p : q)', 20),
                                   ('*m[1]', 3), ('**m', 1), ('*(*(m + 1) + 1)', 4), ('(*(r + 1))[1]', 4), ('r[1][0]', 3),
                                   ('&m[1] - m', 1), ('&*p == p', 1), ('p - &p[0]', 0)]:
            with self.subTest(expression=expression):
                self.assert_result('int main() { int a[3] = {10, 20, 30}, m[2][2] = {{1, 2}, {3, 4}}; int *p = &a[1], *q = 0; '
                                   f'int (*r)[2] = m; return {expression}; }}', result)

    def test_pointer_to_pointer(self):
        self.assert_result('''
        void next(int **p) { ++*p; }
        int main() { int a[3] = {1, 2, 3}; int *p = a; int **q = &p; next(&p); next(q); **q += 5; int *all[2] = {a, p};
                     int ***r = &q; return ***r * 100 + *all[1] * 10 + **all; }
        ''', 881)
        self.assert_result('char *names[] = {"ab", "cd"}; int main() { char **p = names; p++; return (*p)[1] + *names[0]; }', 197)

    def test_types_of_cells(self):
        self.assert_result('void set(char *c, float *f, _Bool *b) { *c = 66; *f = 3; *b = 7; } int main() { char c = 1; float f; _Bool b; '
                           'set(&c, &f, &b); return (c == 66) + (f / 2 == 1.5) + b; }', 3)

    def test_globals_in_several_files(self):
        import contextlib
        import io
        from struixCC import StruixCC
        from struixLang.struixPrimitives import AddWords
        from struixLang.struixTerp import Terp
        sources = [('a.c', 'extern int x; int *p = &x; int get() { return *p; }'),
                   ('b.c', 'int x = 4; extern int *p; int get(void); int main() { x++; *p *= 2; return get() * 10 + (p == &x); }')]
        arrays = [('a.c', 'struct S { int n[2]; }; extern int a[]; extern int m[][2]; extern struct S s; extern char t[4];\n'
                          'int *p = a, *q = &a[1], (*r)[2] = m + 1, *n = s.n; char *u = t; struct S *sp = &s;'),
                  ('b.c', 'struct S { int n[2]; }; int a[2] = {1, 2}, m[2][2] = {{3, 4}, {5, 6}}; struct S s = {{7, 8}}; char t[] = "xyz";\n'
                          'extern int *p, *q, (*r)[2], *n; extern char *u; extern struct S *sp;\n'
                          'int main() { return (p == a && u == t && sp == &s) * 1000 + p[0] * 100 + *q * 10 + r[0][1] + n[1] + u[0]; }')]
        for files, result in ((sources, 101), (sources[::-1], 101), (arrays, 1254), (arrays[::-1], 1254)):
            terp = Terp()
            AddWords(terp)
            with contextlib.redirect_stderr(io.StringIO()):
                terp.run(StruixCC().compile_files(files) + '\nmain')
            self.assertEqual(terp.stack.pop(), result)
        self.assert_result('extern int a[3]; int *p = a + 1; int a[3] = {1, 2, 3}; int main() { return *p; }', 2)

    def test_variable_in_a_loop(self):
        self.assert_fault('int main() { int *p = 0; for (int i = 0; i < 2; i++) { int x = i;\nif (p) return *p; p = &x; } }',
                          "'x' no longer exists", 2)

    def test_faults(self):
        for code, message in [('*q', 'Null pointer used'), ('*u', "Variable 'u' is used before it has a value"),
                              ('*(p + 2)', "Index 2 is outside 'a'"), ('p + 3', "Pointer moves to index 3, outside 'a'"),
                              ('p - 1', 'Pointer moves to index -1'), ('p < b', "Pointers to 'a' and 'b' cannot be subtracted"),
                              ('p - b', "Pointers to 'a' and 'b'"), ('p - q', 'Null pointer subtracted'), ('q + 1', 'Null pointer used'),
                              ('q++', 'Null pointer used'), ('*(&x + 1)', "Index 1 is outside 'x', which is a single variable"),
                              ('*local()', "'n' no longer exists"), ('*&y', "Variable 'y' is used before it has a value"),
                              ('*(char *)v', "'a' holds integers, not characters"), ('*(p + 1) = *&y', "Variable 'y'")]:
            with self.subTest(code=code):
                self.assert_fault('int *local() { int n = 1; return &n; } int main() { int a[2] = {1, 2}, b[2] = {3}, x = 1, y; '
                                  f'int *p = a, *q = 0, *u; void *v = a;\n{code}; return 0; }}', message, 2)

    def test_rejected(self):
        for code, message in [('*x', 'Only pointers can be dereferenced'), ('*v', 'A void pointer cannot be dereferenced'),
                              ('v[0]', 'A void pointer'), ('v + 1', 'Arithmetic with a void pointer'), ('p + p', "Operator '+' cannot"),
                              ('p * 2', "Operator '*' cannot"), ('1 - p', "Operator '-' cannot"), ('p + 1.5', 'Only integers can be'),
                              ('p == 5', 'can only be compared with a pointer or the constant 0'), ('p == c', 'Pointers to different types'),
                              ('p = c', "Conversion from 'char *' to 'int *'"), ('p = x', 'Conversion between pointers and numbers'),
                              ('x = p', 'Conversion between pointers and numbers'), ('x = (int)p', 'Conversion between pointers and numbers'),
                              ('p = (int *)c', "Conversion from 'char *' to 'int *'"), ('p = &p', "Conversion from 'int **' to 'int *'"),
                              ('&a', 'The address of a whole array'), ('&5', 'Only variables and elements'), ('&(x + 1)', 'Only variables'),
                              ('&main', "Unsupported use of function 'main'"), ('-p', "Operator '-' cannot"), ('&none', "Undefined variable 'none'"),
                              ('f(c)', "Conversion from 'char *' to 'int *'"), ('a = p', 'Unsupported assignment to an array'), ('p %= 2', "Operator '%'")]:
            with self.subTest(code=code):
                self.assert_rejected('int f(int *p) { return *p; } int main() { int x = 1, a[2] = {1}; int *p = &x; char *c = "a"; void *v = p; '
                                     f'{code}; return 0; }}', message)

    def test_sizes_of_numbers(self):
        for code, names in [('long *q = &i', "'int *' to 'long *'"), ('int *q = &l', "'long *' to 'int *'"), ('double *q = &f', "'float *' to 'double *'"),
                            ('float *q = &d', "'double *' to 'float *'"), ('int *q = &s', "'short *' to 'int *'"), ('int *q = (int *)&l', "'long *' to 'int *'"),
                            ('long **q = &p', "'int **' to 'long **'"), ('set(&i)', "'int *' to 'long *'"), ('long (*q)[2] = m', "'int (*)[2]' to 'long (*)[2]'")]:
            with self.subTest(code=code):
                self.assert_rejected('void set(long *n) { *n = 1; } int main() { int i = 1, *p = &i, m[2][2]; long l = 1; short s = 1; float f = 1; double d = 1; '
                                     f'{code}; }}', f'Conversion from {names} is not supported')
        self.assert_rejected('int main() { int i; long l; return &i == &l; }', 'Pointers to different types')
        self.assert_result('#include <stddef.h>\nint main() { unsigned u = 1; int *p = &u; size_t n = 2; unsigned long *q = &n; long long *r = q; char c = 3, *s = &c; '
                           'unsigned char *t = s; double d = 4; double *e = &d; void *v = 0 ? s : "a"; return *p * 1000 + *r * 100 + *t * 10 + *e; }', 1234)

    def test_void_pointer(self):
        self.assert_result('int get(void *v) { int *p = v; return *p; } int main() { int x = 4; void *v = &x; int *n = (void *)0; '
                           'return get(&x) * 10 + *(int *)v + (v == &x) + (n == 0); }', 46)

    def test_names_of_words(self):
        self.assert_result('int main() { int FETCH = 1; int *DUP = &FETCH; *DUP = 5; return FETCH; }', 5)

    def test_pointers_and_words(self):
        self.assertEqual(self.run_c('#include <struix.h>\nint main() { char *s = "hello"; PRINT(s + 2); return STRLEN(&s[1]); }'), (4, 'llo\n'))


class ScanfTest(CProgramTest):

    def scan(self, body, stdin):
        """Run statements in a program that includes stdio.h."""
        return self.run_c(f'#include <stdio.h>\nint main() {{ {body} }}', stdin=stdin)

    def test_numbers(self):
        body = 'int a, b = 9; double f = 0; int n = scanf("%d %d%lf", &a, &b, &f); printf("%d %d %.2f", a, b, f); return n;'
        for stdin, result in [('1 2 3.5', (3, '1 2 3.50')), ('\n -7\n+8\n.5e1 x', (3, '-7 8 5.00')), ('4 x', (1, '4 9 0.00')),
                              ('4', (1, '4 9 0.00')), ('12-3.4', (3, '12 -3 0.40'))]:
            with self.subTest(stdin=stdin):
                self.assertEqual(self.scan(body, stdin), result)
        self.assertEqual(self.scan('int a = 5; return scanf("%d", &a) * 10 + a;', ''), (-5, ''))
        self.assertEqual(self.scan('int a = 5; return scanf("%d", &a) * 10 + a;', 'x'), (5, ''))
        self.assertEqual(self.scan('int a, b, c, d; scanf("%x %o %i %2d", &a, &b, &c, &d); printf("%d %d %d %d %c", a, b, c, d, getchar());',
                                   'fF 17 0x10 123'), (0, '255 15 16 12 3'))

    def test_text(self):
        self.assertEqual(self.scan('char name[10], c, d; int n = scanf(" %9s %c%c", name, &c, &d); printf("%s|%c|%c", name, c, d); return n;',
                                   '  Ada xy'), (3, 'Ada|x|y'))
        self.assertEqual(self.scan('int d, m; int n = scanf("%d/%d", &d, &m); return n * 1000 + d * 10 + m;', '3/4'), (2034, ''))
        self.assertEqual(self.scan('int a; scanf("%*d %*s %d%%", &a); return a;', '1 two 3%'), (3, ''))

    def test_loop_until_the_end(self):
        self.assertEqual(self.scan('int x, s = 0; while (scanf("%d", &x) == 1) s += x; return s;', '1 2\n3\n'), (6, ''))
        self.assertEqual(self.scan('int a[3], *p = a, i; for (i = 0; i < 3; i++) scanf("%d", p++); return a[0] * 100 + a[1] * 10 + a[2];',
                                   '4 5 6'), (456, ''))

    def test_errors(self):
        for call, message in [('scanf("%d", x)', "needs a pointer to an integer, got 'int'. Use '&'"), ('scanf("%d", &f)', "got 'float *'"),
                              ('scanf("%s", &x)', "needs a pointer to a character, got 'int *'"), ('scanf("%d")', 'takes 1 argument(s), got 0'),
                              ('scanf("%[a]", s)', "Unsupported conversion '%['"), ('scanf("%s", &s)', 'The address of a whole array')]:
            with self.subTest(call=call):
                self.assert_rejected(f'#include <stdio.h>\nint main() {{ int x; float f; char s[4]; {call}; }}', message)
        for call, message in [('scanf("%s", s)', 'scanf: The input needs 7 characters, the array has 4'), ('scanf("%d", p)', 'scanf: Null pointer'),
                              ('scanf(f, s)', "scanf: '%d' needs a pointer to integers")]:
            with self.subTest(call=call):
                self.assert_fault(f'#include <stdio.h>\nint main() {{ char s[4]; int *p = 0; char *f = "%d";\n{call}; }}', message, 3,
                                  stdin='123456')


if __name__ == '__main__':
    unittest.main()
