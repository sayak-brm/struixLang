''' The memory of C programs: blocks of cells, and pointers to these cells.

An array is a Block with one cell for each element. The cells of a two-dimensional array hold
the Blocks of its rows. A Pointer is a Block and an index, and the null pointer is the number 0.
A variable whose address is taken is a Block with one cell.
Each access is checked, and errors name the line of the C program.

Words that can fail are followed by the C position, for example M.ITEM main.c:12. They read it
when the program is loaded, so it costs no time when the program runs.

Types are written as i (integer), f (floating-point number), c (character), b (_Bool), p (pointer),
and [3]i for an array. The cells of memory from a struixLang word can have any type, written as ?.
'''

from urllib.parse import unquote

from .struixTerp import ProgramError


class Unset:
    ''' The value of a variable or cell that the program has not set yet. '''
    def __repr__(self):
        return 'unset'

UNSET = Unset()
TYPE_NAMES = {'i': 'integers', 'f': 'floating-point numbers', 'c': 'characters', 'b': '_Bool values',
              'p': 'pointers', '[': 'arrays'}


class Block(list):
    ''' A piece of memory. A list, so the words for lists also work with it. '''
    __slots__ = ('type', 'name', 'origin', 'is_variable', 'alive')

    def __init__(self, cells, cell_type, name=None, origin='local', is_variable=False):
        super().__init__(cells)
        self.type = cell_type  # The type of each cell
        self.name = name       # The C name of the variable, or None
        self.origin = origin   # 'global', 'local', 'literal', or 'word' for a value from a struixLang word
        self.is_variable = is_variable  # Whether it is a single variable instead of an array
        self.alive = True      # False once the function that owns it has returned

    def release(self):
        ''' Marks the block and the blocks in its cells as gone. '''
        self.alive = False
        if self.type[0] == '[':
            for cell in self:
                cell.release()


class Pointer:
    ''' A pointer to a cell of a block. Never changes. '''
    __slots__ = ('block', 'index')

    def __init__(self, block, index):
        self.block = block
        self.index = index

    def __repr__(self):
        name = self.block.name or 'memory'
        return f'<pointer to {name}>' if self.block.is_variable else f'<pointer to {name}[{self.index}]>'


def zeroValue(cell_type):
    ''' Returns the zero of a type. '''
    return 0.0 if cell_type == 'f' else 0


def makeBlock(type_code, name, origin, is_zero):
    ''' Makes the block of an array or a variable, with cells that are zero or not set. '''
    if type_code[0] != '[':
        return Block([zeroValue(type_code) if is_zero else UNSET], type_code, name, origin, True)
    size, _, cell_type = type_code[1:].partition(']')
    if cell_type[0] == '[':
        cells = [makeBlock(cell_type, name, origin, is_zero) for _ in range(int(size))]
    else:
        cells = [zeroValue(cell_type) if is_zero else UNSET] * int(size)
    return Block(cells, cell_type, name, origin)


def describe(block):
    ''' Names a block in an error message. '''
    return f"'{block.name}'" if block.name else 'the string constant' if block.origin == 'literal' else 'the memory'


def describeSize(block):
    ''' Tells which elements a block has. '''
    if block.is_variable:
        return 'is a single variable'
    return 'has only element 0' if len(block) == 1 else f'has elements 0 to {len(block) - 1}'


def findProblem(base, index, is_write=False):
    ''' Explains why a cell cannot be used. Returns None if it can. '''
    if isinstance(base, Pointer):
        base, index = base.block, base.index + index
    if isinstance(base, (int, float)) and base == 0:
        return 'Null pointer used'
    if base is UNSET or base is None:
        return 'Pointer used before it has a value'
    if not isinstance(base, Block):
        return f'{base!r} is not an array'
    if not base.alive:
        return f'{describe(base)} no longer exists, as its function has returned'
    if not 0 <= index < len(base):
        return f'Index {index} is outside {describe(base)}, which {describeSize(base)}'
    if is_write and base.origin == 'literal':
        return 'A string constant cannot be changed'
    return None


