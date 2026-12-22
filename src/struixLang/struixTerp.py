##   Copyright 2016-24 Sayak Brahmachari

import traceback
from . import struixLexer

class ProgramError(Exception):
    ''' An error in a C program. The message is complete and names the C line. '''

class ControlSignal(BaseException):
    ''' Unwinds nested blocks. Not an Exception, so error handlers do not intercept it. '''

class BreakSignal(ControlSignal):
    ''' Raised by BREAK, caught by the innermost loop or BREAKABLE block. '''

class ContinueSignal(ControlSignal):
    ''' Raised by CONTINUE, caught by the innermost loop. '''

class ReturnSignal(ControlSignal):
    ''' Raised by RETURN, caught by the innermost user-defined word. '''
    def __init__(self, value):
        super().__init__()
        self.value = value

class Observer:
    ''' Base class for tools that follow a running program. Set Terp.observer before the program is loaded.

    A position is a tuple (source, line, column, end line, end column). The source is the name that
    was given to Terp.run, or the path of a library. Code loaded without an observer has no positions.
    '''
    def word(self, terp, position):
        ''' Called before a word of the program or of a block runs. '''

    def enter(self, terp, name, variables, saved, code):
        ''' Called when a user-defined word starts.

        saved holds the (variable, value) pairs of the call that a recursive call interrupts.
        '''

    def leave(self, terp, error):
        ''' Called when a user-defined word ends, before the saved values are restored.

        error is the exception that ends the word, or None. The result is then on the stack.
        '''

class CodeList(list):
    ''' List that knows the source positions of its items. Only used with an observer. '''
    positions = None

class Stack(list):
    ''' Data stack of a scope. Operands that it lacks are taken from the enclosing stack. '''
    positions = None  # Positions of the items, if a block is compiled for an observer
    start = None      # Position of the word that opened the block

    def __init__(self, parent=None):
        super().__init__()
        self.parent = parent

    def require(self, count):
        ''' Makes sure that the stack itself holds at least the given number of values. '''
        missing = count - len(self)
        if missing <= 0:
            return
        if self.parent is None:
            raise IndexError('Not enough items on stack.')
        self.parent.require(missing)
        self[:0] = self.parent[-missing:]
        del self.parent[-missing:]

    def pop(self, index=-1):
        ''' Removes and returns a value, by default the top of the stack. '''
        if index < 0:
            self.require(-index)
        return super().pop(index)

    def __getitem__(self, index):
        if isinstance(index, int) and index < 0:
            self.require(-index)
        return super().__getitem__(index)

