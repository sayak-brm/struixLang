''' The memory of C programs: blocks of cells, and pointers to these cells.

An array is a Block with one cell for each element. The cells of a two-dimensional array hold
the Blocks of its rows. A Pointer is a Block and an index, and the null pointer is the number 0.
A variable whose address is taken is a Block with one cell. A struct is a Block with one cell for each
member. The cells of an array of structs, or of a struct in a struct, hold the Blocks of the structs.
Each access is checked, and errors name the line of the C program.

Words that can fail are followed by the C position, for example M.ITEM main.c:12. They read it
when the program is loaded, so it costs no time when the program runs.

Types are written as i (integer), f (floating-point number), c (character), b (_Bool), p (pointer),
and [3]i for an array. Numbers of an unusual size have it after the letter, such as i8 for long.
Memory from malloc has the type u until a pointer with a type refers to it.
A struct is written as {Point:8}, with its name and size. M.STRUCT defines its members. A variable in
a block of its own is written as &i. The cells of memory from a struixLang word can have any type, written as ?.
'''

from collections import namedtuple
from urllib.parse import unquote

from .struixTerp import ProgramError


class Unset:
    ''' The value of a variable or cell that the program has not set yet. '''
    def __repr__(self):
        return 'unset'

UNSET = Unset()
TYPE_NAMES = {'i': 'integers', 'f': 'floating-point numbers', 'c': 'characters', 'b': '_Bool values',
              'p': 'pointers', '[': 'arrays', 'u': 'nothing yet', '{': 'structs'}
TYPE_SIZES = {'i': 4, 'f': 8, 'c': 1, 'b': 1, 'p': 8}
HeapInfo = namedtuple('HeapInfo', 'size is_zero place')  # Size in bytes, and the place without brackets


class Block(list):
    ''' A piece of memory. A list, so the words for lists also work with it. '''
    __slots__ = ('type', 'name', 'origin', 'is_variable', 'alive', 'heap', 'members')

    def __init__(self, cells, cell_type, name=None, origin='local', is_variable=False):
        super().__init__(cells)
        self.type = cell_type  # The type of each cell
        self.name = name       # The C name of the variable, or None
        self.heap = None       # HeapInfo of memory from malloc, unless it is part of a larger block
        self.members = None    # The (name, type) pairs of the members, if it is a struct
        self.origin = origin   # 'global', 'local', 'heap', 'literal', or 'word' for a value from a struixLang word
        self.is_variable = is_variable  # Whether it is a single variable instead of an array
        self.alive = True      # False once the function that owns it has returned

    def release(self):
        ''' Marks the block and the blocks in its cells as gone. '''
        self.alive = False
        if self.members is not None or self.type[0] in '[{':
            for cell in self:
                if isinstance(cell, Block):
                    cell.release()

    def cellType(self, index):
        ''' Returns the type of a cell, or of any cell if the index is the end of an array. '''
        return self.members[index][1] if self.members is not None else self.type


class Pointer:
    ''' A pointer to a cell of a block. Never changes. '''
    __slots__ = ('block', 'index')

    def __init__(self, block, index):
        self.block = block
        self.index = index

    def __repr__(self):
        name = self.block.name or 'memory'
        if self.block.members is not None:
            return f'<pointer to {name}.{self.block.members[self.index][0]}>'
        return f'<pointer to {name}>' if self.block.is_variable else f'<pointer to {name}[{self.index}]>'


def zeroValue(cell_type):
    ''' Returns the zero of a type. '''
    return 0.0 if cell_type[0] == 'f' else 0


def sizeOf(type_code):
    ''' Returns the size of a type in bytes, as in common 64-bit systems. '''
    if type_code[0] == '[':
        size, _, cell_type = type_code[1:].partition(']')
        return int(size) * sizeOf(cell_type)
    if type_code[0] == '{':
        return int(type_code[1:-1].partition(':')[2])
    return int(type_code[1:] or TYPE_SIZES[type_code[0]])


def typeName(type_code, other):
    ''' Names a type in a message, with the size if it is the only difference to another type. '''
    if type_code[0] == '{':
        return f"'struct {type_code[1:].partition(':')[0].partition('$')[0]}'"
    name = TYPE_NAMES[type_code[0]]
    return f'{sizeOf(type_code)}-byte {name}' if type_code[0] == other[0] else name


