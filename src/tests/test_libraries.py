import contextlib
import http.server
import io
import math
import os
import re
import sys
import tempfile
import threading
import unittest

src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from struixLang.struixTerp import Terp
from struixLang.struixPrimitives import AddWords


def run(code, unsafe=False):
    """Run struixLang code in a new interpreter. Returns the stack and the printed text."""
    terp = Terp()
    AddWords(terp, unsafe)
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
        terp.run(code)
    return list(terp.stack), printed.getvalue()


# Code and the value that it leaves on top of the stack
WORD_RESULTS = [
    # arithmetic
    ('5 NEGATE', -5),
    ('VAR i 4 i SWAP STORE i INCR i FETCH', 5),
    ('VAR i 4 i SWAP STORE i DECR i FETCH', 3),
    # bitwise_ops
    ('2 3 SHL', 16),
    ('16 2 SHR', 4),
    ('6 3 BITAND', 2),
    ('6 3 BITOR', 7),
    ('6 3 BITXOR', 5),
    # logic_ops
    ('TRUE FALSE NAND', True), ('TRUE TRUE NAND', False),
    ('TRUE FALSE NOR', False), ('FALSE FALSE NOR', True),
    ('TRUE FALSE XOR', True), ('TRUE TRUE XOR', False),
    # math_ext
    ('0.5 SIN', math.sin(0.5)),
    ('0.5 COS', math.cos(0.5)),
    ('0.5 TAN', math.tan(0.5)),
    ('10 LOG', math.log(10)),
    ('2 EXP', math.exp(2)),
    # string_ops
    ('"Hello, " "World!" STRCAT', 'Hello, World!'),
    ('"Hello" STRLEN', 5),
    ('"Hello, World!" 7 12 SUBSTR', 'World'),
    # data_structs
    ('NEW_DICT', {}),
    ('NEW_DICT "a" 1 DICT_SET "b" 2 DICT_SET', {'a': 1, 'b': 2}),
    ('NEW_DICT "a" 1 DICT_SET "a" DICT_GET', 1),
    ('NEW_SET', set()),
    ('NEW_SET 1 SET_ADD 1 SET_ADD 2 SET_ADD', {1, 2}),
    # control_ext
    ('[ 1 2 3 ] [ 1 + ] MAP', [2, 3, 4]),
    ('[ ] [ 1 + ] MAP', []),
    ('[ [ 1 2 ] [ 3 ] ] [ [ 2 * ] MAP ] MAP', [[2, 4], [6]]),
    ('VAR s s = 0 [ 1 2 3 4 ] [ DUP 3 == [ BREAK ] IFTRUE s FETCH + s SWAP STORE ] FOREACH s FETCH', 3),
    ('VAR s s = 0 [ 1 2 3 4 ] [ DUP 3 == [ CONTINUE ] IFTRUE s FETCH + s SWAP STORE ] FOREACH s FETCH', 7),
    # random
    ('3 3 RANDINT', 3),
    ('[ "x" ] CHOICE', 'x'),
    ('RANDOM DUP 0 >= SWAP 1 < AND', True),
    # time_date
    ('CURRENT_TIME 1000000000 >', True),
    ('0 SLEEP 5', 5),
    ('86400 "%Y %%" FORMAT_TIME', '1970 %'),
    # shorthand
    ('VAR x 7 x SWAP STORE x 3 += x FETCH', 10),
    ('VAR x 7 x SWAP STORE x 3 -= x FETCH', 4),
    ('VAR x 7 x SWAP STORE x 3 *= x FETCH', 21),
    ('VAR x 7 x SWAP STORE x 2 /= x FETCH', 3.5),
    ('VAR x 7 x SWAP STORE x 3 **= x FETCH', 343),
    ('VAR x 7 x SWAP STORE x 3 //= x FETCH', 2),
    ('VAR x 7 x SWAP STORE x 3 %= x FETCH', 1),
]

