''' The functions of the C standard library that struixCC programs can call.

The headers in src/include declare them. The word of a function is C. and its name in capitals.
The dot keeps it apart from all C names. The position in the C program follows the word, as in
C.PUTS main.c:3. Each word leaves exactly one value on the stack.
'''

import codecs
import math
import random
import re
import sys
from collections import namedtuple

from .struixMemory import UNSET, positioned, resolve
from .struixTerp import ProgramError


RAND_MAX = 2147483647

Conversion = namedtuple('Conversion', 'text flags width precision length kind')
CONVERSION = re.compile(r'%([-+ #0]*)(\*|\d+)?(?:\.(\*|\d*))?(hh|h|ll|l|L|j|z|t)?(.)', re.DOTALL)
# The kind of argument that each conversion takes
ARGUMENT_KINDS = {**dict.fromkeys('diuxXoc', 'int'), **dict.fromkeys('fFeEgG', 'float'), 's': 'text'}


def parseFormat(text):
    ''' Splits a printf format into strings and Conversions. '''
    parts = []
    position = 0
    while position < len(text):
        start = text.find('%', position)
        if start < 0:
            start = len(text)
        if start > position:
            parts.append(text[position:start])
        if start == len(text):
            break
        match = CONVERSION.match(text, start)
        if not match:
            raise ValueError("Incomplete conversion at the end of the format, use '%%' for a percent sign")
        conversion = Conversion(match.group(), *match.groups())
        position = match.end()
        if conversion.text == '%%':
            parts.append('%')
        elif conversion.kind not in ARGUMENT_KINDS or (conversion.kind == 'o' and '#' in conversion.flags):
            raise ValueError(f"Unsupported conversion '{conversion.text}'")
        else:
            parts.append(conversion)
    return parts


def formatArguments(parts):
    ''' Lists the arguments that a parsed format takes, as pairs of the conversion text and the kind. '''
    arguments = []
    for part in parts:
        if isinstance(part, Conversion):
            arguments += [(part.text, 'int')] * [part.width, part.precision].count('*')
            arguments.append((part.text, ARGUMENT_KINDS[part.kind]))
    return arguments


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


def formatValue(conversion, width, precision, value):
    ''' Formats one argument of printf. Each character of the result stands for one byte. '''
    _, flags, _, _, length, kind = conversion
    expected = ARGUMENT_KINDS[kind]
    if expected != 'text' and not isinstance(value, int if expected == 'int' else float):
        name = 'an integer' if expected == 'int' else 'a floating-point number'
        raise TypeError(f"'{conversion.text}' needs {name}, got {value!r}")
    if width is not None and width < 0:
        flags, width = flags + '-', -width
    if precision is not None and precision < 0:
        precision = None
    if kind == 's':
        value = '(null)' if value == 0 else getBytes(value).decode('latin-1')
    elif kind == 'c':
        value, kind, precision = chr(value & 255), 's', None
    elif kind in 'uxXo':
        flags = flags.replace('+', '').replace(' ', '')
        if value < 0:
            value &= 2 ** (64 if length in ('l', 'll', 'j', 'z', 't') else 32) - 1
    if kind in 'diuxXo':
        value = int(value)
        if precision is not None:
            flags = flags.replace('0', '')
        if value == 0 and precision == 0:  # C prints no digits
            value, kind, precision = '+' if '+' in flags else '', 's', None
        elif value == 0:
            flags = flags.replace('#', '')
    if kind == 's':
        flags = flags.replace('0', '')
    if isinstance(value, float) and not math.isfinite(value):
        flags = flags.replace('0', '')
    width = '' if width is None else width
    precision = '' if precision is None else f'.{precision}'
    return f'%{flags}{width}{precision}{kind}' % value


def formatText(text, args):
    ''' Does the work of printf. Takes and returns bytes. '''
    parts = parseFormat(text.decode('latin-1'))
    count = len(formatArguments(parts))
    if count != len(args):
        raise ValueError(f'The format takes {count} argument(s), got {len(args)}')
    args = iter(args)

    def size(field):
        ''' Reads a width or precision, which can be an argument. '''
        return next(args) if field == '*' else None if field is None else int(field or 0)
    result = ''
    for part in parts:
        if isinstance(part, Conversion):
            width, precision = size(part.width), size(part.precision)
            result += formatValue(part, width, precision, next(args))
        else:
            result += part
    return result.encode('latin-1')


def mathFunction(function):
    ''' Makes a function give NaN or infinity where C does, instead of an error. '''
    def safeFunction(*args):
        try:
            return float(function(*args))
        except ValueError:
            return math.nan
        except OverflowError:
            return math.inf
    return safeFunction