def makeValue(type_code, name, origin, is_zero, structs):
    ''' Makes the first value of a cell or variable, which is zero or not set. For arrays and structs, this is a Block. '''
    if type_code[0] == '&':
        cell_type = type_code[1:]
        return Block([makeValue(cell_type, name, origin, is_zero, structs)], cell_type, name, origin, True)
    if type_code[0] == '{':
        members = structs[type_code]
        block = Block([makeValue(member_type, name and f'{name}.{member}', origin, is_zero, structs)
                       for member, member_type in members], type_code, name, origin)
        block.members = members
        return block
    if type_code[0] != '[':
        return zeroValue(type_code) if is_zero else UNSET
    size, _, cell_type = type_code[1:].partition(']')
    if cell_type[0] in '[{':
        cells = [makeValue(cell_type, name, origin, is_zero, structs) for _ in range(int(size))]
    else:
        cells = [zeroValue(cell_type) if is_zero else UNSET] * int(size)
    return Block(cells, cell_type, name, origin)


def describe(block):
    ''' Names a block in an error message. '''
    if block.name:
        return f"'{block.name}'"
    if block.heap and block.heap.place:
        return f'the memory allocated in {block.heap.place}'
    return 'the string constant' if block.origin == 'literal' else 'the memory'


def copyCells(source, target):
    ''' Copies a struct or array, including those in it, without replacing any block. '''
    for index, value in enumerate(source):
        if isinstance(value, Block):
            copyCells(value, target[index])
        else:
            target[index] = value


def cloneBlock(block, name=None):
    ''' Returns a copy of a struct or array with blocks of its own. '''
    clone = Block([cloneBlock(cell) if isinstance(cell, Block) else cell for cell in block], block.type, name or block.name)
    clone.members = block.members
    return clone


def describeSize(block):
    ''' Tells which elements a block has. '''
    if len(block) == 0:
        return 'has no elements'
    if block.is_variable:
        return 'is a single variable'
    return 'has only element 0' if len(block) == 1 else f'has elements 0 to {len(block) - 1}'


def findProblem(base, index, is_write=False):
    ''' Explains why a cell cannot be used. Returns None if it can. '''
    if isinstance(base, Pointer):
        if index != 0 and base.block.members is not None and base.block.alive:
            return f"Index {index} is outside member '{base.block.members[base.index][0]}' of {describe(base.block)}"
        base, index = base.block, base.index + index
    if isinstance(base, (int, float)) and base == 0:
        return 'Null pointer used'
    if base is UNSET or base is None:
        return 'Pointer used before it has a value'
    if not isinstance(base, Block):
        return f'{base!r} is not an array'
    if not base.alive:
        if base.origin == 'heap':
            name = describe(base)
            return f'{name[0].upper()}{name[1:]} has already been freed'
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


def getBytes(value):
    ''' Returns the characters of a C string without the terminating zero. '''
    if isinstance(value, str):  # From a struixLang word
        return value.encode('utf-8')
    block, index = resolve(value)
    try:
        codes = block[index:block.index(0, index)]
    except ValueError:
        raise ValueError('String without a terminating zero') from None
    if UNSET in codes:
        raise ValueError('String with a character that has no value')
    return bytes(code & 255 for code in codes)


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


def heapWords():
    ''' Makes the words for malloc, calloc and free. Terp.heap holds the memory that is not freed yet. '''
    def allocate(terp, name, size, is_zero, place):
        if size < 0:
            raise ProgramError(f'{name}: The size {size} is negative{place}')
        block = Block([], 'u', None, 'heap')
        block.heap = HeapInfo(size, is_zero, place[2:-1])
        terp.heap[id(block)] = block
        terp.stack.append(Pointer(block, 0))

    def makeMALLOC(place):
        def MALLOC(terp):
            allocate(terp, 'malloc', terp.stack.pop(), False, place)
        return MALLOC

    def makeCALLOC(place):
        def CALLOC(terp):
            allocate(terp, 'calloc', terp.stack.pop() * terp.stack.pop(), True, place)
        return CALLOC

    def makeFREE(place):
        def FREE(terp):
            pointer = terp.stack.pop()
            terp.stack.append(0)  # Each function leaves a value
            if not isinstance(pointer, Pointer):
                return  # The null pointer
            block = pointer.block
            if block.origin != 'heap':
                raise ProgramError(f'free: {describe(block)} was not allocated with malloc{place}')
            if not block.alive:
                raise ProgramError(f'free: {findProblem(block, 0)}{place}')
            if pointer.index != 0 or block.heap is None:
                raise ProgramError(f'free: The pointer is not at the start of {describe(block)}{place}')
            block.release()
            del terp.heap[id(block)]
        return FREE

    return {'C.MALLOC': positioned(makeMALLOC), 'C.CALLOC': positioned(makeCALLOC), 'C.FREE': positioned(makeFREE)}


