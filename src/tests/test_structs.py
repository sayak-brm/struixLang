import contextlib
import io
import unittest

from c_programs import CProgramTest

from struixCC import StruixCC
from struixLang.struixPrimitives import AddWords
from struixLang.struixTerp import Terp

POINT = 'struct Point { int x; int y; };\n'


class StructTest(CProgramTest):

    def test_members(self):
        self.assert_result(POINT + '''
        struct Point g;
        int main() { struct Point p = {1}; p.y = 5; p.y++; p.x += 2; g.x = p.y--; return g.x * 1000 + g.y * 100 + p.x * 10 + p.y; }
        ''', 6035)

    def test_copies(self):
        self.assert_result(POINT + '''
        int main() { struct Point s = {1, 2}, t = s, u; t.x = 5; u = s = t; s.y = 9; return s.x * 1000 + s.y * 100 + u.y * 10 + (u = s).y; }
        ''', 5929)

    def test_pointer_to_a_member_after_a_copy(self):
        self.assert_result(POINT + '''
        int main() { struct Point s = {1, 2}, t = {3, 4}; int *x = &s.x; struct Point *p = &s; s = t; *x += 10; return s.x * 10 + (*p).y + (*p).x; }
        ''', 147)

    def test_parameters_and_results(self):
        self.assert_result(POINT + '''
        struct Point move(struct Point p, int dx) { p.x += dx; return p; }
        int first(struct Point p) { int *x = &p.x; struct Point *q = &p; *x = 9; (*q).y = 1; return p.x + p.y; }
        void clear(struct Point *p) { (*p).x = 0; }
        int main() { struct Point a = {1, 2}, b; b = move(a, 5); clear(&b); b.y += move(a, 7).x; return first(a) * 1000 + a.x * 100 + b.x * 10 + b.y; }
        ''', 10110)
        self.assert_result(POINT + '''
        struct Point down(struct Point p) { if (p.x == 0) return p; struct Point r; r = p; r.x--; r = down(r); r.y += p.x; return r; }
        int main() { struct Point p = {4, 0}; return down(p).y; }
        ''', 10)

    def test_nested(self):
        self.assert_result(POINT + '''
        struct Box { struct Point corners[2]; char name[4]; struct { double w; } size; };
        int main() {
            struct Box a = {{{1, 2}, {3}}, "ab", {1.5}}, b = {0}; b = a; a.corners[1].y = 7; a.name[0] = 'z'; struct Point p = a.corners[1];
            struct Point *q = b.corners; q++; (*q).y = 4; int *y = &b.corners[0].y; *y = 8;
            return p.y * 1000 + b.corners[1].y * 100 + b.corners[0].y * 10 + (b.name[0] == 'a') + (b.size.w * 2 == 3) + b.name[2];
        }
        ''', 7482)

    def test_array_sorted_by_a_member(self):
        self.assertEqual(self.run_c('''#include <stdio.h>
        typedef struct { char name[8]; int age; } Person;
        void sort(Person p[], int n) {
            for (int i = 0; i < n - 1; i++) for (int j = 0; j < n - 1 - i; j++)
                if (p[j].age > p[j + 1].age) { Person t = p[j]; p[j] = p[j + 1]; p[j + 1] = t; }
        }
        int main(void) {
            Person people[] = {{"Ada", 36}, {"Alan", 41}, {"Grace", 25}};
            int n = sizeof people / sizeof people[0]; sort(people, n);
            for (int i = 0; i < n; i++) printf("%s %d\\n", people[i].name, people[i].age);
            return n;
        }'''), (3, 'Grace 25\nAda 36\nAlan 41\n'))

    def test_heap(self):
        self.assert_result('#include <stdlib.h>\n' + POINT + '''
        int main() { struct Point *p = malloc(2 * sizeof(struct Point)), *z = calloc(1, sizeof *z); p[1] = *z; p[1].x = 5; *p = p[1];
                     int r = (*p).x * 10 + p[1].y; free(p); free(z); return r; }
        ''', 50)

    def test_input(self):
        self.assert_result('#include <stdio.h>\nstruct P { int n; float f; char s[4]; };\n'
                           'int main() { struct P p; scanf("%d %f %3s", &p.n, &p.f, p.s); return p.n * 10 + (p.f == 1.5) + p.s[1]; }',
                           169, stdin='7 1.5 abc')

    def test_scopes_and_names(self):
        self.assert_result('''
        struct A { int A; }; struct B { struct A a; struct A *p; };
        int A(struct A A) { return A.A; } struct B unused;
        int main() { struct A a = {1}; struct A { int x, y; } b = {2, 3}; { struct A { char c; }; struct A c = {4}; b.x += c.c; }
                     return a.A * 100 + b.x * 10 + b.y; }
        ''', 163)
        self.assert_result('struct DUP { int FETCH; }; int main() { struct DUP DUP = {3}; return DUP.FETCH; }', 3)

    def test_sizeof(self):
        for members, size in [('char c; int i;', 8), ('char c; double d; char e;', 24), ('char s[3];', 3), ('int *p; char c;', 16),
                              ('char a; struct { char b; short c; } d;', 6), ('int i[3]; long l;', 24)]:
            with self.subTest(members=members):
                self.assert_result(f'struct S {{ {members} }}; int main() {{ struct S s; return sizeof(struct S) * 100 + sizeof s; }}', size * 101)

    def test_faults(self):
        for code, message in [('u.y', "Member 'y' of 'u' is used before it has a value"), ('s.a[2]', "Index 2 is outside 's.a'"),
                              ('p[1].x', "Index 1 is outside 's', which is a single variable"), ('*(&s.x + 1)', "Pointer moves outside member 'x' of 's'"),
                              ('(&s.x)[1]', "Index 1 is outside member 'x' of 's'"), ('(*r).x', 'Null pointer used'), ('s.n = *q', 'Null pointer used'),
                              ('s.n = *old()', "'n' no longer exists"), ('void *v = &s; char *c = v', "'s' holds 'struct S', not characters")]:
            with self.subTest(code=code):
                self.assert_fault('struct N { int m; }; struct S { int x, y; int a[2]; struct N n; };\nstruct N *old() { struct N n = {1}; return &n; }\n'
                                  f'int main() {{ struct S s = {{0}}, u; u.x = 1; struct S *p = &s, *r = 0; struct N *q = 0;\n{code}; }}', message, 4)

    def test_rejected(self):
        for code, message in [('p.z', "'struct Point' has no member 'z'"), ('i.x', "'int' has no member 'x' for '.'"), ('q.x', "Use '->' for a pointer"), ('p->x', "Use '.' for a struct"),
                              ('p = o', "Conversion from 'struct Other' to 'struct Point'"), ('i = p', "Conversion from 'struct Point' to 'int'"),
                              ('p = 1', "Conversion from 'int' to 'struct Point'"), ('p + 1', "Operator '+' cannot be used with a struct"),
                              ('p == p', "Operator '==' cannot"), ('if (p) i = 1', 'cannot be used as a condition'), ('!p', 'cannot be used as a condition'),
                              ('-p', "Operator '-' cannot"), ('p++', "Operator '+' cannot"), ('f(i)', "Conversion from 'int'"),
                              ('f(p) = p', 'Unsupported assignment'), ('&f(p).x', 'Only variables and elements'), ('f(p).x = 1', 'Unsupported assignment'),
                              ('struct Point r = {1, 2, 3}', 'Too many initializers'), ('struct Point r = {.x = 1}', 'Initializers with a name'),
                              ('struct Point r[2] = {1, 2}', 'needs an initializer list in braces'), ('struct None n', "'struct None' has no size"),
                              ('struct Point { int a; } r; struct Point { int b; } s', "'struct Point' is already defined"),
                              ('struct E { struct E e; } e', "'struct E' has no size"), ('struct E { int a, a; } e', "'a' is already declared"),
                              ('struct E { int a : 3; } e', 'Only members'), ('union U { int a; } u', "Unsupported node type 'Union'"),
                              ('printf("%d", p)', 'A struct cannot be passed'), ('q->z', "'struct Point' has no member 'z'"), ('i->x', "'int' has no member 'x' for '->'"),
                              ('struct Later *l = 0; l->x', "'struct Later' is declared, but not defined")]:
            with self.subTest(code=code):
                self.assert_rejected('#include <stdio.h>\n' + POINT + 'struct Other { int x; int y; }; struct Point f(struct Point p) { return p; }\n'
                                     f'int main() {{ struct Point p = {{1, 2}}, *q = &p; struct Other o = {{1}}; int i = 1; {code}; return 0; }}', message)

    def test_two_files(self):
        with contextlib.redirect_stderr(io.StringIO()):
            header = 'struct Item { char name[8]; int count; }; extern struct Item items[2]; int total(struct Item list[], int n); struct Item get(int i);\n'
            sources = [('main.c', header + 'int main() { struct Item x = get(1); x.count++; void *v = items; struct Item *p = v; return total(items, 2) * 10 + x.count + p[0].count; }'),
                       ('items.c', header + 'struct Item items[2] = {{"a", 3}, {"b", 4}}; struct Item get(int i) { return items[i]; }\n'
                                            'int total(struct Item list[], int n) { int s = 0; while (n--) s += list[n].count; return s; }')]
            for files in (sources, sources[::-1]):
                terp = Terp()
                AddWords(terp)
                terp.run(StruixCC().compile_files(files) + '\nmain')
                self.assertEqual(terp.stack.pop(), 78)
            with self.assertRaisesRegex(Exception, 'does not match'):
                StruixCC().compile_files([('a.c', 'struct P { int x; }; int f(struct P p) { return p.x; }'),
                                          ('b.c', 'struct P { float x; }; int f(struct P p);')])


if __name__ == '__main__':
    unittest.main()