def logarithm(function):
    ''' Makes a logarithm of zero give negative infinity. '''
    return lambda x: -math.inf if x == 0 else function(x)


def power(base, exponent):
    ''' Raises a number to a power, with the infinities of C. '''
    is_odd = exponent % 2 == 1 if math.isfinite(exponent) else False
    try:
        return math.pow(base, exponent)
    except OverflowError:
        return -math.inf if base < 0 and is_odd else math.inf
    except ValueError:
        if base != 0:
            return math.nan
        return math.copysign(math.inf, base) if is_odd else math.inf


def rounding(function):
    ''' Leaves infinities and NaN as they are, and keeps the result a float. '''
    return lambda x: float(function(x)) if math.isfinite(x) else x


MATH_FUNCTIONS = {
    'sqrt': (math.sqrt, 1), 'pow': (power, 2), 'exp': (math.exp, 1),
    'log': (logarithm(math.log), 1), 'log10': (logarithm(math.log10), 1), 'log2': (logarithm(math.log2), 1),
    'sin': (math.sin, 1), 'cos': (math.cos, 1), 'tan': (math.tan, 1),
    'asin': (math.asin, 1), 'acos': (math.acos, 1), 'atan': (math.atan, 1), 'atan2': (math.atan2, 2),
    'fabs': (abs, 1), 'fmod': (math.fmod, 2),
    'floor': (rounding(math.floor), 1), 'ceil': (rounding(math.ceil), 1), 'trunc': (rounding(math.trunc), 1),
    'round': (rounding(lambda x: math.copysign(math.floor(abs(x)) + (abs(x) % 1 >= 0.5), x)), 1)
}


def libraryWords():
    ''' Makes the words of the library, with their own random numbers and input for each interpreter. '''
    generator = random.Random(1)  # Programs that do not call srand get the same numbers each time
    decoder = codecs.getincrementaldecoder('utf-8')('replace')
    pending_input = []

    def write(data):
        ''' Prints bytes. A character of several bytes appears once it is complete. '''
        sys.stdout.write(decoder.decode(data))
    def putchar(char):
        write(bytes([char & 255]))
        return char & 255
    def puts(text):
        write(getBytes(text) + b'\n')
        return 1
    def getchar():
        if not pending_input:
            pending_input.extend(sys.stdin.read(1).encode('utf-8'))
        return pending_input.pop(0) if pending_input else -1
    def exitProgram(status):
        sys.stdout.flush()
        raise SystemExit(status & 255)
    def srand(seed):
        generator.seed(seed)
        return 0
    def copyText(target, source, start):
        ''' Writes a string into an array from the given index. '''
        codes = [*getBytes(source), 0]
        block, index = resolve(target, True)
        if start + len(codes) > len(block) - index:
            raise IndexError(f'The string needs {start + len(codes)} characters, the array has {len(block) - index}')
        block[index + start:index + start + len(codes)] = codes
        return target
    def strcmp(left, right):
        left, right = getBytes(left), getBytes(right)
        return (left > right) - (left < right)

    def printf(text, *args):
        data = formatText(getBytes(text), args)
        write(data)
        return len(data)

    functions = {
        'printf': (printf, None),
        'putchar': (putchar, 1), 'puts': (puts, 1), 'getchar': (getchar, 0),
        'abs': (abs, 1), 'exit': (exitProgram, 1),
        'rand': (lambda: generator.randint(0, RAND_MAX), 0), 'srand': (srand, 1),
        'strlen': (lambda text: len(getBytes(text)), 1), 'strcmp': (strcmp, 2),
        'strcpy': (lambda target, source: copyText(target, source, 0), 2),
        'strcat': (lambda target, source: copyText(target, source, len(getBytes(target))), 2),
        **{name: (mathFunction(function), count) for name, (function, count) in MATH_FUNCTIONS.items()}
    }

    def popArguments(terp, count):
        ''' Pops the arguments of a function, in the order they were pushed. '''
        terp.stack.require(count)
        start = len(terp.stack) - count
        args = terp.stack[start:]
        del terp.stack[start:]
        return args
    def makeWord(name, function, count):
        ''' Makes the word that calls a function. '''
        def makeHelper(place):
            def helper(terp):
                # The number of arguments comes last, if it can vary
                args = popArguments(terp, popArguments(terp, 1)[0] + 1 if count is None else count)
                try:
                    result = function(*args)
                except (IndexError, TypeError, ValueError) as e:
                    raise ProgramError(f'{name}: {e}{place}') from None
                terp.stack.append(result)
            return helper
        return positioned(makeHelper)

    return {f'C.{name.upper()}': makeWord(name, function, count)
            for name, (function, count) in functions.items()}
