import unittest

from c_programs import CProgramTest, run_command_line

INCLUDE = '#include <stdio.h>\n#include <stdlib.h>\n'

LIST = INCLUDE + '''
struct Node { int value; struct Node *next; };
struct Node *push(struct Node *list, int value) { struct Node *n = malloc(sizeof(struct Node)); n->value = value; n->next = list; return n; }
void insert(struct Node **list, int value) { while (*list && (*list)->value < value) list = &(*list)->next; *list = push(*list, value); }
void delete(struct Node **list, int value) {
    while (*list && (*list)->value != value) list = &(*list)->next;
    if (*list) { struct Node *old = *list; *list = old->next; free(old); }
}
struct Node *reverse(struct Node *list) { struct Node *done = NULL; while (list) { struct Node *next = list->next; list->next = done; done = list; list = next; } return done; }
int length(struct Node *list) { return list == NULL ? 0 : 1 + length(list->next); }
void print(struct Node *list) { for (; list; list = list->next) printf("%d ", list->value); printf("\\n"); }
void free_all(struct Node *list) { while (list) { struct Node *next = list->next; free(list); list = next; } }
'''

TREE = INCLUDE + '''
typedef struct Tree Tree;
struct Tree { int key; Tree *left, *right; };
Tree *insert(Tree *t, int key) {
    if (!t) { t = calloc(1, sizeof *t); t->key = key; }
    else if (key < t->key) t->left = insert(t->left, key);
    else if (key > t->key) t->right = insert(t->right, key);
    return t;
}
void in_order(const Tree *t) { if (t) { in_order(t->left); printf("%d ", t->key); in_order(t->right); } }
void pre_order(const Tree *t) { if (t) { printf("%d ", t->key); pre_order(t->left); pre_order(t->right); } }
void post_order(const Tree *t) { if (t) { post_order(t->left); post_order(t->right); printf("%d ", t->key); } }
int height(Tree *t) { if (!t) return 0; int l = height(t->left), r = height(t->right); return 1 + (l > r ? l : r); }
void clear(Tree *t) { if (t) { clear(t->left); clear(t->right); free(t); } }
int main(void) {
    int keys[] = {5, 2, 8, 1, 9, 3, 5}; Tree *t = NULL; for (int i = 0; i < sizeof keys / sizeof *keys; i++) t = insert(t, keys[i]);
    in_order(t); printf("| "); pre_order(t); printf("| "); post_order(t); printf("| %d\\n", height(t)); clear(t); return 0;
}
'''

DOUBLY = INCLUDE + '''
struct Item { char name; struct Item *previous, *next; };
struct Deque { struct Item *first, *last; int count; };
void append(struct Deque *d, char name) {
    struct Item *i = malloc(sizeof *i); i->name = name; i->next = NULL; i->previous = d->last;
    if (d->last) d->last->next = i; else d->first = i;
    d->last = i; d->count++;
}
void remove_item(struct Deque *d, struct Item *i) {
    if (i->previous) i->previous->next = i->next; else d->first = i->next;
    if (i->next) i->next->previous = i->previous; else d->last = i->previous;
    free(i); d->count--;
}
int main(void) {
    struct Deque d = {0}; for (char c = 'a'; c < 'f'; c++) append(&d, c);
    remove_item(&d, d.first->next); remove_item(&d, d.first); remove_item(&d, d.last);
    for (struct Item *i = d.first; i; i = i->next) putchar(i->name);
    for (struct Item *i = d.last; i; i = i->previous) putchar(i->name);
    while (d.first) remove_item(&d, d.first);
    printf(" %d\\n", d.count); return 0;
}
'''