class Terp:
    ''' Interpreter for struixLang. '''
    
    def __init__(self):
        self.scopedDictionaries = [{}]
        self.dictionary = self.scopedDictionaries[0]
        self.immediate = False
        self.immediate_compiled = False
        self.wordNameStack = []
        self.definitionVars = []  # Variables declared by each open DEF
        self.definitionForwards = []  # Late-bound word to resolve at the END of each open DEF
        # Enclosing constructs of the running code, reset inside every user-defined word
        self.functionDepth = 0
        self.breakDepth = 0
        self.continueDepth = 0
        self.scopedStacks = [Stack()]
        self.stack = self.scopedStacks[0]
        self.areScopesFn = [True]
        self.lexerQueue = []
        self.lexer = struixLexer.Lexer("")
        self.observer = None  # An Observer, or None
        self.structs = {}     # Members of the structs in a C program
        self.heap = {}        # Memory from malloc that a C program has not freed
        self.frame = None     # Memory blocks of the running word by the code that made them, or None

    def addWords(self, newWords):
        ''' Adds given words to interpreter dictionary. '''
        self.dictionary.update(newWords)

    def define(self, word, code, is_global=True):
        ''' Defines (or redefines) a word in the dictionary. '''
        if is_global:
            for scoped_dict in reversed(self.scopedDictionaries):
                if word in scoped_dict.keys():
                    scoped_dict[word] = code
                    return
        self.dictionary[word] = code

    def lookup(self, word):
        ''' Returns a word with given key from dictionary. '''
        if not isinstance(word, str): return None
        for scoped_dict in reversed(self.scopedDictionaries):
            if word in scoped_dict.keys():
                return scoped_dict[word]
        return None

    @staticmethod
    def parseNumber(string):
        ''' Parses a string to either an integer or a float. '''
        try:
            num = int(string)
        except ValueError:
            try:
                num = float(string)
            except ValueError:
                num = None
        return num

    def run(self, text, source=None):
        ''' Starts processing of struixLang code with enhanced error reporting. '''
        try:
            self.lexerQueue.append(self.lexer)
            self.lexer = struixLexer.Lexer(text, source)

            while self.lexer.peekWord():
                try:
                    word_text = self.lexer.nextWord()
                    word = self.compile(word_text)
                    if self.observer and not self.isCompiling():
                        self.observer.word(self, self.position())
                    self.interpret(word)
                except ProgramError:
                    raise
                except Exception as e:
                    # Include the word and position in the exception message
                    if not isinstance(e, RecursionError):  # Its traceback has thousands of lines
                        traceback.print_exc()
                    line_number = self.lexer.line_number
                    column_number = self.lexer.column_number - len(word_text)
                    raise Exception(f"Error processing word '{word_text}' at line {line_number}, column {column_number}: {e}") from e
        finally:
            self.lexer = self.lexerQueue.pop()

    def interpret(self, word):
        ''' Executes struixLang code. '''
        import types
        if not self.isCompiling() or self.immediate:
            if isinstance(word, (types.FunctionType, types.MethodType)):
                word(self)
            else:
                self.stack.append(word)
            self.immediate = False
        else:
            self.stack.append(word)
        if self.observer:
            self.markPositions(self.position())

    def position(self):
        ''' Returns the position of the word that the lexer has just read. '''
        lexer = self.lexer
        return (lexer.source, *lexer.word_start, lexer.line_number, lexer.column_number)

    def markPositions(self, position):
        ''' Records the position of the items that were just added to the block being compiled. '''
        positions = self.stack.positions
        if positions is not None:
            positions += [position] * (len(self.stack) - len(positions))

    def compile(self, word, errMsg='Unknown Word: {}'):
        """ Compiles struixLang code to its internal representation. """
        import types
        num = self.parseNumber(word) if not isinstance(word, (types.FunctionType, types.MethodType)) else None
        fn = word if isinstance(word, (types.FunctionType, types.MethodType)) else self.lookup(word)

        if fn:
            self.immediate = fn.__dict__.get('immediate', False) and self.getScopeDepth() > 1
            self.immediate_compiled |= self.immediate
            # if self.immediate_compiled:
            #     print(f"Warning: Immediate word '{word}' is being {'compiled' if self.isCompiling() else 'interpreted'}.")
            return fn
        elif isinstance(num, (int, float)):
            return num
        elif isinstance(word, str) and word.startswith(('"""', "'''")):
            self.lexer.unread(word[3:])
            return self.lexer.charsTillMultiline(word[:3])  # Handle multi-line strings
        elif (word := str(word))[0] in ['\'', '\"']:
            word = str(word)
            if len(word) > 1 and word[-1] == word[0]:
                return word[1:-1]
            return word[1:] + self.lexer.charsTill(word[0])
        else:
            # if self.isCompiling() and not dehydrated:
            #     def dehydrated_compile(terp):
            #         print(f"Hydrated lookup: {word} {terp.lexer.line_number} {terp.lexer.column_number}")
            #         fn = terp.compile(word, 'Runtime Error: Undefined symbol: {}', dehydrated=True)
            #         fn(terp)
            #     dehydrated_compile.__dict__['dehydrated'] = True
            #     return dehydrated_compile
            raise ValueError(errMsg.format(word))

    def newBlockScope(self):
        ''' Switches to a new block scope buffer. '''
        # Code runs with access to the caller's values, but never to a definition or list being compiled
        self.newScope(True, Stack(self.stack if self.areScopesFn[-1] else None))

    def newAotScope(self):
        ''' Switches to a new AOT scope buffer. '''
        stack = Stack()
        if self.observer:
            stack.positions = []
            stack.start = self.position()
        self.newScope(False, stack)

    def newScope(self, is_fn, stack):
        ''' Discretely replaces the data stack with a new scope buffer. '''
        # Nothing here may call Python code: a recursion error would leave the scope half open
        self.areScopesFn.append(is_fn)

        # Push words dict to new AOT/BLOCK scope
        self.dictionary = {}
        self.scopedDictionaries.append(self.dictionary)

        # Push data stack to new AOT/BLOCK scope
        self.stack = stack
        self.scopedStacks.append(stack)

    def popScope(self):
        ''' Discretely replaces the compile buffer with a new scope stack. '''
        if self.getScopeDepth() > 1:
            self.immediate_compiled = False
            self.areScopesFn.pop()

            # Pop and garbage collect words dict from AOT/BLOCK scope
            self.scopedDictionaries.pop()
            self.dictionary = self.scopedDictionaries[-1]

            # Pop and return data stack from AOT/BLOCK scope
            dataStack = self.scopedStacks.pop()
            self.stack = self.scopedStacks[-1]
            return dataStack
        return self.scopedStacks[0]

    def getScopeDepth(self):
        ''' Returns the depth of the current scope. '''
        return len(self.areScopesFn)

    def isCompiling(self):
        ''' Checks if the interpreter is in compile mode. '''
        return not self.areScopesFn[-1]