# Words tested in methods below, because they need files, a server or their printed text
OTHER_WORDS = {'FOREACH', 'OPEN_FILE', 'READ_FILE', 'WRITE_FILE', 'CLOSE_FILE', 'HTTP_GET', 'HTTP_POST'}

CORE_RESULTS = [
    # A word or block takes missing operands from its caller and leaves the others alone
    ('DEF inc 1 + END 10 4 inc +', 15),
    ('DEF inc 1 + END DEF twice inc inc END 5 twice', 7),
    ('5 [ 1 + ] RUN', 6),
    ('5 TRUE [ 1 + ] IFTRUE', 6),
    ('3 DUP 0 > [ NEGATE ] [ ] IFELSE', -3),
    ('DEF under SWAP - END 1 10 under', 9),
    ('DEF f VAR n n PARAM 1 + n FETCH * END 4 5 f', 25),
    # Values taken from the caller are gone, except for the one that is returned
    ('7 [ 100 0 [ DUP 3 < ] [ 1 + ] WHILE ] DROP', 7),
    ('9 1 2 3 [ SWAP ] RUN + +', 12),
    ('DEF fact DUP 2 < [ DROP 1 RETURN ] IFTRUE DUP 1 - fact * END 5 fact', 120),
    # Operators
    ('-3 2 **', 9),
    ('2 -1 **', 0.5),
    ('"ab" "cd" +', 'abcd'),
    ('"1" "2" +', '12'),
    ('"a" "a" ==', True),
    ('2 [ 1 2 ] IN', True),
    ('0 5 OR', 5), ('0 5 AND', 0),
    ('1e400 1 >', True),
    ('[ 1 ] [ 2 ] +', [1, 2]),
    # Strings
    ('" a"', ' a'), ('"  a  "', '  a  '), ('" "', ' '), ('""', ''), ("' it'", ' it'),
    ('"""multi line"""', 'multi line'), ('"""one"""', 'one'), ('""" a "b" """', ' a "b" '),
    ("'''a\nb'''", 'a\nb'), ('""""""', ''), ('"""a""" 5', 5), ('" a" 5', 5),
    ('[ " a" """b c""" ]', [' a', 'b c']),
    ('5 # comment at the end', 5),
]


