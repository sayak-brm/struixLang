import argparse
import functools
import os
import re
import sys
from urllib.parse import quote

from pycparser import c_generator, c_parser, c_ast

from struixCPP import INCLUDE_DIR, WORDS_HEADER, Preprocessor, PreprocessorError
from struixLang.struixCLib import formatArguments, parseFormat, parseScanFormat, scanArguments
from struixLang.struixMemory import TYPE_SIZES
from struixLang.struixPrimitives import AddWords
from struixLang.struixTerp import Terp


class CompilationError(Exception):
    """Exception raised for errors during the compilation process."""
    pass


def normalize_escapes(code):
    """
    Write numeric escapes with three octal digits.

    The parser joins adjacent string constants, so in "\\x41" "B" the first escape
    would otherwise continue into the second constant.

    Parameters:
        code (str): Preprocessed C code.

    Returns:
        str: The C code with fixed-length escapes. Values above 255 are left unchanged.
    """
    def replace(match):
        hexadecimal, octal = match.groups()
        if hexadecimal is None and octal is None:
            return match.group()
        value = int(hexadecimal, 16) if hexadecimal else int(octal, 8)
        return f'\\{value:03o}' if value <= 255 else match.group()
    return re.sub(r'\\(?:x([0-9a-fA-F]+)|([0-7]{1,3})|.)', replace, code, flags=re.DOTALL)


def find_library_functions():
    """Map the C functions that the built-in headers declare to the names of their headers."""
    functions = {}
    for header in sorted(set(os.listdir(INCLUDE_DIR)) - {os.path.basename(WORDS_HEADER)}):
        with open(os.path.join(INCLUDE_DIR, header), encoding='utf-8') as file:
            for name in re.findall(r'^\w[\w *]*?(\w+)\([^()]*\);$', file.read(), flags=re.MULTILINE):
                functions[name] = header
    return functions


LIBRARY_FUNCTIONS = find_library_functions()

@functools.lru_cache(maxsize=None)
def find_words():
    """Return the names of all struixLang words. C functions and variables with these names are renamed."""
    terp = Terp()
    AddWords(terp)
    return RESERVED_WORDS.union(terp.dictionary)


# Words that C code cannot call, as they do not work like functions. Most are used in generated code.
RESERVED_WORDS = frozenset('''
    IMPORT DECLARE DEF END VAR PARAM STORE FETCH DUP DROP SWAP OVER ROT ITEM STORE_ITEM COPY
    IFTRUE IFELSE WHILE DOWHILE FOR BREAKABLE BREAK CONTINUE RETURN
    TRUE FALSE NOT BITNOT CDIV CMOD TOINT TOFLOAT
    TOSTR TOCHARS
    CONST NEXT TIMES RUN IFFALSE MAP FOREACH INCR DECR
'''.split())

BINARY_OPERATORS = {
    '+': '+', '-': '-', '*': '*', '/': 'CDIV', '%': 'CMOD',
    '==': '==', '!=': '!=', '<': '<', '<=': '<=', '>': '>', '>=': '>=',
    '<<': '<<', '>>': '>>', '&': '&', '|': '|', '^': '^',
}
COMPARISONS = frozenset(['==', '!=', '<', '<=', '>', '>='])
INTEGER_OPERATORS = frozenset(['%', '<<', '>>', '&', '|', '^'])
INCREMENTS = {'++': '+', 'p++': '+', '--': '-', 'p--': '-'}
ARITHMETIC_TYPES = ('int', 'float', 'bool')
TYPE_CODES = {'int': 'i', 'float': 'f', 'char': 'c', 'bool': 'b'}  # See struixMemory.py
ARGUMENT_NAMES = {'int': 'an integer', 'float': 'a floating-point number', 'text': 'a string', 'char': 'a character'}

SIMPLE_ESCAPES = {'n': 10, 't': 9, 'r': 13, 'a': 7, 'b': 8, 'f': 12, 'v': 11,
                  '\\': 92, "'": 39, '"': 34, '?': 63}


class NumberType(str):
    """The name of a number type, which also knows its size in bytes. Types that only differ in size are equal."""

    def __new__(cls, name, size):
        number_type = super().__new__(cls, name)
        number_type.size = size
        return number_type


class StructType:
    """A struct. Each definition is a type of its own."""

    def __init__(self, name):
        self.name = name     # The tag, or the name from a typedef, or None
        self.members = None  # Element types by name, None until the struct is defined


class Variable:
    """A C variable: its name in the generated code and its type."""

    def __init__(self, name, var_type, is_static=False):
        self.name = name
        self.type = var_type
        self.element_type = var_type  # The type for pointers to the variable, which can be 'char'
        self.is_boxed = False         # Whether its value is in a memory block, as its address is taken
        self.is_static = is_static  # Only visible in its own file
        self.definition = None      # The declaration that defines a global variable
        self.usage = None           # The first use of the variable
        self.may_be_unset = False   # Whether it is declared without a value


class TypeName:
    """A name from a typedef. Its type can be 'char', like an element type."""

    def __init__(self, element_type):
        self.type = element_type


class Function:
    """
    A C function known from a prototype or a definition.

    param_types is None if the declaration does not specify the parameters.
    """

    def __init__(self, word, return_type, param_types, is_static, declaration):
        self.word = word                # Its name in the generated code, set once all files are known
        self.return_type = return_type
        self.param_types = param_types
        self.is_static = is_static      # Only visible in its own file
        self.is_variadic = False        # Whether more arguments can follow
        self.is_defined = False
        self.is_library = False         # Whether a built-in header declares it
        self.declaration = declaration  # The definition, or else the first prototype

    def is_c_function(self):
        """Tell whether the function follows the conventions of C, unlike a struixLang word."""
        return self.is_defined or self.is_library


class TraceInfo:
    """
    What a tool needs to relate a running program to its C source.

    Variables go by their names in the generated code, which are unique within a function.
    Functions go by these names too. The name '' stands for the top level of all files.

    Attributes:
        steps (list): For each step number, a dict with the file, the line, the kind ('statement',
            'condition', 'update' or 'call'), the C text, the function and the names of
            the variables in scope, outermost first.
        variables (dict): By function and name, a dict with the C name, the type and
            whether the variable is a parameter.
        indexes (dict): By function and array, a list with one entry per dimension: the
            variables that give a position in it, such as j in a[j + 1].
        sources (dict): By function and variable, the variables it is computed from.
        ranges (dict): By function, the pairs (low, high) in comparisons such as low <= high.
    """

    def __init__(self):
        """Start with an empty record."""
        self.steps = []
        self.variables = {'': {}}
        self.indexes = {}
        self.sources = {}
        self.ranges = {}

    def add_index(self, function, array, dimension, names):
        """Record the variables in a subscript of an array."""
        dimensions = self.indexes.setdefault(function, {}).setdefault(array, [])
        while len(dimensions) <= dimension:
            dimensions.append([])
        dimensions[dimension] += [name for name in names if name not in dimensions[dimension]]

    def add_source(self, function, target, names):
        """Record the variables that a value stored in a variable is computed from."""
        known = self.sources.setdefault(function, {}).setdefault(target, [])
        known += [name for name in names if name not in known]

    def add_range(self, function, low, high):
        """Record a comparison of two variables."""
        ranges = self.ranges.setdefault(function, [])
        if (low, high) not in ranges:
            ranges.append((low, high))