def resolve(value, is_write=False):
    ''' Returns the block and index that an array or pointer refers to, after checking it. '''
    problem = findProblem(value, 0, is_write)
    if problem:
        raise ValueError(problem)
    return (value.block, value.index) if isinstance(value, Pointer) else (value, 0)


def formatPlace(text):
    ''' Turns the position after a word, such as main.c:12, into the end of an error message. '''
    file, _, line = text.rpartition(':')
    if line == '0':
        return ''
    return f' ({unquote(file)}, line {line})' if file else f' (line {line})'


def positioned(makeHelper):
    ''' Makes a word that reads the C position after it. makeHelper gets the end for error messages. '''
    def word(terp):
        helper = makeHelper(formatPlace(terp.lexer.nextWord()))
        if terp.isCompiling():
            terp.stack.append(helper)
        else:
            helper(terp)
    word.immediate = True
    return word


def memoryWords():
    ''' Makes the words for the memory of C programs. '''
    pop = list.pop  # Stack.pop would check the size of the stack again

    def makeGET(place):
        ''' M.GET: fetches the value of a variable that may not have one. '''
        def GET(terp):
            variable = terp.stack.pop()
            value = variable.val
            if value is UNSET or value is None:
                name = variable.name.partition('$')[0]
                raise ProgramError(f"Variable '{name}' is used before it has a value{place}")
            terp.stack.append(value)
        return GET

    def UNSETS(terp):
        ''' M.UNSET: takes the value of a variable away. '''
        terp.stack.pop().val = UNSET

    def makeITEM(place):
        ''' M.ITEM: ( array index -- value ) '''
        def ITEM(terp):
            stack = terp.stack
            if len(stack) < 2:
                stack.require(2)
            index = pop(stack)
            base = pop(stack)
            if type(base) is Pointer:
                index += base.index
                base = base.block
            if type(base) is not Block or not base.alive or not 0 <= index < len(base):
                raise ProgramError(findProblem(base, index) + place)
            value = base[index]
            if value is UNSET:
                what = 'Variable' if base.is_variable else f'Element {index} of'
                raise ProgramError(f'{what} {describe(base)} is used before it has a value{place}')
            stack.append(value)
        return ITEM

    def makePUT(place):
        ''' M.PUT: ( value array index -- ) '''
        def PUT(terp):
            stack = terp.stack
            if len(stack) < 3:
                stack.require(3)
            index = pop(stack)
            base = pop(stack)
            if type(base) is Pointer:
                index += base.index
                base = base.block
            if type(base) is not Block or not base.alive or not 0 <= index < len(base) or base.origin == 'literal':
                raise ProgramError(findProblem(base, index, True) + place)
            base[index] = pop(stack)
        return PUT

    def makeADD(sign):
        def makeHelper(place):
            ''' M.ADD and M.SUB: ( pointer number -- pointer ) The end of an array is allowed, but has no value. '''
            def ADD(terp):
                stack = terp.stack
                if len(stack) < 2:
                    stack.require(2)
                offset = sign * pop(stack)
                base = pop(stack)
                index = offset
                if type(base) is Pointer:
                    index += base.index
                    base = base.block
                if type(base) is not Block or not base.alive:
                    raise ProgramError(findProblem(base, 0) + place)
                if not 0 <= index <= len(base):
                    raise ProgramError(f'Pointer moves to index {index}, outside {describe(base)}, '
                                       f'which {describeSize(base)}{place}')
                stack.append(Pointer(base, index))
            return ADD
        return makeHelper

    def split(value):
        ''' Returns the block and index of an array or pointer. The null pointer has no block. '''
        return (value.block, value.index) if isinstance(value, Pointer) else (value, 0) \
            if isinstance(value, Block) else (None, 0)

    def makeDIFF(place):
        ''' M.DIFF: ( pointer pointer -- number ) The distance in elements. '''
        def DIFF(terp):
            right, left = terp.stack.pop(), terp.stack.pop()
            (left_block, left_index), (right_block, right_index) = split(left), split(right)
            if left_block is None or right_block is None:
                raise ProgramError(f'Null pointer subtracted or ordered{place}')
            if left_block is not right_block:
                raise ProgramError(f'Pointers to {describe(left_block)} and {describe(right_block)} '
                                   f'cannot be subtracted or ordered{place}')
            terp.stack.append(left_index - right_index)
        return DIFF

    def SAME(terp):
        ''' M.SAME: ( pointer pointer -- boolean ) '''
        right, left = split(terp.stack.pop()), split(terp.stack.pop())
        terp.stack.append(left[0] is right[0] and left[1] == right[1])

    def CAST(terp):
        ''' M.CAST, followed by a type and a position: turns a void pointer into a pointer to this type. '''
        type_code = terp.lexer.nextWord()
        def makeHelper(place):
            def cast(terp):
                terp.stack.require(1)
                value = terp.stack[-1]
                if isinstance(value, Pointer) and value.block.type not in (type_code, '?'):
                    raise ProgramError(f'{describe(value.block)} holds {TYPE_NAMES[value.block.type[0]]}, '
                                       f'not {TYPE_NAMES[type_code[0]]}{place}')
            return cast
        positioned(makeHelper)(terp)
    CAST.immediate = True

    def makeAllocator(is_zero):
        ''' Makes the words that are followed by a type and a name.

        M.ZERO and M.ROOM: ( -- block ), M.BOX: ( variable -- ) moves the value of a variable into a block
        '''
        def word(terp):
            type_code, name = terp.lexer.nextWord(), terp.lexer.nextWord()
            def allocate(terp):
                is_local = terp.functionDepth > 0
                block = makeBlock(type_code, name, 'local' if is_local else 'global', is_zero)
                if is_zero is None:
                    variable = terp.stack.pop()
                    block[0], variable.val = variable.val, block
                if is_local:
                    if terp.frame is None:
                        terp.frame = {}
                    elif allocate in terp.frame:
                        terp.frame[allocate].release()  # Declared again in the next turn of a loop
                    terp.frame[allocate] = block
                if is_zero is not None:
                    terp.stack.append(block)
            if terp.isCompiling():
                terp.stack.append(allocate)
            else:
                allocate(terp)
        word.immediate = True
        return word

    def TEXT(terp):
        ''' M.TEXT: turns the list before it into a string constant when the program is loaded. '''
        terp.stack.require(1)
        terp.stack[-1] = Pointer(Block(terp.stack[-1], 'c', None, 'literal'), 0)
    TEXT.immediate = True

    def DECAY(terp):
        ''' M.DECAY: ( array -- pointer ) '''
        value = terp.stack.pop()
        terp.stack.append(Pointer(value, 0) if isinstance(value, Block) else value)

    def POINTER(terp):
        ''' M.POINTER: turns a string or list from a struixLang word into a pointer. '''
        value = terp.stack.pop()
        if isinstance(value, str):
            value = Block([*value.encode('utf-8'), 0], 'c', None, 'word')
        if isinstance(value, Block):
            value = Pointer(value, 0)
        elif isinstance(value, list):
            value = Pointer(Block(value, '?', None, 'word'), 0)
        elif not isinstance(value, Pointer) and value != 0:
            raise TypeError(f'Expected a string or list, got {value!r}.')
        terp.stack.append(value)

    def LIST(terp):
        ''' M.LIST: turns a pointer into the list that struixLang words expect. '''
        value = terp.stack.pop()
        if isinstance(value, Pointer):
            value = value.block if value.index == 0 else value.block[value.index:]
        terp.stack.append(value)

    return {
        'M.GET':     positioned(makeGET),
        'M.UNSET':   UNSETS,
        'M.ITEM':    positioned(makeITEM),
        'M.PUT':     positioned(makePUT),
        'M.ADD':     positioned(makeADD(1)),
        'M.SUB':     positioned(makeADD(-1)),
        'M.DIFF':    positioned(makeDIFF),
        'M.SAME':    SAME,
        'M.CAST':    CAST,
        'M.BOX':     makeAllocator(None),
        'M.ZERO':    makeAllocator(True),
        'M.ROOM':    makeAllocator(False),
        'M.TEXT':    TEXT,
        'M.DECAY':   DECAY,
        'M.POINTER': POINTER,
        'M.LIST':    LIST
    }