def describeLeaks(terp):
    ''' Describes the memory that a program has not freed. Returns None if there is none. '''
    if not terp.heap:
        return None
    places = {}
    for block in terp.heap.values():
        count, size = places.get(block.heap.place, (0, 0))
        places[block.heap.place] = count + 1, size + block.heap.size
    lines = [f'  {size} bytes in {count} block(s) allocated in {place}' for place, (count, size) in places.items()]
    return '\n'.join(['Note: The program did not free all of its memory:', *lines])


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
                if index != 0 and base.block.members is not None:
                    raise ProgramError(findProblem(base, index) + place)
                index += base.index
                base = base.block
            if type(base) is not Block or not base.alive or not 0 <= index < len(base):
                raise ProgramError(findProblem(base, index) + place)
            value = base[index]
            if value is UNSET:
                what = 'Variable' if base.is_variable else f'Element {index} of' if base.members is None \
                    else f"Member '{base.members[index][0]}' of"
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
                if index != 0 and base.block.members is not None:
                    raise ProgramError(findProblem(base, index) + place)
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
                    if offset != 0 and base.block.members is not None and base.block.alive:
                        raise ProgramError(f"Pointer moves outside member '{base.block.members[base.index][0]}' "
                                           f'of {describe(base.block)}{place}')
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
                if not isinstance(value, Pointer):
                    return
                block = value.block
                cell_type = block.cellType(value.index)
                if cell_type in (type_code, '?'):
                    return
                if cell_type != 'u':
                    raise ProgramError(f'{describe(block)} holds {typeName(cell_type, type_code)}, '
                                       f'not {typeName(type_code, cell_type)}{place}')
                if not block.alive:
                    raise ProgramError(findProblem(block, 0) + place)
                count, rest = divmod(block.heap.size, sizeOf(type_code))
                if rest:
                    raise ProgramError(f'The size of {describe(block)} is {block.heap.size} bytes, which is not '
                                       f'a multiple of {sizeOf(type_code)} for {typeName(type_code, "u")}{place}')
                block.extend(makeValue(f'[{count}]{type_code}', None, 'heap', block.heap.is_zero, terp.structs))
                block.type = type_code
            return cast
        positioned(makeHelper)(terp)
    CAST.immediate = True

    def makeAllocator(is_zero):
        ''' Makes the words that are followed by a type and a name.

        M.ZERO and M.ROOM: ( -- block ), M.BOX: ( variable -- ) moves the value of a variable into a block.
        With the type =, M.BOX replaces the struct in a variable with a copy.
        '''
        def word(terp):
            type_code, name = terp.lexer.nextWord(), terp.lexer.nextWord()
            def allocate(terp):
                is_local = terp.functionDepth > 0
                if type_code == '=':
                    variable = terp.stack.pop()
                    block = variable.val = cloneBlock(variable.val, name)
                else:
                    block = makeValue(type_code, name, 'local' if is_local else 'global', is_zero, terp.structs)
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

    def STRUCT(terp):
        ''' M.STRUCT, followed by a type and its members: defines a struct, as in M.STRUCT {Point:8} x=i,y=i. '''
        type_code, members = terp.lexer.nextWord(), terp.lexer.nextWord()
        terp.structs[type_code] = [tuple(member.split('=', 1)) for member in members.split(',')]
    STRUCT.immediate = True

    def makeCOPY(place):
        ''' M.COPY: ( source target -- target ) copies the members of a struct. '''
        def COPY(terp):
            target, source = terp.stack.pop(), terp.stack.pop()
            problem = findProblem(source, 0) or findProblem(target, 0)
            if problem:
                raise ProgramError(problem + place)
            copyCells(source, target)
            terp.stack.append(target)
        return COPY

    def VALUE(terp):
        ''' M.VALUE: ( struct -- struct ) a copy that outlives the function that returns it. '''
        terp.stack.append(cloneBlock(terp.stack.pop()))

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

    def makeConverter(convert):
        ''' Makes a word that converts a pointer for a struixLang word. The null pointer stays 0. '''
        def makeHelper(place):
            def helper(terp):
                value = terp.stack.pop()
                if isinstance(value, (Block, Pointer)):
                    try:
                        value = convert(value)
                    except ValueError as e:
                        raise ProgramError(f'{e}{place}') from None
                terp.stack.append(value)
            return helper
        return positioned(makeHelper)

    def toList(value):
        ''' M.LIST: turns a pointer into the list that struixLang words expect. '''
        block, index = resolve(value)
        return block if index == 0 else block[index:]

    def toString(value):
        ''' M.TOSTR: turns text into a struixLang string. '''
        return getBytes(value).decode('utf-8', 'replace')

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
        'M.STRUCT':  STRUCT,
        'M.COPY':    positioned(makeCOPY),
        'M.VALUE':   VALUE,
        'M.TEXT':    TEXT,
        'M.DECAY':   DECAY,
        'M.POINTER': POINTER,
        'M.LIST':    makeConverter(toList),
        'M.TOSTR':   makeConverter(toString)
    }