class StruixCC(c_ast.NodeVisitor):
    """
    A compiler that translates C code into struixLang using pycparser's AST.

    Visiting an expression node emits code that leaves exactly one value on the
    stack. Statements go through visit_statement, which discards unused values.

    Types are 'int', 'float', 'void', 'bool' (_Bool or a comparison result) or None (unknown),
    and the tuples ('array', element type, size) and ('pointer', element type).
    A struct is the tuple ('struct', StructType).
    The element type can also be 'char', which marks text. Strings are zero-terminated
    arrays of integers. Only struixLang words get and return struixLang strings.

    Number types from declarations are NumberTypes, which know their size.

    The memory of arrays and pointers is described in struixLang/struixMemory.py.
    """

    def __init__(self):
        """Initialize the compiler with necessary data structures."""
        self.reset()

    def reset(self):
        """Clear all state left by a previous compilation."""
        self.output = []               # List to collect generated code
        self.global_output = []        # Code that makes the global variables, before all other code
        self.scopes = [{}]             # Variables and type names by C name, innermost scope last
        self.functions = {}            # Functions declared in the current file, by name
        self.linked_functions = {}     # Functions shared by all files, by name
        self.linked_variables = {}     # Global variables shared by all files, by name
        self.has_several_files = False
        self.struct_types = {}         # Types of the struct nodes in the syntax trees, by node
        self.struct_codes = []         # Pairs of the structs in the generated code and their notation
        self.addressed_names = set()   # Local variables whose address is taken in the current function
        self.addressed_globals = set()  # Global variables whose address is taken in any file
        self.current_function = None   # Name of the current function being compiled
        self.used_names = set(find_words())  # Names that a new function or variable cannot take
        self.words = None              # Prototypes of struixLang words, None if the file cannot call words
        self.local_names = []          # Variables to declare at the start of the function
        self.declared_later = {}       # Last declaration line of each local variable
        self.loop_depth = 0            # Enclosing loops of the current statement
        self.break_depth = 0           # Enclosing loops and switches of the current statement
        self.errors = []               # List of compilation errors
        self.warnings = []             # List of compilation warnings
        self.trace = None              # TraceInfo if the program is compiled for a tool

    def compile(self, code, filename=None, include_paths=(), trace=False, restrict_includes=False):
        """
        Compile the provided C code into struixLang.

        Parameters:
            code (str): The C source code to compile.
            filename (str): The path of the file, for error messages and to find its headers.
            include_paths (iterable): Folders to search for headers.
            trace (bool): Whether to emit '<number> V.STEP' before each statement and condition,
                and collect a TraceInfo in self.trace. The tool has to define the word V.STEP.
            restrict_includes (bool): Whether #include only reads files in include_paths and the
                built-in headers, for programs that are not trusted.

        Returns:
            str: The compiled struixLang code.

        Raises:
            CompilationError: If there are syntax errors or other compilation issues.
        """
        return self.compile_files([(filename, code)], include_paths, trace, restrict_includes)

    def compile_files(self, sources, include_paths=(), trace=False, restrict_includes=False):
        """
        Compile the C files of one program.

        Parameters:
            sources (iterable): A pair of path and C code for each file.
            include_paths (iterable): Folders to search for headers.
            trace (bool): Whether to emit '<number> V.STEP' before each statement and condition,
                and collect a TraceInfo in self.trace. The tool has to define the word V.STEP.
            restrict_includes (bool): Whether #include only reads files in include_paths and the
                built-in headers, for programs that are not trusted.

        Returns:
            str: The compiled struixLang code.

        Raises:
            CompilationError: If there are syntax errors or other compilation issues.
        """
        self.reset()
        if trace:
            self.trace = TraceInfo()
        trees = [self.parse(code, filename or '', include_paths, restrict_includes) for filename, code in sources]
        if not self.errors:
            self.compile_program(trees)
        if self.errors:
            errors = '\n'.join(f"Error: {message}" for message in self.errors)
            raise CompilationError(f"Compilation failed:\n{errors}")
        return '\n'.join(self.output)

    def parse(self, code, filename, include_paths, restrict_includes):
        """
        Preprocess and parse a C file.

        Returns:
            tuple or None: The syntax tree and whether the file can call struixLang words, or None after an error.
        """
        def report(handler):
            return lambda message, file, line: handler(message + self.position(file, line))
        try:
            preprocessor = Preprocessor(include_paths, report(self.error), report(self.warning),
                                        restrict_includes)
            tree = c_parser.CParser().parse(normalize_escapes(preprocessor.process(code, filename)), filename)
            return tree, preprocessor.allows_words
        except PreprocessorError:
            pass  # Already reported
        except c_parser.ParseError as e:
            self.error(f"Syntax error: {e}")
        return None

    # Output and diagnostics

    def emit(self, code):
        """
        Append a line of code to the output.

        Parameters:
            code (str): The code line to emit.
        """
        self.output.append(code)

    def block(self, generate, *args):
        """
        Collect the code emitted by a method as a struixLang block.

        Parameters:
            generate (callable): The method that emits the code.
            *args: Arguments for the method.

        Returns:
            str: The block, enclosed in brackets.
        """
        outer_output, self.output = self.output, []
        try:
            generate(*args)
            return f"[ {' '.join(self.output)} ]"
        finally:
            self.output = outer_output

    @staticmethod
    def position(file, line):
        """Return the description of a source position for a message."""
        return f" ({file}, line {line})" if file else f" (line {line})"

    def locate(self, message, node):
        """Add the position of a node to a message, if it is known."""
        return message + self.position(node.coord.file, node.coord.line) if node and node.coord else message

    def error(self, message, node=None):
        """
        Record a compilation error and print it to stderr. An error in a header that
        several files include is reported once.

        Parameters:
            message (str): The error message.
            node (c_ast.Node): The node that caused the error, if known.
        """
        message = self.locate(message, node)
        if message not in self.errors:
            self.errors.append(message)
            print(f"Error: {message}", file=sys.stderr)

    def warning(self, message, node=None):
        """
        Record a compilation warning and print it to stderr.

        Parameters:
            message (str): The warning message.
            node (c_ast.Node): The node that caused the warning, if known.
        """
        message = self.locate(message, node)
        if message not in self.warnings:
            self.warnings.append(message)
            print(f"Warning: {message}", file=sys.stderr)

    def generic_visit(self, node):
        """Reject AST nodes that have no visit method."""
        self.error(f"Unsupported node type '{type(node).__name__}'", node)

    # Information for tools that follow the running program

    def traced_function(self):
        """Return the name of the current function in the generated code, or '' at the top level."""
        return self.functions[self.current_function].word if self.current_function else ''

    def emit_step(self, node, kind='statement', text=None):
        """
        Emit a step marker, if the program is compiled for a tool.

        Parameters:
            node (c_ast.Node): The statement or expression that runs next.
            kind (str): The kind of the step.
            text (str): The C text to show, by default that of the node.
        """
        if self.trace is None or not node.coord:
            return
        function = self.traced_function()
        known = {**self.trace.variables[''], **self.trace.variables.get(function, {})}
        self.trace.steps.append({
            'file': node.coord.file,
            'line': node.coord.line,
            'kind': kind,
            'text': c_generator.CGenerator().visit(node) if text is None else text,
            'function': function,
            'variables': [variable.name for scope in self.scopes for variable in scope.values()
                          if isinstance(variable, Variable) and variable.name in known]
        })
        self.emit(f'{len(self.trace.steps) - 1} V.STEP')

    def compile_condition(self, node):
        """Compile the condition of a loop."""
        self.emit_step(node, 'condition')
        self.check_test(node)
        self.visit(node)

    def compile_update(self, node):
        """Compile the last part of the header of a for loop."""
        self.emit_step(node, 'update')
        self.compile_statement(node)

    def number_names(self, node, is_position=False):
        """
        List the generated names of the numeric variables that an expression uses directly.

        Parameters:
            node (c_ast.Node): The expression.
            is_position (bool): Whether to leave out variables that only shift or scale a position.
        """
        if isinstance(node, c_ast.ID):
            variable = self.lookup_variable(node.name)
            return [variable.name] if variable and not self.is_reference(variable.type) else []
        if isinstance(node, c_ast.Cast) or isinstance(node, c_ast.UnaryOp) and node.op != 'sizeof':
            return self.number_names(node.expr, is_position)
        if isinstance(node, c_ast.BinaryOp):
            left = self.number_names(node.left, is_position)
            if is_position and node.op != '+':
                return left if node.op in ('-', '/', '%') else []
            return left + self.number_names(node.right, is_position)
        return []

    def note_subscript(self, node):
        """Record which variables select the element of an array reference."""
        if self.trace is None:
            return
        base, dimension = node.name, 0
        while isinstance(base, c_ast.ArrayRef):
            base, dimension = base.name, dimension + 1
        variable = self.lookup_variable(base.name) if isinstance(base, c_ast.ID) else None
        if variable:
            self.trace.add_index(self.traced_function(), variable.name, dimension,
                                 self.number_names(node.subscript, True))

    def note_source(self, target, value):
        """Record which variables the new value of a variable is computed from."""
        if self.trace is not None:
            self.trace.add_source(self.traced_function(), target, self.number_names(value))

    # Names and types

    def lookup(self, name):
        """Return the innermost variable or type name with the given C name, or None."""
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def lookup_variable(self, name):
        """Return the variable that a C name refers to, or None."""
        found = self.lookup(name)
        return found if isinstance(found, Variable) else None

    def new_name(self, name, is_static=False):
        """
        Return a name for generated code. '$' keeps renamed variables apart from C names.

        Static names always change if there are several files, since another file
        can use the same name for something else.
        """
        unique_name, count = name, 1
        while unique_name in self.used_names or (count == 1 and is_static and self.has_several_files):
            count += 1
            unique_name = f'{name}${count}'
        self.used_names.add(unique_name)
        return unique_name

    def declare_variable(self, name, var_type, is_static=False, type_node=None):
        """
        Add a variable to the current scope and emit or schedule its declaration.

        Parameters:
            name (str): The C name of the variable.
            var_type (str or tuple): The type of the variable.
            is_static (bool): Whether it is a static variable of the file.
            type_node (c_ast.Node): The declared type, None for a variable of the compiler.

        Returns:
            Variable: The new variable.
        """
        variable = Variable(self.new_name(name, is_static), var_type, is_static)
        self.scopes[-1][name] = variable
        addressed_names = self.addressed_globals if self.current_function is None else self.addressed_names
        variable.is_boxed = name in addressed_names and not self.is_array(var_type)
        if type_node is not None and not self.is_reference(var_type):
            variable.element_type = self.element_type(type_node)
        if self.current_function is None:
            # The address can be used before the definition, which can be in another file
            self.global_output.append(f'VAR {variable.name}')
            if variable.is_boxed:
                type_code = self.type_code(variable.element_type, type_node)
                self.global_output.append(f'{variable.name} M.ZERO &{type_code} {name} STORE')
        else:
            # Declared at the start of the function: struixLang blocks have their own
            # scopes, which do not match C scopes (e.g. between the cases of a switch)
            self.local_names.append(variable.name)
        if self.trace is not None and name not in ('switch', 'case'):  # Helpers of visit_Switch
            self.trace.variables.setdefault(self.traced_function(), {})[variable.name] = {
                'name': name, 'type': var_type, 'parameter': False}
        return variable

    def get_type(self, type_node):
        """
        Determine the type described by a type node.

        Parameters:
            type_node (c_ast.Node): The type node to evaluate.

        Returns:
            str or tuple: The type.
        """
        element_type = self.element_type(type_node)
        return 'int' if element_type == 'char' else element_type

    def element_type(self, type_node):
        """Determine the element type of an array or pointer, keeping 'char' apart from 'int'."""
        if isinstance(type_node, (c_ast.TypeDecl, c_ast.Typename)):
            return self.element_type(type_node.type)
        if isinstance(type_node, c_ast.IdentifierType):
            names = type_node.names
            type_name = self.lookup(names[0]) if len(names) == 1 else None
            if isinstance(type_name, TypeName):
                return type_name.type
            if 'float' in names or 'double' in names:
                return NumberType('float', 4 if 'float' in names else 16 if 'long' in names else 8)
            if 'char' in names:
                return NumberType('char', 1)
            if names[0] in ('void', '_Bool'):
                return 'void' if names[0] == 'void' else NumberType('bool', 1)
            return NumberType('int', 2 if 'short' in names else 8 if 'long' in names else 4)
        if isinstance(type_node, c_ast.PtrDecl):
            return ('pointer', self.element_type(type_node.type))
        if isinstance(type_node, c_ast.ArrayDecl):
            size = None if type_node.dim is None else self.evaluate_constant(type_node.dim)
            return ('array', self.element_type(type_node.type), size)
        if isinstance(type_node, c_ast.Struct):
            if type_node not in self.struct_types:
                self.struct_types[type_node] = self.find_struct(type_node)
            return ('struct', self.struct_types[type_node])
        self.error(f"Unsupported node type '{type(type_node).__name__}'", type_node)
        return None

    def find_struct(self, node):
        """
        Find or define the struct that a node refers to.

        Parameters:
            node (c_ast.Struct): The node, which has declarations if it defines the struct.

        Returns:
            StructType: The struct.
        """
        key = ('struct', node.name)  # Tags are apart from other names
        if node.decls is None:
            struct = self.lookup(key)
            if struct is None:
                struct = self.scopes[-1][key] = StructType(node.name)
            return struct
        struct = self.scopes[-1].get(key) if node.name else None
        if struct is None:
            struct = StructType(node.name)
        elif struct.members is not None:
            self.error(f"'struct {node.name}' is already defined", node)
        if node.name:
            self.scopes[-1][key] = struct
        members = {}
        for decl in node.decls:
            if not isinstance(decl, c_ast.Decl) or decl.name is None or decl.bitsize:
                self.error("Only members with a name and a normal type are supported in a struct", decl)
                continue
            if decl.name in members:
                self.error(f"Member '{decl.name}' is already declared", decl)
            if isinstance(decl.type, c_ast.FuncDecl):
                self.error(f"Member '{decl.name}' cannot be a function", decl)
                continue
            members[decl.name] = self.element_type(decl.type)
            error_count = len(self.errors)
            if members[decl.name] is not None:
                self.size_of(members[decl.name], decl)  # Reports types without a size, such as the struct itself
            if len(self.errors) > error_count:
                members[decl.name] = None
        if not members:
            self.error("A struct needs at least one member", node)
        struct.members = members
        return struct

    def local_type(self, value_type):
        """
        Return a type of a shared function or variable with the structs of the current file.

        A struct can be defined in one file, and only declared in another one.
        """
        if not isinstance(value_type, tuple):
            return value_type
        if not self.is_struct(value_type):
            return (value_type[0], self.local_type(value_type[1]), *value_type[2:])
        struct = self.scopes[0].get(('struct', value_type[1].name))
        if struct is None or struct.members is None or not self.is_same_type(value_type, ('struct', struct)):
            return value_type
        return ('struct', struct)

    def struct_type_of(self, node):
        """Return the type of the struct in s.x or p->x. It is another type if the program is wrong."""
        base_type = self.type_of(node.name)
        if node.type == '->' and self.is_reference(base_type):
            return base_type[1]
        return base_type if node.type == '.' or base_type is None else 'int'

    def member_type(self, node):
        """
        Determine the type of a member.

        Parameters:
            node (c_ast.StructRef): The access to the member.

        Returns:
            str, tuple or None: The element type, or None if there is no such member.
        """
        struct_type = self.struct_type_of(node)
        if not self.is_struct(struct_type):
            return None
        return (struct_type[1].members or {}).get(node.field.name)

    def parameter_type(self, type_node):
        """Determine the type of a parameter. Array parameters are pointers to their first element."""
        if isinstance(type_node, c_ast.ArrayDecl):
            return ('pointer', self.element_type(type_node.type))  # The size has no meaning
        param_type = self.get_type(type_node)
        if self.is_reference(param_type) and param_type[0] == 'array':  # From a typedef
            return ('pointer', param_type[1])
        return param_type

    def is_same_type(self, left, right, compared=frozenset()):
        """
        Tell whether two declared types agree. Unknown types and array sizes agree with all others.

        Structs from different files agree if they have the same name and members.

        Parameters:
            left (str, tuple or None): A type.
            right (str, tuple or None): The other type.
            compared (frozenset): The pairs of structs that are being compared, which can refer to themselves.
        """
        if left is None or right is None:
            return True
        if self.is_struct(left) and self.is_struct(right):
            left, right = left[1], right[1]
            if left is right or (left, right) in compared:
                return True
            if left.name != right.name or left.name is None:
                return False
            if left.members is None or right.members is None:
                return True
            compared = compared | {(left, right)}
            return list(left.members) == list(right.members) and all(
                self.is_same_type(left.members[name], right.members[name], compared) for name in left.members)
        if not (self.is_reference(left) and self.is_reference(right)):
            return left == right
        return left[0] == right[0] and self.is_same_type(left[1], right[1], compared) \
            and (left[0] == 'pointer' or None in (left[2], right[2]) or left[2] == right[2])

    def is_same_pointee(self, left, right):
        """Tell whether pointers to two types can be used for each other. Numbers need the same size, too."""
        if not self.is_same_type(left, right):
            return False
        while self.is_reference(left) and self.is_reference(right):
            left, right = left[1], right[1]
        return isinstance(left, tuple) or None in (left, right) or 'void' in (left, right) \
            or self.size_of(left) == self.size_of(right)

    @staticmethod
    def is_reference(value_type):
        """Tell whether a type is an array or a pointer."""
        return isinstance(value_type, tuple) and value_type[0] != 'struct'

    @staticmethod
    def is_struct(value_type):
        """Tell whether a type is a struct."""
        return isinstance(value_type, tuple) and value_type[0] == 'struct'

    @classmethod
    def is_array(cls, value_type):
        """Tell whether a type is an array."""
        return cls.is_reference(value_type) and value_type[0] == 'array'

    def type_name(self, value_type):
        """Return the C name of a type for messages."""
        if self.is_struct(value_type):
            return f'struct {value_type[1].name}' if value_type[1].name else 'struct'
        if not self.is_reference(value_type):
            names = {('int', 2): 'short', ('int', 8): 'long', ('float', 8): 'double', ('float', 16): 'long double'}
            return {'bool': '_Bool', None: 'unknown'}.get(value_type) or \
                names.get((value_type, self.size_of(value_type)), value_type)
        if value_type[0] == 'pointer':
            if self.is_array(value_type[1]):
                return self.type_name(value_type[1]).replace('[', '(*)[', 1)
            return self.type_name(value_type[1]) + ('*' if self.is_reference(value_type[1]) else ' *')
        sizes = ''
        while self.is_array(value_type):
            sizes += f"[{'' if value_type[2] is None else value_type[2]}]"
            value_type = value_type[1]
        return f'{self.type_name(value_type)} {sizes}'

    @staticmethod
    def is_text(value_type):
        """Tell whether a type is an array of or a pointer to char."""
        return isinstance(value_type, tuple) and value_type[1] == 'char'

    def is_null(self, node):
        """Tell whether a node is the constant 0, optionally cast to a pointer."""
        if isinstance(node, c_ast.Cast):
            return self.is_reference(self.get_type(node.to_type)) and self.is_null(node.expr)
        return isinstance(node, c_ast.Constant) and self.type_of(node) == 'int' \
            and self.constant_value(node) == 0

    def type_of(self, node):
        """
        Determine the type of an expression without compiling it.

        Parameters:
            node (c_ast.Node): The expression node.

        Returns:
            str, tuple or None: The type, or None if it is unknown.
        """
        if isinstance(node, c_ast.Constant):
            if node.type == 'string':
                return ('pointer', 'char')
            return 'float' if 'float' in node.type or 'double' in node.type else 'int'
        if isinstance(node, c_ast.ID):
            variable = self.lookup_variable(node.name)
            return self.local_type(variable.type) if variable else None
        if isinstance(node, (c_ast.ArrayRef, c_ast.StructRef)) or self.is_dereference(node):
            element_type = self.element_type_of(node)
            return 'int' if element_type == 'char' else element_type
        if isinstance(node, c_ast.FuncCall):
            function = self.find_function(getattr(node.name, 'name', None))
            return self.local_type(function.return_type) if function else None
        if isinstance(node, c_ast.Assignment):
            return self.type_of(node.lvalue)
        if isinstance(node, c_ast.Cast):
            return self.get_type(node.to_type)
        if isinstance(node, c_ast.ExprList):
            return self.type_of(node.exprs[-1])
        if isinstance(node, c_ast.UnaryOp):
            if node.op == '!':
                return 'bool'
            if node.op == 'sizeof':
                return NumberType('int', 8)
            if node.op == '&':
                return ('pointer', self.element_type_of(node.expr))
            operand_type = self.type_of(node.expr)
            return 'int' if operand_type == 'bool' else operand_type
        if isinstance(node, c_ast.BinaryOp):
            if node.op in COMPARISONS or node.op in ('&&', '||'):
                return 'bool'
            if node.op in INTEGER_OPERATORS:
                return 'int'
            left_type, right_type = self.type_of(node.left), self.type_of(node.right)
            if node.op == '-' and self.is_reference(left_type) and self.is_reference(right_type):
                return 'int'
            return self.common_type(left_type, right_type)
        if isinstance(node, c_ast.TernaryOp):
            return self.common_type(self.type_of(node.iftrue), self.type_of(node.iffalse))
        return None

    @staticmethod
    def is_dereference(node):
        """Tell whether a node is the value that a pointer refers to."""
        return isinstance(node, c_ast.UnaryOp) and node.op == '*'

    def element_type_of(self, node):
        """Determine the type of a variable or element, keeping 'char' apart from 'int'."""
        if isinstance(node, c_ast.ID):
            variable = self.lookup_variable(node.name)
            if variable and not self.is_reference(variable.type):
                return self.local_type(variable.element_type)
        elif isinstance(node, c_ast.StructRef):
            return self.member_type(node)
        elif isinstance(node, c_ast.ArrayRef) or self.is_dereference(node):
            pointer_type = self.type_of(node.name if isinstance(node, c_ast.ArrayRef) else node.expr)
            return pointer_type[1] if self.is_reference(pointer_type) else None
        return self.type_of(node)

    def common_type(self, left, right):
        """Return the type that C converts two operands to, or None if it is unknown."""
        if self.is_struct(left) or self.is_struct(right):
            return left
        for operand_type in (left, right):
            if self.is_reference(operand_type):
                return ('pointer', operand_type[1])
        if left == right == 'void':
            return 'void'
        if 'float' in (left, right):
            return NumberType('float', max(self.size_of(side) for side in (left, right) if side == 'float'))
        if None in (left, right):
            return None
        return NumberType('int', max(4, self.size_of(left), self.size_of(right)))

    def size_of(self, value_type, node=None):
        """
        Return the size of a type in bytes, as in common 64-bit systems.

        Parameters:
            value_type (str or tuple): The type.
            node (c_ast.Node): The node to report if the type has no size.
        """
        if self.is_array(value_type) and value_type[2] is not None:
            return value_type[2] * self.size_of(value_type[1], node)
        if self.is_reference(value_type) and value_type[0] == 'pointer':
            return 8
        if self.is_struct(value_type) and value_type[1].members is not None:
            size = 0
            for member_type in value_type[1].members.values():
                alignment = self.alignment_of(member_type)
                size = -(-size // alignment) * alignment + self.size_of(member_type, node)
            alignment = self.alignment_of(value_type)
            return -(-size // alignment) * alignment
        if isinstance(value_type, tuple) or value_type in ('void', None):
            if node is not None:
                self.error(f"The type '{self.type_name(value_type)}' has no size", node)
            return 1
        return getattr(value_type, 'size', {'float': 8, 'char': 1}.get(value_type, 4))

    def alignment_of(self, value_type):
        """Return the number of bytes that the address of a type is a multiple of."""
        if self.is_array(value_type):
            return self.alignment_of(value_type[1])
        if self.is_struct(value_type):
            return max(map(self.alignment_of, value_type[1].members.values()), default=1) if value_type[1].members else 1
        return self.size_of(value_type)

    def evaluate_sizeof(self, node):
        """Return the value of a sizeof expression. Its operand is not evaluated."""
        operand = node.expr
        if isinstance(operand, c_ast.Typename):
            return self.size_of(self.element_type(operand), node)
        if self.is_string(operand):
            return len(self.string_values(operand))
        if isinstance(operand, c_ast.ID):
            self.variable_name(operand)  # Reports an unknown name
        return self.size_of(self.element_type_of(operand), node)

    def convert(self, from_type, to_type, node):
        """
        Emit the conversion of the value on top of the stack, if one is needed.

        Parameters:
            from_type (str, tuple or None): The type of the value.
            to_type (str, tuple or None): The required type.
            node (c_ast.Node): The expression that yields the value.
        """
        if to_type is None or to_type == 'void':
            return
        if from_type is None:
            if self.is_struct(to_type):
                self.error("A struixLang word cannot give a struct", node)
            elif self.is_reference(to_type):
                self.emit('M.POINTER')  # The value comes from a struixLang word
            elif to_type == 'bool':
                self.emit('NOT NOT')
        elif from_type == 'void':
            self.error("Value of a void expression used", node)
        elif self.is_struct(from_type) or self.is_struct(to_type):
            if not (self.is_struct(from_type) and self.is_struct(to_type) and self.is_same_type(from_type, to_type)):
                self.error(f"Conversion from '{self.type_name(from_type)}' to '{self.type_name(to_type)}' "
                           "is not supported", node)
        elif to_type == 'bool':
            if from_type != 'bool':
                self.emit('NOT NOT')
        elif self.is_reference(from_type) != self.is_reference(to_type) and not self.is_null(node):
            self.error("Conversion between pointers and numbers is not supported", node)
        elif self.is_reference(from_type) and self.is_reference(to_type):
            if self.is_array(from_type):
                self.emit('M.DECAY')
            if 'void' == from_type[1] != to_type[1]:
                is_incomplete = self.is_struct(to_type[1]) and to_type[1][1].members is None
                if not self.is_null(node) and not is_incomplete:
                    self.emit(f'M.CAST {self.type_code(to_type[1], node)} {self.place(node)}')
            elif to_type[1] != 'void' and not self.is_same_pointee(from_type[1], to_type[1]):
                self.error(f"Conversion from '{self.type_name(('pointer', from_type[1]))}' to "
                           f"'{self.type_name(to_type)}' is not supported", node)
        elif to_type == 'int' and from_type != 'int':
            self.emit('TOINT')
        elif to_type == 'float' and from_type != 'float':
            self.emit('TOFLOAT')

    def visit_converted(self, node, to_type):
        """Compile an expression and convert its value to the given type."""
        self.visit(node)
        self.convert(self.type_of(node), to_type, node)

    def evaluate_constant(self, node):
        """
        Evaluate an integer constant expression at compile time.

        Parameters:
            node (c_ast.Node): The node to evaluate.

        Returns:
            int: The value, or 0 after an error.
        """
        if isinstance(node, c_ast.Constant) and self.type_of(node) == 'int':
            return self.constant_value(node)
        if isinstance(node, c_ast.UnaryOp) and node.op == 'sizeof':
            return self.evaluate_sizeof(node)
        if isinstance(node, c_ast.UnaryOp) and node.op in ('-', '+', '~'):
            value = self.evaluate_constant(node.expr)
            return {'-': -value, '+': value, '~': ~value}[node.op]
        if isinstance(node, c_ast.BinaryOp) and node.op in ('+', '-', '*', '/', '%'):
            left, right = self.evaluate_constant(node.left), self.evaluate_constant(node.right)
            if node.op in ('/', '%'):
                if right == 0:
                    self.error("Division by zero", node)
                    return 0
                quotient = abs(left) // abs(right) * (1 if (left < 0) == (right < 0) else -1)
                return quotient if node.op == '/' else left - right * quotient
            return {'+': left + right, '-': left - right, '*': left * right}[node.op]
        self.error("Array sizes and case values must be constant integers", node)
        return 0

    # Declarations and functions

    def compile_program(self, trees):
        """
        Compile the syntax trees of all files, processing their top-level declarations.

        Parameters:
            trees (list): For each file, its root node and whether it can call struixLang words.
        """
        self.emit("IMPORT struixCC")
        self.has_several_files = len(trees) > 1
        self.addressed_globals = set().union(*(self.find_addressed(tree) for tree, _ in trees))
        files = []
        for tree, allows_words in trees:
            self.functions, self.scopes, self.words = {}, [{}], {} if allows_words else None
            files.append((tree, self.functions, self.scopes, self.words))
            for ext in tree.ext:
                if isinstance(ext, c_ast.FuncDef):
                    self.register_function(ext.decl, True)
                elif isinstance(ext, c_ast.Decl) and isinstance(ext.type, c_ast.FuncDecl):
                    self.register_function(ext, False)
                elif isinstance(ext, c_ast.Typedef):
                    self.visit(ext)
                elif isinstance(ext, c_ast.Decl):
                    self.element_type(ext.type)  # Defines the structs that later functions use
        self.name_functions([function for _, functions, _, _ in files for function in functions.values()])
        start = len(self.output)
        for tree, self.functions, self.scopes, self.words in files:
            for ext in tree.ext:
                if not isinstance(ext, c_ast.Typedef):
                    self.visit(ext)
        self.output[start:start] = self.global_output
        for name, variable in self.linked_variables.items():
            if variable.usage and not variable.definition:
                self.error(f"Variable '{name}' is declared extern, but no file defines it", variable.usage)

    def find_function(self, name):
        """Return the function or prototyped word that a name refers to in the current file, or None."""
        return self.functions.get(name) or (self.words or {}).get(name)

    def name_functions(self, functions):
        """
        Choose the names of all functions in the generated code, and declare the defined ones.

        Parameters:
            functions (list): The functions of all files. Shared functions can occur several times.
        """
        functions = list(dict.fromkeys(functions))
        for function in functions:
            if not function.is_defined:
                self.used_names.add(function.word)  # A struixLang word, which nothing may hide
        for function in sorted(functions, key=lambda function: function.is_static):
            if function.is_defined:
                function.word = self.new_name(function.word, function.is_static)
        # Declaring the functions first allows recursion and calls in any order
        for function in functions:
            if function.is_defined:
                self.emit(f'DECLARE {function.word}')

    def visit_Typedef(self, node):
        """
        Visit a typedef, which gives a name to a type.

        Parameters:
            node (c_ast.Typedef): The typedef node.
        """
        element_type = self.element_type(node.type)
        if self.is_struct(element_type) and element_type[1].name is None:
            element_type[1].name = node.name
        known = self.scopes[-1].get(node.name)
        if isinstance(known, TypeName) and not self.is_same_type(known.type, element_type):
            self.error(f"Type '{node.name}' is already defined differently", node)
        self.scopes[-1][node.name] = TypeName(element_type)

    def register_function(self, decl, is_defined):
        """
        Record the signature of a function.

        Parameters:
            decl (c_ast.Decl): The declaration of the function.
            is_defined (bool): Whether the declaration belongs to a definition.
        """
        name = decl.name
        params = decl.type.args.params if decl.type.args else []
        is_variadic = bool(params) and isinstance(params[-1], c_ast.EllipsisParam)
        if is_variadic and not is_defined:
            params = params[:-1]
        if any(not isinstance(param, (c_ast.Decl, c_ast.Typename)) for param in params):
            self.error(f"Unsupported parameters of function '{name}'", decl)
            return
        param_types = [self.parameter_type(param.type) for param in params]
        if param_types == ['void']:
            param_types = []
        if decl.type.args is None and not is_defined:
            param_types = None
        return_type = self.get_type(decl.type.type)

        # The preprocessor writes the names of built-in headers in angle brackets
        file = decl.coord.file or '' if decl.coord else ''
        if file == f'<{os.path.basename(WORDS_HEADER)}>':
            # Kept apart, so that the program can use the name for something else
            if self.words is not None:
                self.words[name] = Function(name, return_type, param_types, False, decl)
            return
        is_static = 'static' in decl.storage
        function = self.functions.get(name)
        if function and is_static and not function.is_static:
            self.error(f"Static declaration of function '{name}' follows a declaration without 'static'", decl)
        if function is None and not is_static:
            function = self.linked_functions.get(name)
        if function is None:
            function = Function(name, return_type, param_types, is_static, decl)
            function.is_variadic = is_variadic
        elif is_defined and function.is_defined:
            self.error(self.locate(f"Function '{name}' is already defined", function.declaration), decl)
        elif not self.is_same_signature(function, return_type, param_types, is_variadic):
            self.error(self.locate(f"Declaration of function '{name}' does not match the other one",
                                   function.declaration), decl)
        if function.param_types is None:
            function.param_types = param_types
        if is_defined:
            function.is_defined = True
            function.declaration = decl
        elif file.startswith('<'):
            function.is_library = True
        self.functions[name] = function
        if not function.is_static:
            self.linked_functions[name] = function

    def is_same_signature(self, function, return_type, param_types, is_variadic):
        """Tell whether a declaration agrees with what is known about a function."""
        if not self.is_same_type(function.return_type, return_type):
            return False
        if None in (function.param_types, param_types):
            return True
        return function.is_variadic == is_variadic and len(function.param_types) == len(param_types) \
            and all(map(self.is_same_type, function.param_types, param_types))

    def visit_FuncDef(self, node):
        """
        Visit a function definition node and compile it.

        Parameters:
            node (c_ast.FuncDef): The function definition node.
        """
        func_name = node.decl.name
        function = self.functions.get(func_name)
        if function is None:
            return  # Its declaration was rejected
        if node.param_decls:
            self.error(f"Old-style parameters of function '{func_name}' are not supported", node)

        outer_names = self.used_names.copy()
        self.current_function = func_name
        self.local_names = []
        self.declared_later = self.find_declarations(node.body)
        self.addressed_names = self.find_addressed(node.body)
        self.scopes.append({})

        parameters, boxes = [], []
        if function.param_types:
            for param, param_type in zip(node.decl.type.args.params, map(self.local_type, function.param_types)):
                if not param.name:
                    self.error(f"Missing parameter name in function '{func_name}'", node)
                    continue
                if param.name in self.scopes[-1]:
                    self.error(f"Parameter '{param.name}' is already declared", node)
                variable = self.declare_variable(param.name, param_type, type_node=param.type)
                parameters.append(variable.name)
                if self.is_struct(param_type):
                    boxes.append(f'{variable.name} M.BOX = {param.name}')  # The call gets a copy of its own
                if variable.is_boxed:
                    boxes.append(f'{variable.name} M.BOX &{self.type_code(variable.element_type, param)} {param.name}')
                if self.trace is not None:
                    self.trace.variables[function.word][parameters[-1]]['parameter'] = True

        # The parameters share the scope of the function body
        outer_output, self.output = self.output, []
        self.emit_step(node, 'call', func_name)
        for stmt in node.body.block_items or []:
            self.visit_statement(stmt)
        body, self.output = self.output, outer_output

        self.emit(f'DEF {function.word}')
        for name in self.local_names:
            self.emit(f'VAR {name}')
        for name in reversed(parameters):
            self.emit(f'{name} PARAM')
        self.output += boxes
        self.output += body
        if not (node.body.block_items and isinstance(node.body.block_items[-1], c_ast.Return)):
            self.emit('0 RETURN')  # Reached at the end of void functions and main
        self.emit('END')

        self.scopes.pop()
        self.current_function = None
        self.used_names = outer_names

    def find_addressed(self, node):
        """Return the names of the variables inside a node whose address is taken."""
        names = set()
        for _, child in node.children():
            if isinstance(child, c_ast.UnaryOp) and child.op == '&' and isinstance(child.expr, c_ast.ID):
                names.add(child.expr.name)
            names |= self.find_addressed(child)
        return names

    def find_declarations(self, node):
        """Map the names of all variables declared inside a node to their last line."""
        lines = {}
        for _, child in node.children():
            if isinstance(child, c_ast.Decl) and child.name and child.coord:
                lines[child.name] = child.coord.line
            if isinstance(child, c_ast.Struct):
                continue  # Its members are not variables
            for name, line in self.find_declarations(child).items():
                lines[name] = max(line, lines.get(name, 0))
        return lines

    def visit_Decl(self, node):
        """
        Visit a variable declaration node and compile it.

        Parameters:
            node (c_ast.Decl): The declaration node.
        """
        if isinstance(node.type, c_ast.FuncDecl):
            if self.current_function is not None:
                self.error("Function declarations inside functions are not supported", node)
            return
        if isinstance(node.type, c_ast.Struct) and node.type.decls is None and node.type.name:
            # 'struct Node;' declares a new struct, even if an outer scope has one with this name
            self.scopes[-1].setdefault(('struct', node.type.name), StructType(node.type.name))
        var_type = self.get_type(node.type)
        if var_type is None or node.name is None:  # A struct can be defined without a variable
            return
        name = node.name
        if var_type == 'void':
            self.error(f"Variable '{name}' has type void", node)
        known = None
        if self.current_function is None:
            known = self.find_global(node, var_type)
            if 'extern' in node.storage and not node.init:
                if known is None:
                    self.linked_variables[name] = self.declare_variable(name, var_type, type_node=node.type)
                return
        else:
            if 'extern' in node.storage or 'static' in node.storage:
                self.error(f"Storage class of variable '{name}' is not supported", node)
            if name in self.scopes[-1]:
                self.error(f"Variable '{name}' is already declared in this scope", node)

        if var_type[0] == 'array':
            if var_type[2] is None and self.is_string(node.init) and var_type[1] == 'char':
                var_type = ('array', 'char', len(self.string_values(node.init)))
            elif var_type[2] is None and isinstance(node.init, c_ast.InitList):
                var_type = ('array', var_type[1], len(node.init.exprs))
            type_code = self.type_code(var_type, node)
            variable = self.define_variable(node, var_type, known)
            if self.current_function is None:
                self.global_output.append(f'{variable.name} M.ZERO {type_code} {name} STORE')
            else:
                self.emit(f"{variable.name} {'M.ZERO' if node.init else 'M.ROOM'} {type_code} {name} STORE")
            if node.init:
                self.initialize_array(var_type, node.init, lambda: self.emit(f'{variable.name} FETCH'))
            return

        variable = self.define_variable(node, var_type, known)
        if self.is_struct(var_type):
            self.define_struct_variable(node, variable)
            return
        if variable.is_boxed and self.current_function is not None:
            type_code = self.type_code(variable.element_type, node)
            self.emit(f'{variable.name} M.ROOM &{type_code} {name} STORE')
        if isinstance(node.init, c_ast.InitList):
            self.error(f"Unsupported initializer for variable '{name}'", node)
        elif node.init:
            self.visit_converted(node.init, var_type)
            self.emit(f'{variable.name} FETCH 0 M.PUT {self.place(node)}' if variable.is_boxed
                      else f'{variable.name} SWAP STORE')
            self.note_source(variable.name, node.init)
        elif variable.is_boxed:
            pass  # The block is zero or not set
        elif self.current_function is None:
            self.emit(f"{'0.0' if var_type == 'float' else '0'} {variable.name} SWAP STORE")
        else:
            variable.may_be_unset = True
            self.emit(f'{variable.name} M.UNSET')

    def define_struct_variable(self, node, variable):
        """
        Emit code that makes a struct and stores its first value.

        Parameters:
            node (c_ast.Decl): The declaration.
            variable (Variable): The new variable.
        """
        is_global = self.current_function is None
        if not (is_global and variable.is_boxed):
            type_code = self.type_code(variable.type, node)
            word = 'M.ZERO' if is_global or isinstance(node.init, c_ast.InitList) else 'M.ROOM'
            output = self.global_output if is_global else self.output
            output.append(f"{variable.name} {word} {'&' if variable.is_boxed else ''}{type_code} {node.name} STORE")

        def fetch_struct():
            self.emit(f'{variable.name} FETCH' + (' 0 ITEM' if variable.is_boxed else ''))
        if node.init:
            self.initialize(variable.type, node.init, fetch_struct)

    def find_global(self, node, var_type):
        """
        Find an earlier declaration of a global variable, in this file or another one.

        Parameters:
            node (c_ast.Decl): The new declaration.
            var_type (str or tuple): Its type.

        Returns:
            Variable or None: The variable, which is now also known in this file.
        """
        name = node.name
        is_static = 'static' in node.storage
        variable = self.scopes[0].get(name)
        if variable is None and not is_static:
            variable = self.linked_variables.get(name)
        if name in self.functions or (not is_static and name in self.linked_functions):
            self.error(f"Variable '{name}' is already declared as a function", node)
        if not isinstance(variable, Variable):
            return None
        if is_static and not variable.is_static:
            self.error(f"Static declaration of variable '{name}' follows a declaration without 'static'", node)
        if variable.definition and ('extern' not in node.storage or node.init):
            self.error(self.locate(f"Variable '{name}' is already defined", variable.definition), node)
        elif not self.is_same_type(variable.type, var_type):
            self.error(f"Declaration of variable '{name}' does not match the other one", node)
        self.scopes[0][name] = variable
        return variable

    def define_variable(self, node, var_type, known):
        """
        Return the variable that a declaration defines.

        Parameters:
            node (c_ast.Decl): The declaration.
            var_type (str or tuple): The complete type.
            known (Variable or None): The global variable, if it has been declared before.
        """
        is_static = self.current_function is None and 'static' in node.storage
        variable = known or self.declare_variable(node.name, var_type, is_static, node.type)
        variable.type = var_type
        if self.trace is not None:
            self.trace.variables[self.traced_function()][variable.name]['type'] = var_type
        variable.definition = node
        if self.current_function is None and not variable.is_static:
            self.linked_variables[node.name] = variable
        return variable

    def type_code(self, value_type, node):
        """
        Return the notation of a type in the generated code.

        Parameters:
            value_type (str or tuple): The type.
            node (c_ast.Node): The declaration, for error messages.
        """
        if self.is_struct(value_type):
            return self.struct_code(value_type, node)
        if not self.is_reference(value_type):
            code = TYPE_CODES.get(value_type, 'i')
            size = self.size_of(value_type)
            return code if size == TYPE_SIZES[code] else f'{code}{size}'
        if value_type[0] == 'pointer':
            return 'p'
        _, element_type, size = value_type
        if size is None or size < 1:
            self.error("Array size must be a positive constant integer", node)
        return f'[{size}]{self.type_code(element_type, node)}'

    def struct_code(self, struct_type, node):
        """Return the notation of a struct, and define the struct in the generated code if it is new."""
        for known, code in self.struct_codes:
            if self.is_same_type(known, struct_type):
                return code
        size = self.size_of(struct_type, node)
        name = struct_type[1].name or 'struct'
        names = [code[1:].partition(':')[0] for _, code in self.struct_codes]
        unique_name, count = name, 1
        while unique_name in names:
            count += 1
            unique_name = f'{name}${count}'
        code = f'{{{unique_name}:{size}}}'
        members = [f'{member}={self.type_code(member_type, node)}'
                   for member, member_type in (struct_type[1].members or {}).items()]
        self.struct_codes.append((struct_type, code))
        self.global_output.append(f"M.STRUCT {code} {','.join(members)}")
        return code

    @staticmethod
    def place(node):
        """Return the position of a node for a word that can fail when the program runs."""
        if not node.coord:
            return '0'
        file = quote(node.coord.file or '', safe='/')
        return f'{file}:{node.coord.line}' if file else str(node.coord.line)

    def initialize(self, value_type, init, fetch_block):
        """
        Emit code that stores the first value of an array or struct, or of one inside another.

        Parameters:
            value_type (tuple): The type.
            init (c_ast.Node): The initializer.
            fetch_block (callable): Emits code that puts the array or struct on the stack.
        """
        if self.is_array(value_type):
            self.initialize_array(value_type, init, fetch_block)
        elif isinstance(init, c_ast.InitList):
            members = (value_type[1].members or {}).values()
            if len(init.exprs) > len(members):
                self.error(f"Too many initializers for '{self.type_name(value_type)}'", init)
            self.initialize_cells(members, init, fetch_block)
        elif self.is_struct(self.type_of(init)):
            self.visit_converted(init, value_type)
            fetch_block()
            self.emit(f'M.COPY {self.place(init)} DROP')
        else:
            self.error(f"'{self.type_name(value_type)}' needs an initializer list in braces", init)

    def initialize_cells(self, cell_types, init, fetch_block):
        """
        Emit code that stores the values of an initializer list.

        Parameters:
            cell_types (iterable): The type of each element or member.
            init (c_ast.InitList): The initializer list.
            fetch_block (callable): Emits code that puts the array or struct on the stack.
        """
        for index, (cell_type, expr) in enumerate(zip(cell_types, init.exprs)):
            if isinstance(expr, c_ast.NamedInitializer):
                self.error("Initializers with a name or index are not supported", init)
            elif self.is_array(cell_type) or self.is_struct(cell_type):
                if len(init.exprs) == 1 and self.is_null(expr):
                    continue  # {0} sets everything to zero, at any depth

                def fetch_cell(index=index):
                    fetch_block()
                    self.emit(f'{index} ITEM')
                self.initialize(cell_type, expr, fetch_cell)
            else:
                self.visit_converted(expr, 'int' if cell_type == 'char' else cell_type)
                fetch_block()
                self.emit(f'{index} STORE_ITEM DROP')

    def initialize_array(self, array_type, init, fetch_array):
        """
        Emit code that stores the values of an initializer list in an array.

        Parameters:
            array_type (tuple): The type of the array.
            init (c_ast.Node): The initializer.
            fetch_array (callable): Emits code that puts the array on the stack.
        """
        _, element_type, size = array_type
        if element_type == 'char':
            element_type = 'int'
            if self.is_string(init):
                values = self.string_values(init)
                if len(values) - 1 == size:
                    values.pop()  # C omits the terminator if only the characters fit
                init = c_ast.InitList([c_ast.Constant('int', str(value), init.coord) for value in values],
                                      init.coord)
        if not isinstance(init, c_ast.InitList):
            self.error("Arrays need an initializer list", init)
            return
        if size is not None and len(init.exprs) > size:
            self.error("Too many array initializers", init)
        self.initialize_cells([element_type] * len(init.exprs), init, fetch_array)

    def visit_FuncCall(self, node):
        """
        Visit a function call node and compile it.

        Functions without a definition are struixLang words, if the file can call these.

        Parameters:
            node (c_ast.FuncCall): The function call node.
        """
        if not isinstance(node.name, c_ast.ID):
            self.error("Function pointers are not supported", node)
            return
        func_name = node.name.name
        if self.lookup_variable(func_name):
            self.error(f"'{func_name}' is not a function", node)
        args = node.args.exprs if node.args else []
        function = self.find_function(func_name)
        self.check_function(func_name, node)
        param_types = function.param_types if function else None
        if param_types is None:
            param_types = [None] * len(args)
        elif function.is_variadic and len(args) >= len(param_types):
            param_types = param_types + [None] * (len(args) - len(param_types))
        elif len(param_types) != len(args):
            expected = f"at least {len(param_types)}" if function.is_variadic else len(param_types)
            self.error(f"Function '{func_name}' expects {expected} argument(s), got {len(args)}", node)
        param_types = [self.local_type(param_type) for param_type in param_types]
        is_external = not (function and function.is_c_function())
        is_library = not is_external and not function.is_defined
        if self.trace is not None and func_name == self.current_function:
            # A recursive call assigns to the parameters. They are declared before all other variables.
            for name, arg in zip(list(self.trace.variables.get(function.word, {}))[:len(param_types)], args):
                self.note_source(name, arg)
        for arg, param_type in zip(args, param_types):
            if is_external and self.is_string(arg) and self.is_plain_string(arg.value):
                self.emit(arg.value)
                continue
            # A string from a struixLang word goes to another such word as it is
            if self.is_struct(self.type_of(arg)) and (is_external or param_type is None):
                self.error(f"A struct cannot be passed to '{func_name}'", arg)
            is_word_string = is_external and self.type_of(arg) is None and self.is_text(param_type)
            self.visit_converted(arg, None if is_word_string else param_type)
            if is_external and self.is_reference(self.type_of(arg)):
                self.emit(f"{'M.TOSTR' if self.is_text(self.type_of(arg)) else 'M.LIST'} {self.place(arg)}")
            elif is_library and param_type is None:  # Passed to printf
                self.convert(self.type_of(arg), 'int' if self.type_of(arg) in ('bool', 'void') else None, arg)
        if is_library:
            if function.is_variadic:
                self.check_format(func_name, args)
                self.emit(str(len(args) - 1))
            self.emit(f'C.{func_name.upper()} {self.place(node)}')
        else:
            self.emit(function.word if function else func_name)
        if is_external and function and self.is_reference(function.return_type):
            self.emit('M.POINTER')

    def check_function(self, name, node):
        """
        Report a call of a function whose declaration or definition is missing. Such a
        function has to be a struixLang word, which needs the header struix.h.

        Parameters:
            name (str): The C name of the function.
            node (c_ast.FuncCall): The call.
        """
        function = self.functions.get(name)
        if function and function.is_c_function():
            return
        linked = self.linked_functions.get(name)
        is_word = name in find_words()
        if is_word and self.words is not None and name not in RESERVED_WORDS:
            return
        if linked and linked.is_defined:
            self.error(f"Function '{name}' is defined in another file, but not declared in this one", node)
        elif name in LIBRARY_FUNCTIONS:
            self.error(f"Function '{name}' needs '#include <{LIBRARY_FUNCTIONS[name]}>'", node)
        elif name in RESERVED_WORDS:
            self.error(f"struixLang word '{name}' cannot be called from C", node)
        elif is_word:
            self.error(f"struixLang word '{name}' needs '#include <{os.path.basename(WORDS_HEADER)}>'", node)
        elif function is None:
            self.error(f"Function '{name}' is not declared", node)
        elif self.words is None:
            self.error(f"Function '{name}' is declared, but not defined", node)
        else:
            self.warning(f"Function '{name}' is not defined, it has to be a struixLang word", node)

    def check_format(self, name, args):
        """
        Compare the arguments of printf or scanf with the format, if that is a string constant.

        Parameters:
            name (str): The name of the function.
            args (list): The argument nodes.
        """
        if not args or not self.is_string(args[0]):
            return
        text = ''.join(map(chr, self.string_values(args[0])))
        try:
            text = text[:text.index('\0')]
            expected = scanArguments(parseScanFormat(text)) if name == 'scanf' else formatArguments(parseFormat(text))
        except ValueError as e:
            self.error(f"{e} in the format of '{name}'", args[0])
            return
        if len(expected) != len(args) - 1:
            self.error(f"The format of '{name}' takes {len(expected)} argument(s), got {len(args) - 1}", args[0])
            return
        for (conversion, kind), arg in zip(expected, args[1:]):
            arg_type = self.type_of(arg)
            if arg_type in (None, 'void'):
                continue  # Checked when the program runs, or already reported
            if name == 'scanf':
                if not self.is_reference(arg_type) or arg_type[1] != kind:
                    hint = "" if self.is_reference(arg_type) else ". Use '&' to pass the address of a variable"
                    self.error(f"'{conversion}' in the format of 'scanf' needs a pointer to {ARGUMENT_NAMES[kind]}, "
                               f"got '{self.type_name(arg_type)}'{hint}", arg)
                continue
            if self.is_struct(arg_type):
                continue  # Already reported
            if self.is_reference(arg_type):
                arg_kind = 'text' if self.is_text(arg_type) else 'pointer'
            else:
                arg_kind = 'int' if arg_type == 'bool' else arg_type
            if arg_kind != kind:
                self.error(f"'{conversion}' in the format of '{name}' needs {ARGUMENT_NAMES[kind]}, "
                           f"got {ARGUMENT_NAMES.get(arg_kind, 'a pointer')}", arg)

    def visit_Return(self, node):
        """
        Visit a return statement node and compile it.

        Parameters:
            node (c_ast.Return): The return statement node.
        """
        if node.expr:
            return_type = self.local_type(self.functions[self.current_function].return_type)
            self.visit_converted(node.expr, None if return_type == 'void' else return_type)
            if self.is_struct(return_type):
                self.emit('M.VALUE')
        else:
            self.emit('0')  # RETURN always needs a value
        self.emit('RETURN')

    # Statements

    def visit_statement(self, node):
        """
        Compile a statement that is a step of the program.

        Parameters:
            node (c_ast.Node): The statement node.
        """
        if isinstance(node, (c_ast.If, c_ast.Switch)):
            self.emit_step(node.cond, 'condition')
        elif isinstance(node, c_ast.Decl):
            if node.init or isinstance(node.type, c_ast.ArrayDecl):
                self.emit_step(node)
        elif not isinstance(node, (c_ast.Compound, c_ast.While, c_ast.DoWhile, c_ast.For,
                                   c_ast.EmptyStatement, c_ast.Pragma, c_ast.Typedef)):
            self.emit_step(node)
        self.compile_statement(node)

    def compile_statement(self, node):
        """
        Compile a statement, leaving no value of an expression on the stack.

        Parameters:
            node (c_ast.Node): The statement node.
        """
        if isinstance(node, c_ast.Assignment):
            self.compile_assignment(node, False)
        elif isinstance(node, c_ast.UnaryOp) and node.op in INCREMENTS:
            self.update_variable(node.expr, INCREMENTS[node.op], None)
        elif isinstance(node, c_ast.ExprList):
            for expr in node.exprs:
                self.compile_statement(expr)
        elif isinstance(node, c_ast.Cast):
            self.compile_statement(node.expr)
        elif isinstance(node, c_ast.FuncCall):
            self.visit(node)
            function = self.find_function(getattr(node.name, 'name', None))
            if function and function.is_c_function():  # Other words may not leave a value
                self.emit('DROP')
        elif isinstance(node, (c_ast.BinaryOp, c_ast.UnaryOp, c_ast.TernaryOp,
                               c_ast.Constant, c_ast.ID, c_ast.ArrayRef, c_ast.StructRef)):
            self.visit(node)
            self.emit('DROP')
        else:
            self.visit(node)

    def visit_scoped(self, node):
        """Compile a statement in a new C scope."""
        self.scopes.append({})
        self.visit_statement(node)
        self.scopes.pop()

    def visit_Compound(self, node):
        """
        Visit a compound statement node and compile its contained statements.

        Parameters:
            node (c_ast.Compound): The compound statement node.
        """
        self.scopes.append({})
        for stmt in node.block_items or []:
            self.visit_statement(stmt)
        self.scopes.pop()

    def visit_DeclList(self, node):
        """Visit the declarations in the header of a for loop."""
        for decl in node.decls:
            self.visit(decl)

    def visit_EmptyStatement(self, node):
        """Visit an empty statement, which needs no code."""

    def visit_Pragma(self, node):
        """Visit a pragma, which cannot change the meaning of a program."""
        self.warning(f"Ignored pragma '{node.string}'")

    def visit_If(self, node):
        """
        Visit an if statement node and compile it.

        Parameters:
            node (c_ast.If): The if statement node.
        """
        self.check_test(node.cond)
        self.visit(node.cond)
        self.emit(self.block(self.visit_scoped, node.iftrue))
        if node.iffalse:
            self.emit(self.block(self.visit_scoped, node.iffalse))
            self.emit('IFELSE')
        else:
            self.emit('IFTRUE')

    def loop_body(self, node):
        """Return the block for the body of a loop."""
        self.loop_depth += 1
        self.break_depth += 1
        body = self.block(self.visit_scoped, node)
        self.loop_depth -= 1
        self.break_depth -= 1
        return body

    def visit_While(self, node):
        """
        Visit a while loop node and compile it.

        Parameters:
            node (c_ast.While): The while loop node.
        """
        self.emit(self.block(self.compile_condition, node.cond))
        self.emit(self.loop_body(node.stmt))
        self.emit('WHILE')

    def visit_DoWhile(self, node):
        """
        Visit a do-while loop node and compile it.

        Parameters:
            node (c_ast.DoWhile): The do-while loop node.
        """
        self.emit(self.block(self.compile_condition, node.cond))
        self.emit(self.loop_body(node.stmt))
        self.emit('DOWHILE')

    def visit_For(self, node):
        """
        Visit a for loop node and compile it.

        Parameters:
            node (c_ast.For): The for loop node.
        """
        self.scopes.append({})
        if node.init:
            self.visit_statement(node.init)
        self.emit(self.block(self.compile_condition, node.cond) if node.cond else '[ TRUE ]')
        self.emit(self.block(self.compile_update, node.next) if node.next else '[ ]')
        self.emit(self.loop_body(node.stmt))
        self.emit('FOR')
        self.scopes.pop()

    def visit_Switch(self, node):
        """
        Visit a switch statement node and compile it.

        The position of the matching label is determined first. The code after each
        label then runs if that position has been reached, which gives fall-through.

        Parameters:
            node (c_ast.Switch): The switch statement node.
        """
        items = node.stmt.block_items or [] if isinstance(node.stmt, c_ast.Compound) else [node.stmt]
        labels = [item for item in items if isinstance(item, (c_ast.Case, c_ast.Default))]
        defaults = [i for i, label in enumerate(labels) if isinstance(label, c_ast.Default)]
        if len(defaults) > 1:
            self.error("Multiple default labels in one switch", node)

        self.scopes.append({})
        value = self.declare_variable('switch', 'int').name
        entry = self.declare_variable('case', 'int').name
        self.visit_converted(node.cond, 'int')
        self.emit(f'{value} SWAP STORE')
        self.emit(f'{defaults[0] if defaults else len(labels)} {entry} SWAP STORE')
        case_values = set()
        for position, label in enumerate(labels):
            if isinstance(label, c_ast.Case):
                case_value = self.evaluate_constant(label.expr)
                if case_value in case_values:
                    self.error(f"Duplicate case value {case_value}", label)
                case_values.add(case_value)
                self.emit(f'{value} FETCH {case_value} == [ {position} {entry} SWAP STORE ] IFTRUE')

        self.break_depth += 1
        self.emit(self.block(self.compile_switch_body, items, entry))
        self.break_depth -= 1
        self.emit('BREAKABLE')
        self.scopes.pop()

    def compile_switch_body(self, items, entry):
        """
        Compile the labelled statements of a switch.

        Parameters:
            items (list): The nodes in the switch body.
            entry (str): The variable that holds the position of the matching label.
        """
        position = 0
        for item in items:
            if isinstance(item, (c_ast.Case, c_ast.Default)):
                if item.stmts:
                    self.emit(f'{entry} FETCH {position} <=')
                    self.emit(self.block(self.compile_statements, item.stmts))
                    self.emit('IFTRUE')
                position += 1
            elif isinstance(item, c_ast.Decl) and item.init is None:
                self.visit(item)
            else:
                self.error("Statement before the first case label", item)

    def compile_statements(self, statements):
        """Compile a list of statements in the current scope."""
        for stmt in statements:
            self.visit_statement(stmt)

    def visit_Case(self, node):
        """Reject case labels that are nested in other statements of a switch."""
        self.error("Case labels must be directly inside a switch", node)

    visit_Default = visit_Case

    def visit_Break(self, node):
        """Visit a break statement node and compile it."""
        if self.break_depth < 1:
            self.error("'break' outside a loop or switch", node)
        self.emit('BREAK')

    def visit_Continue(self, node):
        """Visit a continue statement node and compile it."""
        if self.loop_depth < 1:
            self.error("'continue' outside a loop", node)
        self.emit('CONTINUE')

    # Assignments

    def visit_Assignment(self, node):
        """
        Visit an assignment that is used as an expression.

        Parameters:
            node (c_ast.Assignment): The assignment node.
        """
        self.compile_assignment(node, True)

    def compile_assignment(self, node, keep_value):
        """
        Compile a simple or compound assignment.

        Parameters:
            node (c_ast.Assignment): The assignment node.
            keep_value (bool): Whether to leave the assigned value on the stack.
        """
        if node.op != '=':
            self.update_variable(node.lvalue, node.op[:-1], node.rvalue, 'new' if keep_value else None)
            return
        target_type = self.check_target(node.lvalue, 'assignment to')
        self.visit_converted(node.rvalue, target_type)
        if self.is_struct(target_type):
            self.visit(node.lvalue)
            self.emit(f"M.COPY {self.place(node)}{'' if keep_value else ' DROP'}")
            return
        if keep_value:
            self.emit('DUP')
        if self.is_in_memory(node.lvalue):
            self.visit_place(node.lvalue)
            self.emit(f'M.PUT {self.place(node.lvalue)}')
        elif isinstance(node.lvalue, c_ast.ID):
            self.emit(f'{self.variable_name(node.lvalue)} SWAP STORE')
        if isinstance(node.lvalue, c_ast.ID):
            self.note_source(self.variable_name(node.lvalue), node.rvalue)

    def check_target(self, node, usage):
        """
        Report an error if a node cannot be assigned to.

        Parameters:
            node (c_ast.Node): The target of the assignment.
            usage (str): The kind of usage, for the error message.

        Returns:
            str, tuple or None: The type of the target.
        """
        if self.is_lvalue(node):
            target_type = self.type_of(node)
            if self.is_array(target_type):
                self.error(f"Unsupported {usage} an array", node)
            return target_type
        self.error(f"Unsupported {usage} {type(node).__name__}", node)
        return None

    def is_lvalue(self, node):
        """Tell whether a node refers to a variable, element or member, instead of a value without a place."""
        if isinstance(node, c_ast.StructRef) and node.type == '.':
            return self.is_lvalue(node.name)
        return isinstance(node, (c_ast.ID, c_ast.ArrayRef, c_ast.StructRef)) or self.is_dereference(node)

    def update_variable(self, target, op, operand, keep=None):
        """
        Compile a compound assignment, increment or decrement.

        Parameters:
            target (c_ast.Node): The variable or array element to change.
            op (str): The binary C operator.
            operand (c_ast.Node or None): The right operand, None for the constant 1.
            keep (str or None): The value to leave on the stack: 'old', 'new' or None.
        """
        operand = operand or c_ast.Constant('int', '1', target.coord)
        target_type = self.check_target(target, f"'{op}' update of")
        operand_type = self.type_of(operand)
        self.check_operands(op, target, operand)
        result_type = self.common_type(target_type, operand_type)

        def compute():
            self.visit(operand)
            if self.is_reference(target_type):
                self.emit(f"{'M.ADD' if op == '+' else 'M.SUB'} {self.place(target)}")
                return
            self.emit(BINARY_OPERATORS[op])
            self.convert(result_type, target_type, operand)

        if isinstance(target, c_ast.ID) and not self.is_in_memory(target):
            name = self.variable_name(target)
            self.visit_ID(target)
            if keep == 'old':
                self.emit('DUP')
            compute()
            if keep == 'new':
                self.emit('DUP')
            self.emit(f'{name} SWAP STORE')
        elif self.is_in_memory(target):
            # Array and index are evaluated once, then kept on the stack
            self.visit_place(target)
            item = f'M.ITEM {self.place(target)}'
            if keep == 'old':
                self.emit(f'OVER OVER {item} ROT ROT')
            elif keep == 'new':
                self.emit('OVER OVER')
            self.emit(f'OVER OVER {item}')
            compute()
            self.emit(f'ROT ROT M.PUT {self.place(target)}')
            if keep == 'new':
                self.emit(item)

    # Expressions

    def variable_name(self, node):
        """
        Return the generated name of the variable an identifier refers to.

        Parameters:
            node (c_ast.ID): The identifier node.
        """
        variable = self.lookup_variable(node.name)
        if variable:
            variable.usage = variable.usage or node
            return variable.name
        if node.name in self.functions:
            self.error(f"Unsupported use of function '{node.name}' as a value", node)
        elif node.coord and self.declared_later.get(node.name, 0) >= node.coord.line:
            self.error(f"Variable '{node.name}' used before declaration", node)
        else:
            self.error(f"Undefined variable '{node.name}'", node)
        return node.name

    def visit_ID(self, node):
        """
        Visit an identifier node and compile it.

        Parameters:
            node (c_ast.ID): The identifier node.
        """
        if self.is_in_memory(node):
            self.visit_place(node)
            self.emit(f'M.ITEM {self.place(node)}')
            return
        name = self.variable_name(node)
        variable = self.lookup_variable(node.name)
        self.emit(f'{name} M.GET {self.place(node)}' if variable and variable.may_be_unset else f'{name} FETCH')

    def constant_value(self, node):
        """
        Return the value of a numeric or character constant.

        Parameters:
            node (c_ast.Constant): The constant node.

        Returns:
            int or float: The value.
        """
        text = node.value
        if node.type == 'char':
            values = [ord(text[1])] if len(text) == 3 else self.decode_characters(text[1:-1])
            if values and len(values) == 1:
                return values[0]
        elif self.type_of(node) == 'float':
            if not text.lower().startswith('0x'):
                return float(text.rstrip('fFlL'))
        else:
            digits = text.rstrip('uUlL').lower()
            if re.fullmatch(r'0[0-7]+', digits):
                return int(digits, 8)
            try:
                return int(digits, 0)
            except ValueError:
                pass
        self.error(f"Unsupported constant {text}", node)
        return 0

    @staticmethod
    def decode_characters(text):
        """Return the values of characters and escape sequences, or None if one is unsupported."""
        values = []
        for match in re.finditer(r'\\([0-7]{1,3})|\\x([0-9a-fA-F]+)|\\(.?)|([^\\]+)', text, flags=re.DOTALL):
            octal, hexadecimal, simple, plain = match.groups()
            if octal or hexadecimal:
                values.append(int(octal, 8) if octal else int(hexadecimal, 16))
            elif plain:
                values += plain.encode('utf-8')
            elif simple in SIMPLE_ESCAPES:
                values.append(SIMPLE_ESCAPES[simple])
            else:
                return None
        return values if all(0 <= value <= 255 for value in values) else None

    @staticmethod
    def is_string(node):
        """Tell whether a node is a string constant."""
        return isinstance(node, c_ast.Constant) and node.type == 'string'

    @staticmethod
    def is_plain_string(text):
        """Tell whether a C string constant means the same in struixLang, which has no escapes."""
        return re.fullmatch(r'"([^\s\\"][^\\"]*)?"', text) is not None

    def string_values(self, node):
        """Return the characters of a string constant as integers, with the terminating zero."""
        values = self.decode_characters(node.value[1:-1]) if node.value.startswith('"') else None
        if values is None:
            self.error(f"Unsupported string constant {node.value}", node)
            values = []
        return values + [0]

    def visit_Constant(self, node):
        """
        Visit a constant node and compile it.

        Parameters:
            node (c_ast.Constant): The constant node.
        """
        if node.type == 'string':
            self.emit(f"[ {' '.join(map(str, self.string_values(node)))} ] M.TEXT")
        else:
            self.emit(repr(self.constant_value(node)))

    def visit_ArrayRef(self, node):
        """
        Visit an array reference node and compile it.

        Parameters:
            node (c_ast.ArrayRef): The array reference node.
        """
        self.visit_place(node)
        self.emit(f'M.ITEM {self.place(node)}')

    def is_in_memory(self, node):
        """Tell whether a node is a cell of a memory block, which includes all elements of arrays."""
        if isinstance(node, c_ast.ID):
            variable = self.lookup_variable(node.name)
            return variable is not None and variable.is_boxed
        return isinstance(node, (c_ast.ArrayRef, c_ast.StructRef)) or self.is_dereference(node)

    def visit_place(self, node):
        """
        Compile the position of a cell in memory, leaving an array or pointer and an index on the stack.

        Parameters:
            node (c_ast.Node): A node for which is_in_memory is true.
        """
        if isinstance(node, c_ast.ID):
            self.emit(f'{self.variable_name(node)} FETCH 0')
            return
        if isinstance(node, c_ast.StructRef):
            self.visit_member(node)
            return
        if self.is_dereference(node):
            pointer_type = self.type_of(node.expr)
            if pointer_type is not None and not self.is_reference(pointer_type):
                self.error("Only pointers can be dereferenced", node)
            elif pointer_type is not None and pointer_type[1] == 'void':
                self.error("A void pointer cannot be dereferenced", node)
            self.visit(node.expr)
            self.emit('0')
            return
        self.note_subscript(node)
        array_type, index_type = self.type_of(node.name), self.type_of(node.subscript)
        if array_type is not None and not self.is_reference(array_type):
            self.error("Only arrays and pointers can be indexed", node)
        elif array_type is not None and array_type[1] == 'void':
            self.error("A void pointer cannot be dereferenced", node)
        if index_type == 'float' or self.is_reference(index_type):
            self.error("An array index must be an integer", node.subscript)
        self.visit(node.name)
        self.visit(node.subscript)

    def visit_StructRef(self, node):
        """
        Visit an access to a member of a struct and compile it.

        Parameters:
            node (c_ast.StructRef): The struct reference node.
        """
        self.visit_place(node)
        self.emit(f'M.ITEM {self.place(node)}')

    def visit_member(self, node):
        """Compile the position of a member, leaving the struct and the index of the member on the stack."""
        base_type, struct_type = self.type_of(node.name), self.struct_type_of(node)
        index = 0
        if struct_type is not None and not self.is_struct(struct_type):
            hint = ''
            if self.is_struct(base_type):
                hint = ". Use '.' for a struct"
            elif self.is_reference(base_type) and self.is_struct(base_type[1]):
                hint = ". Use '->' for a pointer to a struct"
            self.error(f"'{self.type_name(base_type)}' has no member '{node.field.name}' for '{node.type}'{hint}", node)
        elif struct_type is not None and struct_type[1].members is None:
            self.error(f"'{self.type_name(struct_type)}' is declared, but not defined", node)
        elif struct_type is not None and node.field.name not in (struct_type[1].members or {}):
            self.error(f"'{self.type_name(struct_type)}' has no member '{node.field.name}'", node)
        elif struct_type is not None:
            index = list(struct_type[1].members).index(node.field.name)
        self.visit(node.name)
        if node.type == '->':
            self.emit(f'0 M.ITEM {self.place(node)}')
        self.emit(str(index))

    def is_null_comparison(self, op, left, right):
        """Tell whether an operation compares a pointer with the constant 0."""
        return op in ('==', '!=') and (
            self.is_reference(self.type_of(left)) and self.is_null(right)
            or self.is_reference(self.type_of(right)) and self.is_null(left))

    def check_operands(self, op, left, right):
        """
        Report operands that a binary operator does not support.

        Parameters:
            op (str): The C operator.
            left (c_ast.Node): The left operand.
            right (c_ast.Node): The right operand.
        """
        left_type, right_type = self.type_of(left), self.type_of(right)
        if op not in BINARY_OPERATORS:
            self.error(f"Unsupported binary operator '{op}'", right)
        elif self.is_struct(left_type) or self.is_struct(right_type):
            self.error(f"Operator '{op}' cannot be used with a struct", right)
        elif self.is_reference(left_type) or self.is_reference(right_type):
            self.check_pointer_operands(op, left_type, right_type, right)
        elif 'void' in (left_type, right_type):
            self.error("Value of a void expression used", right)
        elif op in INTEGER_OPERATORS and 'float' in (left_type, right_type):
            self.error(f"Operator '{op}' needs integer operands", right)
        elif op in ('/', '%') and isinstance(right, c_ast.Constant) and right_type == 'int' \
                and self.constant_value(right) == 0:
            self.error("Division by zero", right)

    def check_pointer_operands(self, op, left_type, right_type, node):
        """Report an operation with a pointer that C does not allow, or that has no meaning for memory blocks."""
        if self.is_reference(left_type) and self.is_reference(right_type):
            if op != '-' and op not in COMPARISONS:
                self.error(f"Operator '{op}' cannot be used with two pointers", node)
            elif not self.is_same_pointee(left_type[1], right_type[1]) \
                    and (op not in ('==', '!=') or 'void' not in (left_type[1], right_type[1])):
                self.error("Pointers to different types cannot be compared or subtracted", node)
        elif op in COMPARISONS:
            self.error("A pointer can only be compared with a pointer or the constant 0", node)
        elif not (op == '+' or op == '-' and self.is_reference(left_type)):
            self.error(f"Operator '{op}' cannot be used with a pointer", node)
        else:
            pointer_type, number_type = (left_type, right_type) if self.is_reference(left_type) else (right_type, left_type)
            if pointer_type[1] == 'void':
                self.error("Arithmetic with a void pointer is not supported", node)
            if number_type in ('float', 'void'):
                self.error("Only integers can be added to a pointer", node)

    def compile_pointer_operation(self, node):
        """
        Compile a binary operation in which at least one operand is a pointer.

        Parameters:
            node (c_ast.BinaryOp): The binary operation node.
        """
        place = self.place(node)
        self.visit(node.left)
        self.visit(node.right)
        if not self.is_reference(self.type_of(node.right)):
            self.emit(f"{'M.ADD' if node.op == '+' else 'M.SUB'} {place}")
        elif not self.is_reference(self.type_of(node.left)):
            self.emit(f'SWAP M.ADD {place}')
        elif node.op in ('==', '!='):
            self.emit('M.SAME' if node.op == '==' else 'M.SAME NOT')
        else:
            self.emit(f'M.DIFF {place}' if node.op == '-' else f'M.DIFF {place} 0 {node.op}')

    def visit_BinaryOp(self, node):
        """
        Visit a binary operation node and compile it.

        Parameters:
            node (c_ast.BinaryOp): The binary operation node.
        """
        if node.op in ('&&', '||'):
            # The right operand is only evaluated if the left one does not decide the result
            self.check_test(node.left)
            self.visit(node.left)
            right = self.block(self.visit_condition, node.right)
            self.emit(f'{right} [ FALSE ] IFELSE' if node.op == '&&' else f'[ TRUE ] {right} IFELSE')
            return
        if self.is_null_comparison(node.op, node.left, node.right):
            # Arrays are never empty, so only null pointers are false
            self.visit(node.left if self.is_null(node.right) else node.right)
            self.emit('NOT' if node.op == '==' else 'NOT NOT')
            return
        self.check_operands(node.op, node.left, node.right)
        if self.is_reference(self.type_of(node.left)) or self.is_reference(self.type_of(node.right)):
            self.compile_pointer_operation(node)
            return
        if self.trace is not None and node.op in ('<', '<=', '>', '>='):
            low, high = (node.left, node.right) if node.op[0] == '<' else (node.right, node.left)
            if isinstance(low, c_ast.ID) and isinstance(high, c_ast.ID):
                for names in zip(self.number_names(low), self.number_names(high)):
                    self.trace.add_range(self.traced_function(), *names)
        self.visit(node.left)
        self.visit(node.right)
        self.emit(BINARY_OPERATORS.get(node.op, node.op))

    def check_test(self, node):
        """Report an expression that cannot be true or false."""
        if self.is_struct(self.type_of(node)):
            self.error("A struct cannot be used as a condition", node)

    def visit_condition(self, node):
        """Compile an expression and reduce its value to a boolean."""
        self.check_test(node)
        self.visit(node)
        if self.type_of(node) != 'bool':
            self.emit('NOT NOT')

    def visit_UnaryOp(self, node):
        """
        Visit a unary operation node and compile it.

        Parameters:
            node (c_ast.UnaryOp): The unary operation node.
        """
        op = node.op
        if op in INCREMENTS:
            self.update_variable(node.expr, INCREMENTS[op], None, 'old' if op[0] == 'p' else 'new')
        elif op == '!':
            self.check_test(node.expr)
            self.visit(node.expr)
            self.emit('NOT')
        elif op in ('-', '+', '~'):
            operand_type = self.type_of(node.expr)
            if self.is_reference(operand_type):
                self.error(f"Operator '{op}' cannot be used with a pointer", node)
            if self.is_struct(operand_type):
                self.error(f"Operator '{op}' cannot be used with a struct", node)
            if op == '~' and operand_type == 'float':
                self.error("Operator '~' needs an integer operand", node)
            if op == '-' and isinstance(node.expr, c_ast.Constant) and operand_type in ARITHMETIC_TYPES:
                self.emit(repr(-self.constant_value(node.expr)))
                return
            if op == '-':
                self.emit('0')
            self.visit(node.expr)
            if operand_type == 'bool':
                self.emit('TOINT')
            if op != '+':
                self.emit('-' if op == '-' else 'BITNOT')
        elif op == '*':
            self.visit_place(node)
            self.emit(f'M.ITEM {self.place(node)}')
        elif op == '&':
            self.compile_address(node)
        elif op == 'sizeof':
            self.emit(str(self.evaluate_sizeof(node)))
        else:
            self.error(f"Unsupported unary operator '{op}'", node)

    def compile_address(self, node):
        """
        Compile the address of a variable or element.

        Parameters:
            node (c_ast.UnaryOp): The node with the address operator.
        """
        target = node.expr
        if self.is_dereference(target):
            self.visit(target.expr)
        elif self.is_in_memory(target) and self.is_lvalue(target):
            self.visit_place(target)
            self.emit(f'M.ADD {self.place(node)}')
        elif self.is_array(self.type_of(target)):
            self.error("The address of a whole array is not supported. The name of an array is already "
                       "the address of its first element", node)
        elif isinstance(target, c_ast.ID):
            self.variable_name(target)  # Reports an unknown name or a function
        else:
            self.error("Only variables and elements have an address", node)

    def visit_Cast(self, node):
        """
        Visit a cast node and compile it.

        Parameters:
            node (c_ast.Cast): The cast node.
        """
        self.visit_converted(node.expr, self.get_type(node.to_type))

    def visit_TernaryOp(self, node):
        """
        Visit a ternary operation node and compile it.

        Parameters:
            node (c_ast.TernaryOp): The ternary operation node.
        """
        result_type = self.type_of(node)
        self.check_test(node.cond)
        self.visit(node.cond)
        self.emit(self.block(self.visit_converted, node.iftrue, result_type))
        self.emit(self.block(self.visit_converted, node.iffalse, result_type))
        self.emit('IFELSE')

    def visit_ExprList(self, node):
        """
        Visit a comma expression, which yields the value of its last operand.

        Parameters:
            node (c_ast.ExprList): The expression list node.
        """
        for expr in node.exprs[:-1]:
            self.compile_statement(expr)
        self.visit(node.exprs[-1])


def main():
    """Compile C files from the command line, and optionally run the result."""
    parser = argparse.ArgumentParser(description="Compile a subset of C to struixLang.")
    parser.add_argument('files', nargs='+', metavar='file', help="the C source files of the program")
    parser.add_argument('-o', '--output', help="the struixLang file to write")
    parser.add_argument('-x', '--execute', action='store_true', help="run the program")
    parser.add_argument('-I', dest='include_paths', action='append', default=[], metavar='folder',
                        help="a folder to search for headers, can be repeated")
    parser.add_argument('--restrict-includes', action='store_true',
                        help="only read headers from the -I folders and the built-in headers")
    args = parser.parse_args()

    compiler = StruixCC()
    try:
        sources = []
        for path in args.files:
            with open(path, encoding='utf-8-sig') as source:
                sources.append((path, source.read()))
        code = compiler.compile_files(sources, args.include_paths,
                                      restrict_includes=args.restrict_includes) + '\n'
    except (OSError, UnicodeDecodeError) as e:
        sys.exit(f"Error: {e}")
    except CompilationError:
        sys.exit(1)  # The errors have already been printed

    # Functions only run when they are called, so the program has to call main
    main_function = compiler.linked_functions.get('main')
    has_main = main_function is not None and main_function.is_defined
    if has_main and main_function.param_types:
        sys.exit("Error: Parameters of 'main' are not supported")
    if has_main:
        code += 'main PRINT\n'
    elif args.execute:
        sys.exit("Error: The program has no function 'main'")

    if args.output:
        try:
            with open(args.output, 'w', encoding='utf-8') as output:
                output.write(code)
        except OSError as e:
            sys.exit(f"Error: {e}")
    if args.execute:
        from struixTerp import runCode
        runCode(code)
    elif not args.output:
        print(code, end='')


if __name__ == '__main__':
    main()
