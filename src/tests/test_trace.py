import contextlib
import io
import os
import sys
import unittest

tests_dir = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(tests_dir), tests_dir]

from test_cases import test_cases
from struixCC import CompilationError, StruixCC
from struixLang.struixPrimitives import AddWords
from struixLang.struixTerp import Observer, Terp


class Recorder(Observer):
    """Collects the steps, words and calls of a program."""

    def __init__(self):
        self.steps, self.words, self.calls, self.values = [], [], [], []

    def step(self, terp):
        self.steps.append(terp.stack.pop())

    def word(self, terp, position):
        self.words.append(position)

    def enter(self, terp, name, variables, saved, code):
        self.calls.append(('enter', name, [variable.name for variable in variables], len(saved)))

    def leave(self, terp, error):
        self.calls.append(('leave', None if error else terp.stack[-1], type(error).__name__))


def new_terp(recorder=None):
    """Return an interpreter that is followed by the given recorder."""
    terp = Terp()
    AddWords(terp)
    if recorder:
        terp.addWords({'V.STEP': recorder.step})
        terp.observer = recorder
    return terp


def quietly(function, *args, **kwargs):
    """Call a function. Returns its result and the printed text."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
        return function(*args, **kwargs), printed.getvalue()


def trace_c(code):
    """Run a C program. Returns the compiler, the recorder and the result of main."""
    compiler, recorder = StruixCC(), Recorder()
    terp = new_terp(recorder)
    terp.run(compiler.compile(code, trace=True), 'program')
    terp.run('main')
    return compiler, recorder, terp.stack.pop()


def lines(code):
    """Return the C lines of a program in the order in which they run."""
    compiler, recorder, _ = trace_c(code)
    return [compiler.trace.steps[step]['line'] for step in recorder.steps]


class CompilerTraceTest(unittest.TestCase):

    def test_same_behaviour_with_trace(self):
        """Every C test case gives the same result, output or error with and without step markers."""
        def run(code, setup, trace):
            recorder = Recorder() if trace else None
            try:
                sx_code = StruixCC().compile(code, trace=trace)
                terp = new_terp(recorder)
                terp.run(setup)
                terp.run(sx_code)
                terp.run('main')
            except Exception as e:
                return type(e), str(e) if isinstance(e, CompilationError) else type(e.__cause__)
            return terp.stack

        for test in test_cases:
            if 'code' in test:
                with self.subTest(test['description']):
                    args = test['code'], test.get('setup', '')
                    self.assertEqual(quietly(run, *args, True), quietly(run, *args, False))

    def test_no_markers_by_default(self):
        compiler = StruixCC()
        self.assertNotIn('V.STEP', compiler.compile('int main() { int x = 1; return x; }'))
        self.assertIsNone(compiler.trace)

    def test_if_else(self):
        self.assertEqual(lines('int main() {\nint x = 1;\nif (x > 1)\nx = 2;\nelse\nx = 3;\nreturn x;\n}'),
                         [1, 2, 3, 6, 7])

    def test_while(self):
        self.assertEqual(lines('int main() {\nint i = 0;\nwhile (i < 2) {\ni++;\n}\nreturn i;\n}'),
                         [1, 2, 3, 4, 3, 4, 3, 6])

    def test_do_while(self):
        self.assertEqual(lines('int main() {\nint i = 0;\ndo {\ni++;\n} while (i < 2);\nreturn i;\n}'),
                         [1, 2, 4, 5, 4, 5, 6])

    def test_for_with_break_and_continue(self):
        code = ('int main() {\nint s = 0;\nfor (int i = 0; i < 9; i++) {\nif (i == 0)\ncontinue;\n'
                'if (i == 1)\nbreak;\ns = 5;\n}\nreturn s;\n}')
        self.assertEqual(lines(code), [1, 2, 3, 3, 4, 5, 3, 3, 4, 6, 7, 10])
        compiler, recorder, _ = trace_c(code)
        kinds = [compiler.trace.steps[step]['kind'] for step in recorder.steps]
        self.assertEqual(kinds[2:7], ['statement', 'condition', 'condition', 'statement', 'update'])

    def test_switch(self):
        self.assertEqual(lines('int main() {\nint x = 2;\nswitch (x) {\ncase 1:\nx = 5;\ncase 2:\nx = 6;\n'
                               'case 3:\nx = 7;\nbreak;\ndefault:\nx = 8;\n}\nreturn x;\n}'),
                         [1, 2, 3, 7, 9, 10, 14])

    def test_one_step_per_statement(self):
        self.assertEqual(lines('int main() {\nint a, b;\na = 1, b = 2;\n(void)(a = 3);\nreturn (a++, b);\n}'),
                         [1, 3, 4, 5])

    def test_variables(self):
        compiler, _, _ = trace_c('int g[2][3];\nint main() {\nint x = 1;\n{ int x = 2; x = 3; }\n'
                                 'switch (x) { case 1: x = 4; }\nreturn x;\n}')
        self.assertEqual(compiler.trace.variables['']['g']['type'], ('array', ('array', 'int', 3), 2))
        names = [variable['name'] for variable in compiler.trace.variables['main'].values()]
        self.assertEqual(names, ['x', 'x'])
        scopes = {step['text']: step['variables'] for step in compiler.trace.steps}
        self.assertEqual(scopes['x = 3'], ['g', 'x', 'x$2'])
        self.assertEqual(scopes['x = 4'], ['g', 'x'])

    def test_index_facts(self):
        compiler, _, _ = trace_c('int find(int a[], int low, int high) {\nint mid = (low + high) / 2;\n'
                                 'if (low > high) return -1;\nif (a[mid] == 3) return mid;\n'
                                 'return find(a, mid + 1, high);\n}\n'
                                 'int main() { int v[3] = {1, 2, 3}; int m[2][2]; int i = 0; int j = 1;\n'
                                 'v[i + 1] = v[2 - i]; m[i][v[j] - 2] = 1; m[i][j]++; return find(v, 0, 2); }')
        trace = compiler.trace
        self.assertEqual(trace.indexes['find'], {'a': [['mid']]})
        self.assertEqual(trace.indexes['main'], {'v': [['i', 'j']], 'm': [['i'], ['j']]})
        self.assertEqual(trace.sources['find'], {'mid': ['low', 'high'], 'a': [], 'low': ['mid'], 'high': ['high']})
        self.assertEqual(trace.ranges['find'], [('high', 'low')])


class ObserverTest(unittest.TestCase):

    def test_recursive_calls(self):
        _, recorder, result = trace_c('int f(int n) { if (n < 1) return 0; return n + f(n - 1); }\n'
                                      'int main() { return f(1); }')
        self.assertEqual(result, 1)
        self.assertEqual(recorder.calls, [
            ('enter', 'main', [], 0), ('enter', 'f', ['n'], 0), ('enter', 'f', ['n'], 1),
            ('leave', 0, 'NoneType'), ('leave', 1, 'NoneType'), ('leave', 1, 'NoneType')])

    def test_leave_on_error(self):
        recorder = Recorder()
        terp = new_terp(recorder)
        with self.assertRaises(Exception):
            quietly(terp.run, 'DEF f 1 0 / END f')
        self.assertEqual(recorder.calls, [('enter', 'f', [], 0), ('leave', None, 'ZeroDivisionError')])

    def test_word_positions(self):
        recorder = Recorder()
        text = 'DEF f\n  "a b" DROP\nEND\nTRUE [ f 1 ] IFTRUE'
        terp = new_terp(recorder)
        terp.run(text, 'program')
        words = []
        for source, line, column, end_line, end_column in recorder.words:
            self.assertEqual((source, line), ('program', end_line))
            words.append(text.split('\n')[line - 1][column - 1:end_column - 1])
        self.assertEqual(words, ['DEF', 'TRUE', '[', 'IFTRUE', 'f', '"a b"', 'DROP', '1'])

    def test_position_of_nested_list(self):
        recorder = Recorder()
        terp = new_terp(recorder)
        terp.run('[ 1 [ 2 3 ] ]', 'program')
        self.assertEqual(terp.stack, [[1, [2, 3]]])
        self.assertEqual(terp.stack[0].positions, [('program', 1, 3, 1, 4), ('program', 1, 5, 1, 12)])

    def test_list_extended_after_writing(self):
        """Items that are not in the source have no position, but still run."""
        recorder = Recorder()
        terp = new_terp(recorder)
        quietly(terp.run, '[ 1 ] DUP 5 "append" PYCALL DROP RUN', 'program')
        self.assertEqual(terp.stack, [5])
        self.assertEqual(recorder.words[-1], ('program', 1, 3, 1, 4))

    def test_same_behaviour_with_observer(self):
        """Every struixLang test case gives the same result or error with and without an observer."""
        def run(code, setup, recorder):
            terp = new_terp(recorder)
            try:
                terp.run(setup)
                terp.run(code)
            except Exception as e:
                return str(e)
            return [value for value in terp.stack if not callable(value)]

        for test in test_cases:
            if 'sx' in test:
                with self.subTest(test['description']):
                    args = test['sx'], test.get('setup', '')
                    self.assertEqual(quietly(run, *args, Recorder()), quietly(run, *args, None))


if __name__ == '__main__':
    unittest.main()