class LinkedStructTest(CProgramTest):

    def test_programs_without_leaks(self):
        main = '''int main(void) {
            struct Node *list = NULL; int values[] = {3, 1, 4, 1, 5}; for (int i = 0; i < 5; i++) insert(&list, values[i]);
            print(list); delete(&list, 1); delete(&list, 5); delete(&list, 9); print(list); list = reverse(list); print(list);
            printf("%d\\n", length(list)); free_all(list); return 0; }'''
        for code, output in [(LIST + main, '1 1 3 4 5 \n1 3 4 \n4 3 1 \n3\n0\n'),
                             (TREE, '1 2 3 5 8 9 | 5 2 1 3 8 9 | 1 3 2 9 8 5 | 3\n0\n'), (DOUBLY, 'cddc 0\n0\n')]:
            with self.subTest(output=output):
                self.assertEqual(run_command_line(code), (0, output, ''))

    def test_long_list(self):
        code = LIST + 'int main(void) { struct Node *l = 0; for (int i = 0; i < 1000; i++) l = push(l, i); int n = length(l); free_all(l); return n; }'
        self.assertEqual(run_command_line(code), (0, '1000\n', ''))

    def test_faults(self):
        for body, message in [('p = push(0, 1); free(p);\np = p->next;', 'The memory allocated in main.c, line 5 has already been freed'),
                              ('\np->value;', 'Null pointer used'), ('p = push(0, 1);\np->next->value = 1;', 'Null pointer used'),
                              ('p = malloc(sizeof *p);\np->value++;', "Member 'value' of"),
                              ('p = malloc(sizeof *p);\nif (p->next) return 1;', "Member 'next' of")]:
            with self.subTest(body=body):
                self.assert_fault(LIST + 'int main() { struct Node *p = 0; ' + body + ' }', message, 16)

    def test_operators(self):
        self.assert_result('''
        struct Node { int value; int a[2]; struct Node *next; };
        int main() {
            struct Node n = {1, {2, 3}}, m = {4, {5, 6}, &n}; struct Node *p = &m, all[2] = {n, m}, *q = all;
            p->value++; ++p->a[1]; p->next->value += 10; *p->a = 7; int *v = &p->next->a[1]; *v = 8; (&n)->a[0] = 9;
            *p->next = *(q + 1); q++->value = 20; q->next->a[0] = 1;
            return m.value * 100000 + m.a[1] * 10000 + m.a[0] * 1000 + n.value * 100 + n.a[0] * 10 + n.a[1] + all[0].value;
        }
        ''', 577436)

    def test_declarations(self):
        self.assert_result('''
        struct B; struct A { struct B *b; int x; }; struct B { struct A *a; int y; };
        int main() { struct A a = {0, 1}; struct B b = {&a, 2}; a.b = &b; { struct A; struct A { int z; }; struct A c = {3}; b.y += c.z; }
                     return a.b->a->b->y * 10 + b.a->x; }
        ''', 51)

    def test_struct_of_another_file(self):
        import contextlib
        import io
        from struixCC import StruixCC
        from struixLang.struixPrimitives import AddWords
        from struixLang.struixTerp import Terp
        # The struct is only defined in one file, so the other one can only pass the pointer on
        header = '#include <stdlib.h>\nstruct Counter; struct Counter *create(void); int next(struct Counter *c); void destroy(struct Counter *c);\n'
        sources = [('main.c', header + 'int main() { struct Counter *c = create(); next(c); int n = next(c); destroy(c); return n; }'),
                   ('counter.c', header + 'struct Counter { int n; }; struct Counter *create(void) { return calloc(1, sizeof(struct Counter)); }\n'
                                          'int size(void) { struct Counter *c = create(); int n = create()->n + c->n; free(c); return n; }\n'
                                          'int next(struct Counter *c) { return ++c->n; } void destroy(struct Counter *c) { free(c); }')]
        with contextlib.redirect_stderr(io.StringIO()):
            for files in (sources, sources[::-1]):
                terp = Terp()
                AddWords(terp)
                terp.run(StruixCC().compile_files(files) + '\nmain')
                self.assertEqual((terp.stack.pop(), terp.heap), (2, {}))


if __name__ == '__main__':
    unittest.main()
