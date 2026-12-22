import argparse
import re
import sys

from pycparser import c_generator, c_parser, c_ast


class CompilationError(Exception):
    """Exception raised for errors during the compilation process."""
    pass


def remove_comments(code):
    """
    Remove single-line (//) and multi-line (/* */) comments from C code.

    Comment markers inside string and character constants are kept, and so are
    the line breaks of multi-line comments.

    Parameters:
        code (str): The C code with comments.

    Returns:
        str: The C code with comments removed.
    """
    def replace(match):
        text = match.group()
        return ' ' + '\n' * text.count('\n') if text.startswith('/') else text
    pattern = r'''"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|//[^\n]*|/\*.*?\*/'''
    return re.sub(pattern, replace, code, flags=re.DOTALL)


def normalize_escapes(code):
    """
    Write numeric escapes with three octal digits.

    The parser joins adjacent string constants, so in "\\x41" "B" the first escape
    would otherwise continue into the second constant.

    Parameters:
        code (str): C code without comments.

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


# Words used in generated code. C names that match one of them are renamed or rejected.
RESERVED_WORDS = frozenset('''
    IMPORT DECLARE DEF END VAR PARAM STORE FETCH DUP DROP SWAP OVER ROT ITEM STORE_ITEM COPY
    IFTRUE IFELSE WHILE DOWHILE FOR BREAKABLE BREAK CONTINUE RETURN
    TRUE FALSE NOT BITNOT CDIV CMOD TOINT TOFLOAT
    TOSTR TOCHARS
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

SIMPLE_ESCAPES = {'n': 10, 't': 9, 'r': 13, 'a': 7, 'b': 8, 'f': 12, 'v': 11,
                  '\\': 92, "'": 39, '"': 34, '?': 63}


class Variable:
    """A C variable: its name in the generated code and its type."""

    def __init__(self, name, var_type):
        self.name = name
        self.type = var_type


class Function:
    """
    A C function known from a prototype or a definition.

    param_types is None if the declaration does not specify the parameters.
    """

    def __init__(self, return_type, param_types, is_defined):
        self.return_type = return_type
        self.param_types = param_types
        self.is_defined = is_defined


class TraceInfo:
    """
    What a tool needs to relate a running program to its C source.

    Variables go by their names in the generated code, which are unique within a function.
    The function name '' stands for the top level of the file.

    Attributes:
        steps (list): For each step number, a dict with the line, the kind ('statement',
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

    Types are 'int', 'float', 'void', 'bool' (a comparison result) or None (unknown),
    and the tuples ('array', element type, size) and ('pointer', element type).
    The element type can also be 'char', which marks text. Strings are zero-terminated
    lists of integers. Only struixLang words get and return struixLang strings.
    """

    def __init__(self):
        """Initialize the compiler with necessary data structures."""
        self.reset()

    def reset(self):
        """Clear all state left by a previous compilation."""
        self.output = []               # List to collect generated code
        self.scopes = [{}]             # Variables by C name, innermost scope last
        self.functions = {}            # Known functions by name
        self.current_function = None   # Name of the current function being compiled
        self.used_names = set(RESERVED_WORDS)  # Names that a new variable cannot take
        self.local_names = []          # Variables to declare at the start of the function
        self.declared_later = {}       # Last declaration line of each local variable
        self.loop_depth = 0            # Enclosing loops of the current statement
        self.break_depth = 0           # Enclosing loops and switches of the current statement
        self.errors = []               # List of compilation errors
        self.warnings = []             # List of compilation warnings
        self.trace = None              # TraceInfo if the program is compiled for a tool

    def compile(self, code, trace=False):
        """
        Compile the provided C code into struixLang.

        Parameters:
            code (str): The C source code to compile.
            trace (bool): Whether to emit '<number> V.STEP' before each statement and condition,
                and collect a TraceInfo in self.trace. The tool has to define the word V.STEP.

        Returns:
            str: The compiled struixLang code.

        Raises:
            CompilationError: If there are syntax errors or other compilation issues.
        """
        self.reset()
        if trace:
            self.trace = TraceInfo()
        cleaned_code = normalize_escapes(remove_comments(code))
        # Line markers and pragmas are harmless, other directives would change the program
        if re.search(r'^[ \t]*#(?![ \t]*(line\b|pragma\b|\d))', cleaned_code, flags=re.MULTILINE):
            self.error("Preprocessor directives are not supported")
        else:
            try:
                self.visit(c_parser.CParser().parse(cleaned_code))
            except c_parser.ParseError as e:
                self.error(f"Syntax error: {e}")
        if self.errors:
            errors = '\n'.join(f"Error: {message}" for message in self.errors)
            raise CompilationError(f"Compilation failed:\n{errors}")
        return '\n'.join(self.output)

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

    def error(self, message, node=None):
        """
        Record a compilation error and print it to stderr.

        Parameters:
            message (str): The error message.
            node (c_ast.Node): The node that caused the error, if known.
        """
        if node is not None and node.coord:
            message = f"{message} (line {node.coord.line})"
        self.errors.append(message)
        print(f"Error: {message}", file=sys.stderr)

    def warning(self, message):
        """
        Record a compilation warning and print it to stderr.

        Parameters:
            message (str): The warning message.
        """
        self.warnings.append(message)
        print(f"Warning: {message}", file=sys.stderr)

    def generic_visit(self, node):
        """Reject AST nodes that have no visit method."""
        self.error(f"Unsupported node type '{type(node).__name__}'", node)

    # Information for tools that follow the running program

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
        function = self.current_function or ''
        known = {**self.trace.variables[''], **self.trace.variables.get(function, {})}
        self.trace.steps.append({
            'line': node.coord.line,
            'kind': kind,
            'text': c_generator.CGenerator().visit(node) if text is None else text,
            'function': function,
            'variables': [variable.name for scope in self.scopes for variable in scope.values()
                          if variable.name in known]
        })
        self.emit(f'{len(self.trace.steps) - 1} V.STEP')

    def compile_condition(self, node):
        """Compile the condition of a loop."""
        self.emit_step(node, 'condition')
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
        if isinstance(node, (c_ast.UnaryOp, c_ast.Cast)):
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
            self.trace.add_index(self.current_function or '', variable.name, dimension,
                                 self.number_names(node.subscript, True))

    def note_source(self, target, value):
        """Record which variables the new value of a variable is computed from."""
        if self.trace is not None:
            self.trace.add_source(self.current_function or '', target, self.number_names(value))

    # Names and types

    def lookup_variable(self, name):
        """Return the innermost variable with the given C name, or None."""
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def new_name(self, name):
        """Return a name for generated code. '$' keeps renamed variables apart from C names."""
        unique_name, count = name, 1
        while unique_name in self.used_names:
            count += 1
            unique_name = f'{name}${count}'
        self.used_names.add(unique_name)
        return unique_name

    def declare_variable(self, name, var_type):
        """
        Add a variable to the current scope and emit or schedule its declaration.

        Parameters:
            name (str): The C name of the variable.
            var_type (str or tuple): The type of the variable.

        Returns:
            Variable: The new variable.
        """
        variable = Variable(self.new_name(name), var_type)
        self.scopes[-1][name] = variable
        if self.current_function is None:
            self.emit(f'VAR {variable.name}')
        else:
            # Declared at the start of the function: struixLang blocks have their own
            # scopes, which do not match C scopes (e.g. between the cases of a switch)
            self.local_names.append(variable.name)
        if self.trace is not None and name not in ('switch', 'case'):  # Helpers of visit_Switch
            self.trace.variables.setdefault(self.current_function or '', {})[variable.name] = {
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
        if isinstance(type_node, (c_ast.TypeDecl, c_ast.Typename)):
            return self.get_type(type_node.type)
        if isinstance(type_node, c_ast.IdentifierType):
            if 'float' in type_node.names or 'double' in type_node.names:
                return 'float'
            return 'void' if type_node.names == ['void'] else 'int'
        if isinstance(type_node, c_ast.PtrDecl):
            return ('pointer', self.element_type(type_node.type))
        if isinstance(type_node, c_ast.ArrayDecl):
            size = None if type_node.dim is None else self.evaluate_constant(type_node.dim)
            return ('array', self.element_type(type_node.type), size)
        self.error(f"Unsupported node type '{type(type_node).__name__}'", type_node)
        return None

    def element_type(self, type_node):
        """Determine the element type of an array or pointer, keeping 'char' apart from 'int'."""
        names = getattr(getattr(type_node, 'type', None), 'names', [])
        return 'char' if 'char' in names else self.get_type(type_node)

    @staticmethod
    def is_reference(value_type):
        """Tell whether a type is an array or a pointer."""
        return isinstance(value_type, tuple)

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
            return variable.type if variable else None
        if isinstance(node, c_ast.ArrayRef):
            array_type = self.type_of(node.name)
            if self.is_text(array_type):
                return 'int'
            return array_type[1] if self.is_reference(array_type) else None
        if isinstance(node, c_ast.FuncCall):
            function = self.functions.get(getattr(node.name, 'name', None))
            return function.return_type if function else None
        if isinstance(node, c_ast.Assignment):
            return self.type_of(node.lvalue)
        if isinstance(node, c_ast.Cast):
            return self.get_type(node.to_type)
        if isinstance(node, c_ast.ExprList):
            return self.type_of(node.exprs[-1])
        if isinstance(node, c_ast.UnaryOp):
            if node.op == '!':
                return 'bool'
            operand_type = self.type_of(node.expr)
            return 'int' if operand_type == 'bool' else operand_type
        if isinstance(node, c_ast.BinaryOp):
            if node.op in COMPARISONS or node.op in ('&&', '||'):
                return 'bool'
            if node.op in INTEGER_OPERATORS:
                return 'int'
            return self.common_type(self.type_of(node.left), self.type_of(node.right))
        if isinstance(node, c_ast.TernaryOp):
            return self.common_type(self.type_of(node.iftrue), self.type_of(node.iffalse))
        return None

    def common_type(self, left, right):
        """Return the type that C converts two operands to, or None if it is unknown."""
        if self.is_reference(left):
            return left
        if self.is_reference(right):
            return right
        if 'float' in (left, right):
            return 'float'
        if left == right == 'void':
            return 'void'
        return None if None in (left, right) else 'int'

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
            if self.is_text(to_type):
                self.emit('TOCHARS')  # The value comes from a struixLang word
        elif self.is_reference(from_type) != self.is_reference(to_type) and not self.is_null(node):
            self.error("Conversion between pointers and numbers is not supported", node)
        elif from_type == 'void':
            self.error("Value of a void expression used", node)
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
        if isinstance(node, c_ast.UnaryOp) and node.op in ('-', '+', '~'):
            value = self.evaluate_constant(node.expr)
            return {'-': -value, '+': value, '~': ~value}[node.op]
        if isinstance(node, c_ast.BinaryOp) and node.op in ('+', '-', '*'):
            left, right = self.evaluate_constant(node.left), self.evaluate_constant(node.right)
            return {'+': left + right, '-': left - right, '*': left * right}[node.op]
        self.error("Array sizes and case values must be constant integers", node)
        return 0

    # Declarations and functions

    def visit_FileAST(self, node):
        """
        Visit the root of the AST, processing all top-level declarations.

        Parameters:
            node (c_ast.FileAST): The root AST node.
        """
        self.emit("IMPORT struixCC")
        for ext in node.ext:
            if isinstance(ext, c_ast.FuncDef):
                self.register_function(ext.decl, True)
            elif isinstance(ext, c_ast.Decl) and isinstance(ext.type, c_ast.FuncDecl):
                self.register_function(ext, False)
        # Declaring the functions first allows recursion and calls in any order
        for name, function in self.functions.items():
            if function.is_defined:
                self.emit(f'DECLARE {name}')
        for ext in node.ext:
            self.visit(ext)

    def register_function(self, decl, is_defined):
        """
        Record the signature of a function.

        Parameters:
            decl (c_ast.Decl): The declaration of the function.
            is_defined (bool): Whether the declaration belongs to a definition.
        """
        name = decl.name
        known = self.functions.get(name)
        if name in RESERVED_WORDS:
            self.error(f"Function name '{name}' is a struixLang word", decl)
        if is_defined and known and known.is_defined:
            self.error(f"Function '{name}' is already defined", decl)
        args = decl.type.args
        if args is None:
            param_types = [] if is_defined else None
        else:
            if any(not isinstance(param, (c_ast.Decl, c_ast.Typename)) for param in args.params):
                self.error(f"Unsupported parameters of function '{name}'", decl)
                return
            param_types = [self.get_type(param.type) for param in args.params]
            if param_types == ['void']:
                param_types = []
        is_defined = is_defined or bool(known and known.is_defined)
        if param_types is None and known:
            param_types = known.param_types
        self.functions[name] = Function(self.get_type(decl.type.type), param_types, is_defined)
        self.used_names.add(name)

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
        self.scopes.append({})

        parameters = []
        if function.param_types:
            for param, param_type in zip(node.decl.type.args.params, function.param_types):
                if not param.name:
                    self.error(f"Missing parameter name in function '{func_name}'", node)
                    continue
                if param.name in self.scopes[-1]:
                    self.error(f"Parameter '{param.name}' is already declared", node)
                parameters.append(self.declare_variable(param.name, param_type).name)
                if self.trace is not None:
                    self.trace.variables[func_name][parameters[-1]]['parameter'] = True

        # The parameters share the scope of the function body
        outer_output, self.output = self.output, []
        self.emit_step(node, 'call', func_name)
        for stmt in node.body.block_items or []:
            self.visit_statement(stmt)
        body, self.output = self.output, outer_output

        self.emit(f'DEF {func_name}')
        for name in self.local_names:
            self.emit(f'VAR {name}')
        for name in reversed(parameters):
            self.emit(f'{name} PARAM')
        self.output += body
        if not (node.body.block_items and isinstance(node.body.block_items[-1], c_ast.Return)):
            self.emit('0 RETURN')  # Reached at the end of void functions and main
        self.emit('END')

        self.scopes.pop()
        self.current_function = None
        self.used_names = outer_names

    def find_declarations(self, node):
        """Map the names of all variables declared inside a node to their last line."""
        lines = {}
        for _, child in node.children():
            if isinstance(child, c_ast.Decl) and child.name and child.coord:
                lines[child.name] = child.coord.line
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
        var_type = self.get_type(node.type)
        if var_type is None:
            return
        name = node.name
        if var_type == 'void':
            self.error(f"Variable '{name}' has type void", node)
        if 'extern' in node.storage or ('static' in node.storage and self.current_function):
            self.error(f"Storage class of variable '{name}' is not supported", node)
        if name in self.scopes[-1] or (self.current_function is None and name in self.functions):
            self.error(f"Variable '{name}' is already declared in this scope", node)

        if var_type[0] == 'array':
            if var_type[2] is None and self.is_string(node.init) and var_type[1] == 'char':
                var_type = ('array', 'char', len(self.string_values(node.init)))
            elif var_type[2] is None and isinstance(node.init, c_ast.InitList):
                var_type = ('array', var_type[1], len(node.init.exprs))
            zeros = self.zero_array(var_type, node)
            variable = self.declare_variable(name, var_type)
            # The list is part of the program, so each call needs its own copy
            self.emit(f'{zeros} COPY {variable.name} SWAP STORE')
            if node.init:
                self.initialize_array(var_type, node.init, lambda: self.emit(f'{variable.name} FETCH'))
            return

        variable = self.declare_variable(name, var_type)
        if isinstance(node.init, c_ast.InitList):
            self.error(f"Unsupported initializer for variable '{name}'", node)
        elif node.init:
            self.visit_converted(node.init, var_type)
            self.emit(f'{variable.name} SWAP STORE')
            self.note_source(variable.name, node.init)
        elif self.current_function is None:
            self.emit(f"{'0.0' if var_type == 'float' else '0'} {variable.name} SWAP STORE")

    def zero_array(self, array_type, node):
        """
        Return a list literal for a zero-filled array.

        Parameters:
            array_type (tuple): The type of the array.
            node (c_ast.Node): The declaration, for error messages.
        """
        _, element_type, size = array_type
        if size is None or size < 1:
            self.error("Array size must be a positive constant integer", node)
            return '[ ]'
        if element_type is not None and element_type[0] == 'array':
            element = self.zero_array(element_type, node)
        else:
            element = '0.0' if element_type == 'float' else '0'
        return f"[ {' '.join([element] * size)} ]"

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
        for index, expr in enumerate(init.exprs):
            if self.is_reference(element_type) and element_type[0] == 'array':
                def fetch_element(index=index):
                    fetch_array()
                    self.emit(f'{index} ITEM')
                self.initialize_array(element_type, expr, fetch_element)
            else:
                self.visit_converted(expr, element_type)
                fetch_array()
                self.emit(f'{index} STORE_ITEM DROP')

    def visit_FuncCall(self, node):
        """
        Visit a function call node and compile it.

        Functions without a definition or prototype are assumed to be struixLang words.

        Parameters:
            node (c_ast.FuncCall): The function call node.
        """
        if not isinstance(node.name, c_ast.ID):
            self.error("Function pointers are not supported", node)
            return
        func_name = node.name.name
        if self.lookup_variable(func_name) or func_name in RESERVED_WORDS:
            self.error(f"'{func_name}' is not a function", node)
        args = node.args.exprs if node.args else []
        function = self.functions.get(func_name)
        param_types = function.param_types if function else None
        if param_types is None:
            param_types = [None] * len(args)
        elif len(param_types) != len(args):
            self.error(f"Function '{func_name}' expects {len(param_types)} argument(s), got {len(args)}", node)
        is_external = not (function and function.is_defined)
        if self.trace is not None and func_name == self.current_function:
            # A recursive call assigns to the parameters. They are declared before all other variables.
            for name, arg in zip(list(self.trace.variables.get(func_name, {}))[:len(param_types)], args):
                self.note_source(name, arg)
        for arg, param_type in zip(args, param_types):
            if is_external and self.is_string(arg) and self.is_plain_string(arg.value):
                self.emit(arg.value)
                continue
            # A string from a struixLang word goes to another such word as it is
            is_word_string = is_external and self.type_of(arg) is None and self.is_text(param_type)
            self.visit_converted(arg, None if is_word_string else param_type)
            if is_external and self.is_text(self.type_of(arg)):
                self.emit('TOSTR')
        self.emit(func_name)
        if is_external and function and self.is_text(function.return_type):
            self.emit('TOCHARS')

    def visit_Return(self, node):
        """
        Visit a return statement node and compile it.

        Parameters:
            node (c_ast.Return): The return statement node.
        """
        if node.expr:
            return_type = self.functions[self.current_function].return_type
            self.visit_converted(node.expr, None if return_type == 'void' else return_type)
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
                                   c_ast.EmptyStatement, c_ast.Pragma)):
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
            function = self.functions.get(getattr(node.name, 'name', None))
            if function and function.is_defined:  # Other words may not leave a value
                self.emit('DROP')
        elif isinstance(node, (c_ast.BinaryOp, c_ast.UnaryOp, c_ast.TernaryOp,
                               c_ast.Constant, c_ast.ID, c_ast.ArrayRef)):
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
        if keep_value:
            self.emit('DUP')
        if isinstance(node.lvalue, c_ast.ArrayRef):
            self.note_subscript(node.lvalue)
            self.visit(node.lvalue.name)
            self.visit(node.lvalue.subscript)
            self.emit('STORE_ITEM DROP')
        elif isinstance(node.lvalue, c_ast.ID):
            name = self.variable_name(node.lvalue)
            self.emit(f'{name} SWAP STORE')
            self.note_source(name, node.rvalue)

    def check_target(self, node, usage):
        """
        Report an error if a node cannot be assigned to.

        Parameters:
            node (c_ast.Node): The target of the assignment.
            usage (str): The kind of usage, for the error message.

        Returns:
            str, tuple or None: The type of the target.
        """
        if isinstance(node, (c_ast.ID, c_ast.ArrayRef)):
            target_type = self.type_of(node)
            if self.is_reference(target_type) and target_type[0] == 'array':
                self.error(f"Unsupported {usage} an array", node)
            return target_type
        is_dereference = isinstance(node, c_ast.UnaryOp) and node.op == '*'
        kind = 'pointer dereference' if is_dereference else type(node).__name__
        self.error(f"Unsupported {usage} {kind}", node)
        return None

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
            self.emit(BINARY_OPERATORS[op])
            self.convert(result_type, target_type, operand)

        if isinstance(target, c_ast.ID):
            name = self.variable_name(target)
            self.emit(f'{name} FETCH')
            if keep == 'old':
                self.emit('DUP')
            compute()
            if keep == 'new':
                self.emit('DUP')
            self.emit(f'{name} SWAP STORE')
        elif isinstance(target, c_ast.ArrayRef):
            # Array and index are evaluated once, then kept on the stack
            self.note_subscript(target)
            self.visit(target.name)
            self.visit(target.subscript)
            if keep == 'old':
                self.emit('OVER OVER ITEM ROT ROT')
            elif keep == 'new':
                self.emit('OVER OVER')
            self.emit('OVER OVER ITEM')
            compute()
            self.emit('ROT ROT STORE_ITEM DROP')
            if keep == 'new':
                self.emit('ITEM')

    # Expressions

    def variable_name(self, node):
        """
        Return the generated name of the variable an identifier refers to.

        Parameters:
            node (c_ast.ID): The identifier node.
        """
        variable = self.lookup_variable(node.name)
        if variable:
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
        self.emit(f'{self.variable_name(node)} FETCH')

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
            values = self.decode_characters(text[1:-1])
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
                values += [ord(char) for char in plain] if len(text) == 1 else plain.encode('utf-8')
            elif simple in SIMPLE_ESCAPES:
                values.append(SIMPLE_ESCAPES[simple])
            else:
                return None
        return values if all(0 <= value <= 255 for value in values) or len(text) == 1 else None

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
            self.emit(f"[ {' '.join(map(str, self.string_values(node)))} ]")
        else:
            self.emit(repr(self.constant_value(node)))

    def visit_ArrayRef(self, node):
        """
        Visit an array reference node and compile it.

        Parameters:
            node (c_ast.ArrayRef): The array reference node.
        """
        self.note_subscript(node)
        self.visit(node.name)
        self.visit(node.subscript)
        self.emit('ITEM')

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
        elif self.is_reference(left_type) or self.is_reference(right_type):
            kind = 'comparison' if op in COMPARISONS else 'arithmetic'
            self.error(f"Pointer {kind} not supported", right)
        elif 'void' in (left_type, right_type):
            self.error("Value of a void expression used", right)
        elif op in INTEGER_OPERATORS and 'float' in (left_type, right_type):
            self.error(f"Operator '{op}' needs integer operands", right)
        elif op in ('/', '%') and isinstance(right, c_ast.Constant) and right_type == 'int' \
                and self.constant_value(right) == 0:
            self.error("Division by zero", right)

    def visit_BinaryOp(self, node):
        """
        Visit a binary operation node and compile it.

        Parameters:
            node (c_ast.BinaryOp): The binary operation node.
        """
        if node.op in ('&&', '||'):
            # The right operand is only evaluated if the left one does not decide the result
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
        if self.trace is not None and node.op in ('<', '<=', '>', '>='):
            low, high = (node.left, node.right) if node.op[0] == '<' else (node.right, node.left)
            if isinstance(low, c_ast.ID) and isinstance(high, c_ast.ID):
                for names in zip(self.number_names(low), self.number_names(high)):
                    self.trace.add_range(self.current_function or '', *names)
        self.visit(node.left)
        self.visit(node.right)
        self.emit(BINARY_OPERATORS.get(node.op, node.op))

    def visit_condition(self, node):
        """Compile an expression and reduce its value to a boolean."""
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
            self.visit(node.expr)
            self.emit('NOT')
        elif op in ('-', '+', '~'):
            operand_type = self.type_of(node.expr)
            if self.is_reference(operand_type):
                self.error("Pointer arithmetic not supported", node)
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
        else:
            self.error(f"Unsupported unary operator '{op}'", node)
            if op in ('*', '&'):
                self.visit(node.expr)  # Report errors in the operand as well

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
    """Compile a C file from the command line, and optionally run the result."""
    parser = argparse.ArgumentParser(description="Compile a subset of C to struixLang.")
    parser.add_argument('file', help="the C source file")
    parser.add_argument('-o', '--output', help="the struixLang file to write")
    parser.add_argument('-x', '--execute', action='store_true', help="run the program")
    args = parser.parse_args()

    compiler = StruixCC()
    try:
        with open(args.file, encoding='utf-8') as source:
            code = compiler.compile(source.read()) + '\n'
    except OSError as e:
        sys.exit(f"Error: {e}")
    except CompilationError:
        sys.exit(1)  # The errors have already been printed

    # Functions only run when they are called, so the program has to call main
    main_function = compiler.functions.get('main')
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
