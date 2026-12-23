##   Copyright 2016-2024 Sayak Brahmachari
 
import builtins
import math
import operator
import os
import random
import time
import types

from .struixTerp import BreakSignal, CodeList, ContinueSignal, ReturnSignal
from .struixCLib import libraryWords
from .struixMemory import Block, Pointer, getBytes, memoryWords


LIBRARY_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib')


class AddWords:
    ''' Provides Built-in Words for the struixLang Interpreter. '''
    def __init__(self, terp, ENABLE_UNSAFE_OPERATIONS = False, wordSets = None):
        ''' Collects the primitive words and updates the dictionary. '''
        def IMPORT(terp):
            name = terp.lexer.nextWord()
            if name == '':
                raise SyntaxError('Invalid Syntax')
            # The bundled libraries come first, then those in the working directory
            for folder in (LIBRARY_DIR, 'lib'):
                path = os.path.join(folder, f'{name}.sxlib')
                if os.path.isfile(path):
                    with open(path, 'r', encoding='utf-8') as lib:
                        code = lib.read()
                    break
            else:
                raise ImportError('No library named {}.'.format(name))
            terp.run(code, path)
        IMPORT.__dict__['immediate'] = True
        terp.addWords({'IMPORT': IMPORT})
        self.unsafeOps = ENABLE_UNSAFE_OPERATIONS
        self.importWordSets(terp, wordSets)

    def importWordSets(self, terp, wordSets):
        if wordSets is None:
            wordSets = ['lists', 'execution', 'math', 'stack', 'values',
                'functions', 'text', 'logic', 'control', 'memory', 'clib',
                'io', 'pythonOps', 'shorthand', 'arithmetic',
                'logic_ops', 'string_ops', 'math_ext',
                'file_io', 'data_structs', 'control_ext',
                'time_date', 'random', 'bitwise_ops', 'network'
            ]

        for wordSet in wordSets:
            words = getattr(self, 'words4{}'.format(wordSet), None)
            if words:
                terp.addWords(words())
            else:
                terp.run('IMPORT {}'.format(wordSet))

    @staticmethod
    def makeForward(name):
        ''' Makes a late-bound word that calls the definition stored in its 'target' attribute. '''
        def forward(terp):
            ''' Template for a word that is referenced before it is defined. '''
            if forward.target is None:
                raise NameError(f'Word {name} is declared but not defined.')
            forward.target(terp)
        forward.target = None
        forward.is_forward = True
        return forward

    @staticmethod
    def makeFunction(code, variables, imm=False, name=None):
        ''' Makes a user-defined word: a block that catches RETURN and supports recursion. '''
        block = AddWords.makeWord(code, imm)
        active = 0
        def function(terp):
            ''' Template for a user-defined word. '''
            nonlocal active
            # Variables are single cells created at compile time, so a recursive
            # call has to preserve the values of the call that it interrupts.
            saved = [(var, var.val) for var in variables] if active else []
            context = terp.functionDepth, terp.breakDepth, terp.continueDepth
            terp.functionDepth += 1
            terp.breakDepth = terp.continueDepth = 0
            active += 1
            outer_frame, terp.frame = terp.frame, None
            observer = terp.observer
            if observer:
                observer.enter(terp, name, variables, saved, code)
            error = None
            try:
                block(terp)
            except ReturnSignal as signal:
                terp.stack.append(signal.value)
            except BaseException as e:
                error = e
                raise
            finally:
                try:
                    if observer:
                        observer.leave(terp, error)
                finally:
                    active -= 1
                    if terp.frame:
                        for memory in terp.frame.values():
                            memory.release()
                    terp.frame = outer_frame
                    terp.functionDepth, terp.breakDepth, terp.continueDepth = context
                    for var, val in saved:
                        var.val = val
        return function

    @staticmethod
    def runLoopBody(terp, word):
        ''' Runs one loop iteration. Returns False if the loop has to stop. '''
        terp.breakDepth += 1
        terp.continueDepth += 1
        try:
            word(terp)
        except ContinueSignal:
            pass
        except BreakSignal:
            return False
        finally:
            terp.breakDepth -= 1
            terp.continueDepth -= 1
        return True

    @staticmethod
    def makeWord(code, imm=False):
        ''' Makes an executable word from list. '''
        # if imm:
        #     print(imm, code)
        def word(terp):
            ''' Template for a word list executor. '''

            ret_val = None
            # if terp.isCompiling():
            #     terp.newAotScope()
            # else:
            depth = terp.getScopeDepth()
            positions = getattr(code, 'positions', None) if terp.observer else None
            terp.newBlockScope()

            try:
                if isinstance(code, list):
                    pointer = 0
                    while pointer < len(code):
                        if imm:
                            i = getattr(code[pointer], '__dict__', {}).get('immediate', False)
                            terp.immediate = i
                        if positions and pointer < len(positions):  # The list may have grown since
                            terp.observer.word(terp, positions[pointer])
                        terp.interpret(code[pointer])
                        pointer += 1
                elif isinstance(code, (types.FunctionType, types.MethodType)):
                    code(terp)
                else:
                    raise TypeError('Invalid callable type, expected word or list.')
            finally:
                # Also leave the scope on errors, RETURN, BREAK and CONTINUE
                while terp.getScopeDepth() > depth:
                    dataStack = terp.popScope()
            ret_val = None

            # Place the return value onto the stack (None if void return)
            if len(dataStack) > 0:
                ret_val = dataStack.pop()
            terp.stack.append(ret_val)

        return word

    @staticmethod
    def evalExpr(terp, val):
        ''' Parses and gets next value from lexer. '''
        import types
        lvl = terp.getScopeDepth()
        val = terp.compile(val)
        if isinstance(val, (types.FunctionType, types.MethodType)) and not val.__dict__.get('dehydrated', False):
            ''' Evaluates before accepting. '''
            val(terp)
            while terp.getScopeDepth() > lvl:
                word = terp.lexer.nextWord()
                terp.interpret(terp.compile(word))
            if len(terp.stack) < 1:
                raise ValueError('Expression does not yield a value.')
            val = terp.stack.pop()
        return val

    @staticmethod
    def words4io():
        ''' Provides Words for output operations. '''
        def PRINT(terp):
            ''' Pops & Displays the Top of Stack (ToS). '''
            terp.stack.require(1)
            print(terp.stack.pop())
        def PSTACK(terp):
            ''' Displays the complete stack. '''
            stackList = terp.stack[:]
            stackList.reverse()
            print('\n'.join(f" -> {repr(val)}" for val in stackList))
        def INPUT(terp):
            ''' Accepts value from user. '''
            val = input()
            num = terp.parseNumber(val)
            if num is not None:
                val = num
            terp.stack.append(val)
        return {
            "PRINT":  PRINT,
            "PSTACK": PSTACK,
            "INPUT":  INPUT
            }

    @staticmethod
    def words4execution():
        ''' Provides Words for controlling execution. '''
        def RAISE(terp):
            ''' Raises an error. Unknown names give a RuntimeError. '''
            error = terp.stack.pop()
            msg = terp.stack.pop()
            print('ERROR: {} - {}'.format(error, msg))
            # The name and the message are data and must never be run as code
            error_class = getattr(builtins, error, None) if isinstance(error, str) else None
            if isinstance(error_class, type) and issubclass(error_class, Exception):
                try:
                    exception = error_class(str(msg))
                except TypeError:  # The class needs other arguments than a message
                    pass
                else:
                    raise exception
            raise RuntimeError('{} - {}'.format(error, msg))
        def EXIT(terp):
            ''' Terminates the execution. '''
            exit()
        return {
            "EXIT":  EXIT,
            "RAISE": RAISE
            }

    @staticmethod
    def words4math():
        ''' Provides Words for several operations. '''
        def CALCGEN(function):
            ''' Generates Words for a specific operation. '''
            def CALC(terp):
                ''' Template word for operations. '''
                terp.stack.require(2)
                n1 = terp.stack.pop()
                n2 = terp.stack.pop()
                terp.stack.append(function(n2, n1))
            return CALC

        # Binary operations
        math_words = {op: CALCGEN(function) for op, function in {
            '+':   operator.add,
            '-':   operator.sub,
            '*':   operator.mul,
            '**':  operator.pow,
            '/':   operator.truediv,
            '//':  operator.floordiv,
            '%':   operator.mod,
            '<<':  operator.lshift,
            '>>':  operator.rshift,
            '&':   operator.and_,
            '|':   operator.or_,
            '^':   operator.xor,
            '<':   operator.lt,
            '>':   operator.gt,
            '<=':  operator.le,
            '>=':  operator.ge,
            '==':  operator.eq,
            '!=':  operator.ne,
            'IN':  lambda n2, n1: n2 in n1,
            'IS':  operator.is_,
            'OR':  lambda n2, n1: n2 or n1,
            'AND': lambda n2, n1: n2 and n1
        }.items()}

        # Unary operation BITNOT remains
        def BITNOT(terp):
            ''' Performs bitwise NOT on the top of stack value '''
            terp.stack.require(1)
            n = terp.stack.pop()
            terp.stack.append(~n)

        def popNumbers(terp, count):
            ''' Pops numeric operands, returned in the order they were pushed. '''
            terp.stack.require(count)
            values = terp.stack[-count:]
            del terp.stack[-count:]
            for value in values:
                if not isinstance(value, (int, float)):
                    raise TypeError(f'Expected a number, got {value!r}.')
            return values
        def truncatedQuotient(n1, n2):
            ''' Divides two integers, rounding toward zero. '''
            quotient = abs(n1) // abs(n2)
            return quotient if (n1 < 0) == (n2 < 0) else -quotient
        def CDIV(terp):
            ''' Divides like C: integer operands give an integer, truncated toward zero. '''
            n1, n2 = popNumbers(terp, 2)
            if isinstance(n1, int) and isinstance(n2, int):
                terp.stack.append(truncatedQuotient(n1, n2))
            else:
                terp.stack.append(n1 / n2)
        def CMOD(terp):
            ''' Integer remainder like C: takes the sign of the dividend. '''
            n1, n2 = popNumbers(terp, 2)
            if not (isinstance(n1, int) and isinstance(n2, int)):
                raise TypeError('CMOD expects integers.')
            terp.stack.append(n1 - n2 * truncatedQuotient(n1, n2))
        def TOINT(terp):
            ''' Converts a number to an integer, truncating toward zero. '''
            terp.stack.append(int(popNumbers(terp, 1)[0]))
        def TOFLOAT(terp):
            ''' Converts a number to a float. '''
            terp.stack.append(float(popNumbers(terp, 1)[0]))

        # Add the words that are not generated from Python operators
        math_words.update({
            "BITNOT":  BITNOT,
            "CDIV":    CDIV,
            "CMOD":    CMOD,
            "TOINT":   TOINT,
            "TOFLOAT": TOFLOAT
        })

        return math_words

    @staticmethod
    def words4stack():
        ''' Provides Words for Stack Operations. '''
        def DUP(terp):
            ''' Duplicate Top of Stack (ToS). '''
            terp.stack.require(1)
            terp.stack.append(terp.stack[-1])
        def DROP(terp):
            ''' Remove Top of Stack (ToS). '''
            terp.stack.require(1)
            terp.stack.pop()
        def SWAP(terp):
            ''' Exchange positions of ToS and second item on stack (2oS). '''
            terp.stack.require(2)
            tos = terp.stack.pop()
            _2os = terp.stack.pop()
            terp.stack.append(tos)
            terp.stack.append(_2os)
        def OVER(terp):
            ''' Copy 2oS on top of stack. '''
            terp.stack.require(2)
            tos = terp.stack.pop()
            _2os = terp.stack.pop()
            terp.stack.append(_2os)
            terp.stack.append(tos)
            terp.stack.append(_2os)
        def ROT(terp):
            ''' Copy 3oS on top of stack. '''
            terp.stack.require(3)
            tos = terp.stack.pop()
            _2os = terp.stack.pop()
            _3os = terp.stack.pop()
            terp.stack.append(_2os)
            terp.stack.append(tos)
            terp.stack.append(_3os)
        return {
            "DUP":  DUP,
            "DROP": DROP,
            "SWAP": SWAP,
            "OVER": OVER,
            "ROT":  ROT
            }

    def words4values(self):
        ''' Provides support for variables and constants. '''
        class Variable:
            ''' Provides a template class for variables. '''
            def __init__(self, val=None, name=None):
                ''' Initializes a Variable object. '''
                self.val = val
                self.name = name
            def access(self, terp):
                ''' Puts a reference to the variable value on the stack. '''
                terp.stack.append(self)

        def VAR(terp):
            ''' Provides creation of variables. '''
            name = terp.lexer.nextWord()
            if name == '':
                raise SyntaxError('Invalid Syntax')
            var = Variable(name=name)
            if terp.definitionVars:
                terp.definitionVars[-1].append(var)
            terp.define(name, var.access, False)

        def PARAM(terp):
            ''' Provides creation of function parameters by getting the value highest in the global scopes. '''
            flag = True
            if (scopeDepth := terp.getScopeDepth()) < 2:
                raise SyntaxError('Invalid Syntax, parameters cannot be set for global scope.')
            scopeDepth -= 1
            while scopeDepth > -1:
                scopeDepth -= 1
                if len((scopedStack := terp.scopedStacks[scopeDepth])) < 1:
                    continue
                val = scopedStack.pop()
                flag = False

                terp.stack.require(1)
                ref = terp.stack.pop()
                ref.val = val
                break
            if flag:
                raise ValueError(f'Function parameter missing')

        def CONST(terp):
            ''' Provides creation of constants. '''
            class Constant:
                ''' Provides a template class with a write-once value. '''
                def __init__(self, val):
                    ''' Initializes a Constant object with a value. '''
                    object.__setattr__(self, 'val', val)
                def __setattr__(self, name, val):
                    ''' Provides a descriptor to prevent changing values. '''
                    if name == 'val':
                        raise AttributeError('Constant Attribute.')
                    object.__setattr__(self, name, val)
                def access(self, terp):
                    ''' Puts the value of the constant on the stack. '''
                    # terp.stack.append(self.val)
                    terp.stack.append(getattr(self, 'val'))
            name = terp.lexer.nextWord()
            val = self.evalExpr(terp, terp.lexer.nextWord())
            if name == '' or val == '':
                raise SyntaxError('Invalid Syntax: Malformed constant definition.')
            elif terp.lookup(name) is not None:
                raise SyntaxError(f'Constant {name} already exists and cannot be redefined.')
            const = Constant(val)
            terp.define(name, const.access)

        def ASSIGN(terp):
            ''' Helps storing values to variables. (INFIX) '''
            nxt = terp.lexer.nextWord()
            if nxt == '':
                raise SyntaxError('Invalid Syntax: Malformed assignment.')
            val = self.evalExpr(terp, nxt)
            def helper(terp):
                terp.stack.require(1)
                ref = terp.stack.pop()
                ref.val = val
            if not terp.isCompiling():
                helper(terp)
            else:
                terp.stack.append(helper)

        def STORE(terp):
            ''' Helps storing values to variables. (POSTFIX) '''
            terp.stack.require(2)
            val = terp.stack.pop()
            ref = terp.stack.pop()
            ref.val = val

        def FETCH(terp):
            ''' Helps retrieving values from variables. '''
            terp.stack.require(1)
            ref = terp.stack.pop()
            terp.stack.append(ref.val)

        CONST.__dict__['immediate'] = True
        VAR.__dict__['immediate'] = True
        ASSIGN.__dict__['immediate'] = True
        return {
            "VAR":   VAR,
            "CONST": CONST,
            "FETCH": FETCH,
            "=":     ASSIGN,
            "STORE": STORE,
            "PARAM": PARAM
            }

    @staticmethod
    def words4text():
        ''' Adds words for handling of comments. '''
        def COMMENT(terp):
            ''' Adds support for comments. '''
            terp.lexer.clearLine()
        def TOSTR(terp):
            ''' Converts a zero-terminated list of character codes to a string. '''
            terp.stack.require(1)
            codes = terp.stack.pop()
            if isinstance(codes, (Block, Pointer)):
                codes = getBytes(codes).decode('utf-8', 'replace')
            elif isinstance(codes, list):
                end = codes.index(0) if 0 in codes else len(codes)
                codes = bytes(code & 255 for code in codes[:end]).decode('utf-8', 'replace')
            terp.stack.append(codes)
        def TOCHARS(terp):
            ''' Converts a string to a zero-terminated list of character codes. '''
            terp.stack.require(1)
            text = terp.stack.pop()
            if isinstance(text, str):
                text = [*text.encode('utf-8'), 0]
            elif not isinstance(text, list) and text != 0:
                raise TypeError(f'Expected a string, got {text!r}.')
            terp.stack.append(text)
        COMMENT.__dict__['immediate'] = True
        return {
            "#":       COMMENT,
            "TOSTR":   TOSTR,
            "TOCHARS": TOCHARS
            }

    def words4pythonOps(self):
        ''' Provides interfaces to the Python backend. '''
        def REQUESTUNSAFE(terp):
            if not self.unsafeOps:
                ans = input("Enter Y to allow potentially unsafe operations:")
                self.unsafeOps = True if ans.upper() == 'Y' else False
        def PYEXEC(terp):
            ''' Executes Python code. '''
            if not self.unsafeOps:
                raise PermissionError('Unsafe Operations are disabled.')
            exec(terp.stack.pop())
        def PYEVAL(terp):
            ''' Evaluates value of Python code. '''
            if not self.unsafeOps:
                raise PermissionError('Unsafe Operations are disabled.')
            terp.stack.append(eval(terp.stack.pop()))
        def PYIMPORT(terp):
            ''' Imports a Python module. '''
            if not self.unsafeOps:
                raise PermissionError('Unsafe Operations are disabled.')
            module = terp.stack.pop()
            exec('global {m}\nimport {m}'.format(m=module))
        def update(function):
            ''' Makes a function that changes its first argument return that argument. '''
            def updated(target, *args):
                function(target, *args)
                return target
            return updated
        # Functions for the bundled libraries, with their number of arguments. They
        # cannot run code or reach files and networks, so they need no permission.
        safeFunctions = {
            'sin':      (math.sin, 1),
            'cos':      (math.cos, 1),
            'tan':      (math.tan, 1),
            'log':      (math.log, 1),
            'exp':      (math.exp, 1),
            'random':   (random.random, 0),
            'randint':  (random.randint, 2),
            'choice':   (random.choice, 1),
            'time':     (time.time, 0),
            'sleep':    (time.sleep, 1),
            'strftime': (lambda timestamp, fmt: time.strftime(fmt, time.localtime(timestamp)), 2),
            'dict':     (dict, 0),
            'set':      (set, 0),
            'put':      (update(operator.setitem), 3),
            'add':      (update(set.add), 2),
            'append':   (update(list.append), 2),
            'slice':    (lambda sequence, start, end: sequence[start:end], 3)
        }
        def PYCALL(terp):
            ''' Calls one of the safe Python functions by name. '''
            name = terp.stack.pop()
            if name not in safeFunctions:
                raise NameError(f'Unknown function for PYCALL: {name}')
            function, count = safeFunctions[name]
            terp.stack.require(count)
            args = terp.stack[len(terp.stack) - count:]
            del terp.stack[len(terp.stack) - count:]
            terp.stack.append(function(*args))
        def PYLITEVAL(terp):
            ''' Evaluates value of Python expressions safely. '''
            terp.stack.append(__import__('ast').literal_eval(terp.stack.pop()))
        return {
            "PYEVAL":        PYEVAL,
            "PYEXEC":        PYEXEC,
            "PYCALL":        PYCALL,
            "PYLITEVAL":     PYLITEVAL,
            "PYIMPORT":      PYIMPORT,
            "REQUESTUNSAFE": REQUESTUNSAFE
            }

    def words4functions(self):
        ''' Supports creation of user-defined words. '''
        def DEF(terp):
            ''' Marks beginning of user-defined words. '''
            name = terp.lexer.nextWord()
            if name == '':
                raise SyntaxError('Invalid Syntax')
            if terp.isCompiling():
                terp.wordNameStack.append("")
            else:
                terp.wordNameStack.append(name)
            # A word that already exists keeps its old meaning inside its redefinition
            forward = terp.lookup(name)
            terp.definitionVars.append([])
            terp.newAotScope()
            if forward is None and terp.wordNameStack[-1] != "":
                forward = self.makeForward(name)
                terp.define(name, forward, False)
            terp.definitionForwards.append(forward)
        def END(terp):
            ''' Marks end of user-defined words. '''
            # if terp.immediate_compiled:
            #     print('WARNING: Immediate words detected, switching END to IMMEND.')
            #     return IMMEND(terp)
            name = terp.wordNameStack.pop()
            variables = terp.definitionVars.pop()
            forward = terp.definitionForwards.pop()
            code = terp.popScope()
            if name != "":
                word = self.makeFunction(code, variables, name=name)
                if getattr(forward, 'is_forward', False):
                    forward.target = word
                terp.define(name, word)
        def DECLARE(terp):
            ''' Declares a word that is defined later, so that other words can refer to it. '''
            name = terp.lexer.nextWord()
            if name == '' or terp.isCompiling():
                raise SyntaxError('Invalid Syntax: DECLARE needs a name and cannot be used in a definition.')
            terp.define(name, self.makeForward(name))
        def IMMEND(terp):
            ''' Marks end of immediate user-defined words. '''
            code = terp.popScope()
            terp.definitionForwards.pop()
            name = terp.wordNameStack.pop()
            word = self.makeFunction(code, terp.definitionVars.pop(), True, name)
            word.__dict__['immediate'] = True
            terp.define(name, word)
        def NEXT(terp):
            ''' Appends next word to stack and skips it during execution. '''
            def helper(terp):
                nxt = terp.lexer.nextWord()
                val = self.evalExpr(terp, nxt)
                terp.stack.append(val)
            helper.__dict__['immediate'] = True
            if len(terp.wordNameStack) == 0:
                # If not in fn definition, execute the word
                helper(terp)
            else:
                # If in fn definition, append the word into fn word definition
                terp.stack.append(helper)
        def RETURN(terp):
            ''' Exits the function and returns a value. Outside a function, the value stays on the stack. '''
            try:
                terp.stack.require(1)
            except IndexError:
                raise ValueError('No value provided.') from None
            if terp.functionDepth > 0:
                raise ReturnSignal(terp.stack.pop())
        NEXT.__dict__['immediate'] = True
        DEF.__dict__['immediate'] = True
        END.__dict__['immediate'] = True
        DECLARE.__dict__['immediate'] = True
        return {
            "DEF":  DEF,
            "END":  END,
            "DECLARE": DECLARE,
            "NEXT": NEXT,
            "RETURN": RETURN
            }

    @staticmethod
    def words4lists():
        ''' Words for list management. '''
        def LIST(terp):
            ''' Creates a list. '''
            terp.newAotScope()
        def LIST_END(terp):
            ''' Marks end of list. '''
            items = terp.popScope()
            if items.positions is None:
                lst = []
            else:
                lst = CodeList()
                lst.positions = items.positions
            lst += items
            terp.stack.append(lst)
            if items.start:
                # The position of a list spans from its opening to its closing bracket
                terp.markPositions(items.start[:3] + terp.position()[3:])
        def LENGTH(terp):
            ''' Gives the length of a list. '''
            terp.stack.require(1)
            terp.stack.append(len(terp.stack.pop()))
        def ITEM(terp):
            ''' Gives an element of a list. '''
            terp.stack.require(2)
            key = terp.stack.pop()
            lst = terp.stack.pop()
            terp.stack.append(lst[key])
        def STORE_ITEM(terp):
            ''' Stores a value in a list at a given index '''
            terp.stack.require(3)
            index = terp.stack.pop()
            lst = terp.stack.pop()
            value = terp.stack.pop()
            lst[index] = value
            terp.stack.append(lst)
        def COPY(terp):
            ''' Replaces a list with a copy, including the lists nested in it. '''
            terp.stack.require(1)
            def copyList(val):
                return [copyList(item) for item in val] if isinstance(val, list) else val
            terp.stack.append(copyList(terp.stack.pop()))
        LIST.__dict__['immediate'] = True
        LIST_END.__dict__['immediate'] = True
        return {
            "[":          LIST,
            "]":          LIST_END,
            "LENGTH":     LENGTH,
            "ITEM":       ITEM,
            "STORE_ITEM": STORE_ITEM,
            "COPY":       COPY
            }

    @staticmethod
    def words4memory():
        ''' Provides the memory of programs compiled by struixCC. '''
        return memoryWords()

    @staticmethod
    def words4clib():
        ''' Provides the C standard library for programs compiled by struixCC. '''
        return libraryWords()

    @staticmethod
    def words4logic():
        ''' Words for logical and boolean operations. '''
        def NOT(terp):
            ''' Provides logical operator NOT(!). '''
            terp.stack.require(1)
            terp.stack.append(not terp.stack.pop())
        def TRUE(terp):
            ''' Represents the boolean True. '''
            terp.stack.append(True)
        def FALSE(terp):
            ''' Represents the boolean False. '''
            terp.stack.append(False)
        TRUE.__dict__['immediate'] = True
        FALSE.__dict__['immediate'] = True
        return {
            "NOT":   NOT,
            "TRUE":  TRUE,
            "FALSE": FALSE
            }

    def words4control(self):
        ''' Provides control structures. '''
        def RUN(terp):
            ''' Provides execution of lists containing struixLang code. '''
            import types
            terp.stack.require(1)
            code = terp.stack.pop()
            if isinstance(code, (types.FunctionType, types.MethodType)):
                code(terp)
            elif isinstance(code, list):
                terp.interpret(self.makeWord(code))
            else:
                raise TypeError('Expected a list or function for RUN')

        def TIMES(terp):
            ''' Iterating structure like for-loop. '''
            terp.stack.require(2)
            n = terp.stack.pop()
            code = terp.stack.pop()
            word = self.makeWord(code)
            if n == float('inf'):
                while self.runLoopBody(terp, word):
                    pass
            else:
                for _ in range(n):
                    if not self.runLoopBody(terp, word):
                        break

        def IFTRUE(terp):
            ''' Performs a task on receiving TRUE. '''
            terp.stack.require(2)
            code = terp.stack.pop()
            cond = terp.stack.pop()
            if cond:
                terp.interpret(self.makeWord(code))

        def IFFALSE(terp):
            ''' Performs a task on receiving FALSE. '''
            terp.stack.require(2)
            code = terp.stack.pop()
            if not terp.stack.pop():
                terp.interpret(self.makeWord(code))

        def IFELSE(terp):
            ''' Performs different tasks based on boolean value. '''
            terp.stack.require(3)
            code2 = terp.stack.pop()
            code1 = terp.stack.pop()
            if terp.stack.pop():
                terp.interpret(self.makeWord(code1))
            else:
                terp.interpret(self.makeWord(code2))

        def WHILE(terp):
            ''' Variable-iteration, entry-control loop. '''
            terp.stack.require(2)
            code = self.makeWord(terp.stack.pop())
            cond = self.makeWord(terp.stack.pop())
            while True:
                cond(terp)
                terp.stack.require(1)
                if not terp.stack.pop():
                    break
                if not self.runLoopBody(terp, code):
                    break

        def DOWHILE(terp):
            ''' Variable-iteration, exit-control loop. '''
            terp.stack.require(2)
            code = self.makeWord(terp.stack.pop())
            cond = self.makeWord(terp.stack.pop())
            while True:
                if not self.runLoopBody(terp, code):
                    break
                cond(terp)
                terp.stack.require(1)
                if not terp.stack.pop():
                    break

        def FOR(terp):
            ''' WHILE loop with a step block that also runs after CONTINUE. '''
            terp.stack.require(3)
            code = self.makeWord(terp.stack.pop())
            step = self.makeWord(terp.stack.pop())
            cond = self.makeWord(terp.stack.pop())
            while True:
                cond(terp)
                if not terp.stack.pop():
                    break
                if not self.runLoopBody(terp, code):
                    break
                step(terp)
                terp.stack.pop()  # The step runs for its side effects only

        def BREAKABLE(terp):
            ''' Runs a block once. BREAK leaves the block, CONTINUE affects the enclosing loop. '''
            terp.stack.require(1)
            word = self.makeWord(terp.stack.pop())
            terp.breakDepth += 1
            try:
                word(terp)
            except BreakSignal:
                pass
            finally:
                terp.breakDepth -= 1

        def BREAK(terp):
            ''' Leaves the innermost loop or BREAKABLE block. '''
            if terp.breakDepth < 1:
                raise SyntaxError('BREAK used outside a loop or BREAKABLE block.')
            raise BreakSignal()

        def CONTINUE(terp):
            ''' Skips to the next iteration of the innermost loop. '''
            if terp.continueDepth < 1:
                raise SyntaxError('CONTINUE used outside a loop.')
            raise ContinueSignal()

        return {
            "RUN":     RUN,
            "TIMES":   TIMES,
            "IFTRUE":  IFTRUE,
            "IFFALSE": IFFALSE,
            "IFELSE":  IFELSE,
            "WHILE":   WHILE,
            "DOWHILE": DOWHILE,
            "FOR":     FOR,
            "BREAKABLE": BREAKABLE,
            "BREAK":   BREAK,
            "CONTINUE": CONTINUE
            }
