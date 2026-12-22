''' The memory of C programs: blocks of cells, and pointers to these cells.

An array is a Block with one cell for each element. The cells of a two-dimensional array hold
the Blocks of its rows. A Pointer is a Block and an index, and the null pointer is the number 0.
Each access is checked, and errors name the line of the C program.

Words that can fail are followed by the C position, for example M.ITEM main.c:12. They read it
when the program is loaded, so it costs no time when the program runs.

Types are written as i (integer), f (floating-point number), c (character), b (_Bool), p (pointer),
and [3]i for an array.
'''

from urllib.parse import unquote

from .struixTerp import ProgramError


class Unset:
    ''' The value of a variable or cell that the program has not set yet. '''
    def __repr__(self):
        return 'unset'

UNSET = Unset()


class Block(list):
    ''' A piece of memory. A list, so the words for lists also work with it. '''
    __slots__ = ('type', 'name', 'origin', 'alive')

    def __init__(self, cells, cell_type, name=None, origin='local'):
        super().__init__(cells)
        self.type = cell_type  # The type of each cell
        self.name = name       # The C name of the variable, or None
        self.origin = origin   # 'global', 'local', 'literal', or 'word' for a value from a struixLang word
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
        return f"<pointer to {self.block.name or 'memory'}[{self.index}]>"


def makeBlock(type_code, name, origin, is_zero):
    ''' Makes the block of an array, with cells that are zero or not set. '''
    size, _, cell_type = type_code[1:].partition(']')
    if cell_type[0] == '[':
        cells = [makeBlock(cell_type, name, origin, is_zero) for _ in range(int(size))]
    else:
        cells = [(0.0 if cell_type == 'f' else 0) if is_zero else UNSET] * int(size)
    return Block(cells, cell_type, name, origin)


def describe(block):
    ''' Names a block in an error message. '''
    return f"'{block.name}'" if block.name else 'the string constant' if block.origin == 'literal' else 'the memory'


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
        cells = 'only element 0' if len(base) == 1 else f'elements 0 to {len(base) - 1}'
        return f'Index {index} is outside {describe(base)}, which has {cells}'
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
                raise ProgramError(f'Element {index} of {describe(base)} is used before it has a value{place}')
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

    def makeAllocator(is_zero):
        ''' Makes M.ZERO and M.ROOM, which are followed by a type and a name: ( -- block ) '''
        def word(terp):
            type_code, name = terp.lexer.nextWord(), terp.lexer.nextWord()
            def allocate(terp):
                is_local = terp.functionDepth > 0
                block = makeBlock(type_code, name, 'local' if is_local else 'global', is_zero)
                if is_local:
                    if terp.frame is None:
                        terp.frame = {}
                    elif allocate in terp.frame:
                        terp.frame[allocate].release()  # Declared again in the next turn of a loop
                    terp.frame[allocate] = block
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
            value = [*value.encode('utf-8'), 0]
        if isinstance(value, Block):
            value = Pointer(value, 0)
        elif isinstance(value, list):
            value = Pointer(Block(value, 'i', None, 'word'), 0)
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
        'M.ZERO':    makeAllocator(True),
        'M.ROOM':    makeAllocator(False),
        'M.TEXT':    TEXT,
        'M.DECAY':   DECAY,
        'M.POINTER': POINTER,
        'M.LIST':    LIST
    }
