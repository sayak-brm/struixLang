import unittest

from c_programs import CProgramTest, run_command_line

INCLUDE = '#include <stdlib.h>\n'


class HeapTest(CProgramTest):

    def test_array(self):
        self.assert_result(INCLUDE + '''
        int main() { int n = 3, i, s = 0; int *a = (int *)malloc(n * sizeof(int)); if (a == NULL) return 1;
                     for (i = 0; i < n; i++) a[i] = i + 1; for (i = 0; i < n; i++) s = s * 10 + *(a + i); free(a); return s; }
        ''', 123)

    def test_types(self):
        for declaration, value in [('int *p = malloc(8);', 'p[1] = 4'), ('long *p = malloc(2 * sizeof(long));', 'p[1] = 4'),
                                   ('void *v = malloc(2); char *p = v;', 'p[1] = 4'), ('double *p = calloc(2, sizeof *p);', 'p[1] + 4'),
                                   ('float *p = calloc(2, sizeof(float));', 'p[1] + 4'), ('short *p = calloc(2, 2);', 'p[1] + 4'),
                                   ('size_t *p = malloc(16);', 'p[1] = 4'), ('char **p = malloc(16);', '(p[1] = "abcd", 4)'),
                                   ('int (*p)[2] = malloc(2 * sizeof *p);', '(p[1][1] = 4)'), ('int (*p)[2] = calloc(2, 8);', 'p[1][1] + 4')]:
            with self.subTest(declaration=declaration):
                self.assert_result(f'{INCLUDE}int main() {{ {declaration} int r = {value}; free(p); return r; }}', 4)

    def test_matrix_of_pointers(self):
        self.assert_result(INCLUDE + '''
        int **make(int n) { int **m = malloc(n * sizeof(int *)); for (int i = 0; i < n; i++) m[i] = calloc(n, sizeof(int)); return m; }
        int main() { int **m = make(3); m[1][2] = 5; int r = m[1][2] * 10 + m[2][2]; for (int i = 0; i < 3; i++) free(m[i]); free(m); return r; }
        ''', 50)

    def test_growing_array(self):
        self.assertEqual(self.run_c('''#include <stdio.h>
        #include <stdlib.h>
        int main(void) {
            int size = 1, used = 0; int *a = malloc(size * sizeof *a);
            for (int i = 0; i < 10; i++) {
                if (used == size) {
                    int *bigger = malloc(2 * size * sizeof(int));
                    for (int j = 0; j < used; j++) bigger[j] = a[j];
                    free(a); a = bigger; size *= 2;
                }
                a[used++] = i * i;
            }
            for (int i = 0; i < used; i++) printf("%d ", a[i]);
            free(a); a = NULL; free(a);
            return size;
        }'''), (16, '0 1 4 9 16 25 36 49 64 81 '))

    def test_faults(self):
        for code, message in [
                ('a[0]', 'Element 0 of the memory allocated in main.c, line 3 is used before it has a value'),
                ('a[2] = 1', 'Index 2 is outside the memory allocated in main.c, line 3, which has elements 0 to 1'),
                ('free(a); a[0] = 1', 'The memory allocated in main.c, line 3 has already been freed'),
                ('free(a); free(a)', 'free: The memory allocated in main.c, line 3 has already been freed'),
                ('free(a); a + 1', 'has already been freed'), ('free(&x)', "free: 'x' was not allocated with malloc"),
                ('free(b)', "free: 'b' was not allocated"), ('free(a + 1)', 'free: The pointer is not at the start of the memory'),
                ('free("a")', 'free: the string constant was not'), ('int *p = malloc(6)', 'is 6 bytes, which is not a multiple of 4 for integers'),
                ('v = a; char *c = v', 'holds integers, not characters'), ('v = a; long *l = v', 'holds 4-byte integers, not 8-byte integers'),
                ('malloc(-1)', 'malloc: The size -1 is negative'), ('int *p = malloc(0); p[0] = 1', 'which has no elements'),
                ('v = malloc(4); free(v); a = v', 'has already been freed')]:
            with self.subTest(code=code):
                self.assert_fault(f'{INCLUDE}int main() {{ int x = 1, b[2] = {{1}}; void *v;\nint *a = malloc(8);\n{code}; }}', message, 4)

    def test_pointer_into_freed_memory(self):
        self.assert_fault(INCLUDE + 'int main() { int (*m)[2] = calloc(2, 8); int *row = m[1]; row[1] = 3; free(m);\nreturn row[1]; }',
                          'already been freed', 3)
        self.assert_fault(INCLUDE + 'int main() { int (*m)[2] = calloc(2, 8);\nfree(m[0]); }', 'free: The pointer is not at the start', 3)

    def test_text_and_lists_for_words(self):
        include = '#include <stdlib.h>\n#include <struix.h>\nint COUNT(int *a);\n'
        for code, message in [('char *s = calloc(4, 1); free(s);\nPRINT(s);', 'has already been freed'), ('char s[3]; s[2] = 0;\nPRINT(s);', 'character that has no value'),
                              ('char s[2] = "ab";\nPRINT(s);', 'String without a terminating zero'), ('char *s = calloc(4, 1); s += 4;\nPRINT(s);', 'Index 4 is outside'),
                              ('int *a = calloc(2, 4); free(a);\nCOUNT(a);', 'has already been freed')]:
            with self.subTest(code=code):
                self.assert_fault(f'{include}int main() {{ {code} }}', message, 5, setup='DEF COUNT LENGTH END')
        self.assertEqual(self.run_c(include + 'int main() { char *s = calloc(4, 1), *n = 0; s[0] = 65; PRINT(s); PRINT(n); return STRLEN(s); }'), (1, 'A\n0\n'))

    def test_sizeof(self):
        for expression, size in [('sizeof(int)', 4), ('sizeof(char)', 1), ('sizeof(short)', 2), ('sizeof(long)', 8), ('sizeof(long long)', 8),
                                 ('sizeof(float)', 4), ('sizeof(double)', 8), ('sizeof(_Bool)', 1), ('sizeof(int *)', 8), ('sizeof(int[3])', 12),
                                 ('sizeof(size_t)', 8), ('sizeof a', 12), ('sizeof(a) / sizeof(a[0])', 3), ('sizeof m', 24), ('sizeof m[0]', 12),
                                 ('sizeof c', 1), ('sizeof p', 8), ('sizeof *p', 4), ('sizeof "abc"', 4), ('sizeof(c + 1)', 4), ('sizeof(1.5)', 8),
                                 ('f(a)', 8), ('sizeof(a[9]++) + a[0]', 5)]:
            with self.subTest(expression=expression):
                self.assert_result(f'{INCLUDE}int f(int a[3]) {{ return sizeof(a); }} int b[sizeof(int) * 2]; int main() {{ int a[3] = {{1}}, '
                                   f'm[2][3]; int *p = a; char c; return {expression}; }}', size)
        self.assert_rejected('int main() { return sizeof(void); }', "The type 'void' has no size")
        self.assert_rejected('int main() { return sizeof x; }', "Undefined variable 'x'")


class LeakTest(unittest.TestCase):

    def test_leaks(self):
        code = INCLUDE + 'int main() { for (int i = 0; i < 3; i++) malloc(4);\nint *p = calloc(2, 8); free(malloc(1)); %s return 5; }'
        note = ('Note: The program did not free all of its memory:\n  12 bytes in 3 block(s) allocated in my file.c, line 2\n'
                '  16 bytes in 1 block(s) allocated in my file.c, line 3\n')
        self.assertEqual(run_command_line(code % ''), (0, '5\n', note))
        self.assertEqual(run_command_line(code % 'exit(2);'), (2, '', note))
        self.assertEqual(run_command_line(INCLUDE + 'int main() { free(malloc(4)); return 5; }'), (0, '5\n', ''))


if __name__ == '__main__':
    unittest.main()