class LibraryTest(unittest.TestCase):

    def test_word_results(self):
        for code, expected in WORD_RESULTS:
            with self.subTest(code):
                self.assertEqual(run(code)[0][-1], expected)

    def test_core_results(self):
        for code, expected in CORE_RESULTS:
            with self.subTest(code):
                self.assertEqual(run(code)[0][-1], expected)

    def test_every_library_word_is_tested(self):
        lib_dir = os.path.join(src_dir, 'lib')
        tested = {word for code, _ in WORD_RESULTS for word in code.split()} | OTHER_WORDS
        for name in os.listdir(lib_dir):
            self.assertTrue(name.endswith('.sxlib'), name)
            with open(os.path.join(lib_dir, name), encoding='utf-8') as lib:
                for word in re.findall(r'^DEF (\S+)', lib.read(), re.M):
                    self.assertIn(word, tested)

    def test_foreach(self):
        self.assertEqual(run('[ 1 "a" 3 ] [ PRINT ] FOREACH')[1], '1\na\n3\n')
        self.assertEqual(run('[ 1 2 ] [ VAR o o PARAM [ 5 6 ] [ o FETCH * PRINT ] FOREACH ] FOREACH')[1],
                         '5\n6\n10\n12\n')

    def test_missing_operands_are_errors(self):
        for code in ('1 +', 'DEF f + END 1 f', '[ + ] RUN', 'DROP', 'NEGATE'):
            with self.subTest(code), self.assertRaisesRegex(Exception, 'Not enough items on stack'):
                run(code)

    def test_failed_word_keeps_operands(self):
        terp = Terp()
        AddWords(terp)
        terp.run('DEF f + END 1')
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(Exception):
            terp.run('f')
        self.assertEqual(terp.stack, [1])

    def test_endless_recursion(self):
        for code in ('DEF f f END', 'DEF f VAR n n PARAM [ TRUE ] [ n FETCH 1 + f ] WHILE END 1'):
            with self.subTest(code):
                terp = Terp()
                AddWords(terp)
                terp.run(code)
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(Exception, 'recursion'):
                    terp.run('f')
                self.assertEqual((terp.getScopeDepth(), terp.functionDepth, terp.breakDepth), (1, 0, 0))
                terp.run('2 3 +')
                self.assertEqual(terp.stack[-1], 5)

    def test_definitions_do_not_take_values_from_open_lists(self):
        with self.assertRaises(Exception):
            run('DEF add + END [ 1 2 CONST X add ]')

    def raised_by(self, message, name):
        """Run RAISE without permission for unsafe operations. Returns the error and the printed text."""
        terp = Terp()
        AddWords(terp)
        terp.stack += [message, name]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(Exception) as caught:
                terp.run('RAISE')
        return caught.exception.__cause__, printed.getvalue()

    def test_raise(self):
        error, printed = self.raised_by('bad value', 'ValueError')
        self.assertIs(type(error), ValueError)
        self.assertEqual((str(error), printed), ('bad value', 'ERROR: ValueError - bad value\n'))
        # Names that are not usable exception classes, and values that are not names
        for name in ('MyError', 'print', '__import__', 'SystemExit', 'KeyboardInterrupt', 'BaseException',
                     'UnicodeDecodeError', '', 5, None, [1]):
            with self.subTest(name):
                error, _ = self.raised_by('message', name)
                self.assertIs(type(error), RuntimeError)
                self.assertEqual(str(error), f'{name} - message')

    def test_raise_does_not_run_code(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'created').replace('\\', '/')
            attack = f'open("{path}", "w").close()'
            for name in (f'SystemExit if {attack} else ValueError', f'ValueError({attack})#',
                         f'ValueError\n{attack}', attack):
                with self.subTest(name):
                    error, _ = self.raised_by('x', name)
                    self.assertIs(type(error), RuntimeError)
                    self.assertEqual(os.listdir(folder), [])
            for message in (f"' + str({attack}) + '", f"'); {attack} #", f"')\n{attack}\n#", "it's", '\\', 'a\nb'):
                with self.subTest(message):
                    error, _ = self.raised_by(message, 'ValueError')
                    self.assertIs(type(error), ValueError)
                    self.assertEqual(str(error), message)
                    self.assertEqual(os.listdir(folder), [])

    def test_python_words_need_permission(self):
        for code in ('"1" PYEVAL', '"pass" PYEXEC', '"os" PYIMPORT'):
            with self.subTest(code), self.assertRaisesRegex(Exception, 'Unsafe Operations are disabled'):
                run(code)
        with self.assertRaises(Exception):
            run('"__import__(1)" PYLITEVAL')
        with self.assertRaisesRegex(Exception, 'Unknown function for PYCALL'):
            run('"open" PYCALL')

    def test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'a.txt').replace('\\', '/')
            code = f'''VAR f f "w" "{path}" OPEN_FILE STORE "some data" f FETCH WRITE_FILE f FETCH CLOSE_FILE
                       f "r" "{path}" OPEN_FILE STORE f FETCH READ_FILE f FETCH CLOSE_FILE'''
            self.assertIn('some data', run(code, True)[0])
            with self.assertRaisesRegex(Exception, 'Unsafe Operations are disabled'):
                run(code)

    def test_http(self):
        class Handler(http.server.BaseHTTPRequestHandler):
            def reply(self, body):
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.reply(b'got ' + self.path.encode())

            def do_POST(self):
                self.reply(b'posted ' + self.rfile.read(int(self.headers['Content-Length'])))

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f'http://127.0.0.1:{server.server_port}/x'
            self.assertEqual(run(f'"{url}" HTTP_GET', True)[0], ['got /x'])
            self.assertEqual(run(f'"{url}" "a=1" HTTP_POST', True)[0], ['posted a=1'])
            with self.assertRaisesRegex(Exception, 'Unsafe Operations are disabled'):
                run(f'"{url}" HTTP_GET')
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
