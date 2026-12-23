## Changelog

---

### Restricted headers and words in struixCC (23/12/2026)

- `--restrict-includes`, or `restrict_includes=True` in `StruixCC.compile`, only allows headers from the `-I` folders and the built-in headers. It is for programs that are not trusted.
- C code can no longer call `MAP`, `FOREACH`, `INCR` and `DECR`. They need a code block or a variable, which C cannot pass.
- The requirement `pcpp` has a fixed version, as struixCC changes parts of it.

---

### Stricter pointer checks in struixCC (23/12/2026)

- Text and arrays that are passed to struixLang words, such as `PRINT`, are checked like all other memory: freed memory, characters without a value and a missing end of the text are errors.
- The first value of a global pointer can refer to an array or struct that is defined later or in another file.
- Pointers to numbers of different sizes, such as `int *` and `long *`, cannot be converted or compared. Messages use the names `short`, `long` and `double`.

---

### Linked structures in struixCC (23/12/2026)

- Added `->` and structs that contain pointers to their own type, for lists and trees.
- The errors for `.` and `->` suggest the other operator if it fits.

---

### Structs in struixCC (23/12/2026)

- Added `struct`: members of all supported types, nested structs, arrays of structs, initializer lists, `typedef struct`, and copies by assignment, parameters and results.
- Members without a value, and pointers that leave a member, are errors that name the C line.
- Files can share a struct from a header. The definitions have to match.

---

### Dynamic memory in struixCC (23/12/2026)

- Added `malloc`, `calloc`, `free` and `sizeof`.
- Use after `free`, a double `free`, a wrong pointer for `free`, and memory used with two types are errors that name the C line and the line that allocated the memory.
- Programs on the command line print a note about memory that they did not free.

---

### Pointers and scanf in struixCC (23/12/2026)

**Overview:**

- **struixCC:**
  - Added `&`, `*`, pointer arithmetic and comparison, pointers to pointers, and pointers to rows of a matrix.
  - Added `scanf`. Its arguments are checked against a constant format, like those of `printf`.
  - A pointer that leaves its array, pointers to different arrays that are subtracted or ordered, and pointers to variables that no longer exist are errors that name the C line.
- **struixLang:**
  - `getchar` shows printed text that does not end with a line break before it waits for input.

**Impact:**

- Conversions between different pointer types, such as `char *` to `int *`, are errors. Before, they were ignored.

---

### Checked memory for C arrays (23/12/2026)

**Overview:**

- **struixCC:**
  - Arrays are blocks of memory, and pointers refer to a cell of a block. Each access is checked, and errors name the C file and line. Errors of library functions, such as `strcpy`, name the line as well.
  - An index outside an array, a local array that no longer exists, a variable or element without a value, a null pointer and a change to a string constant are errors. Before, `a[-1]` was the last element, and local arrays started at zero.
  - A bubble sort of 100 numbers takes slightly less time than before.
- **struixLang:**
  - Added words for this memory. Their names start with `M.`, and struixMemory.py describes them. Words from the C library are now followed by the position in the C program.
  - Programs that run from the command line can have about 30 times as many nested calls. The error for too many calls no longer prints a long traceback.

**Impact:**

- C programs that read local variables or array elements without a value now stop.
- Tools that observe the words `ITEM` and `STORE_ITEM` in C programs need to observe `M.ITEM` and `M.PUT`.

---

### struixLang words in C need a header (23/12/2026)

**Overview:**

- **struixCC:**
  - A C file can only call struixLang words, such as `PRINT`, if it includes the new header `<struix.h>`, directly or through its own headers. Each file needs its own `#include`.
  - The header has prototypes for the words with fixed types, so their arguments are checked and converted.
  - Functions, variables and parameters can have the name of any struixLang word. The generated code renames them. Before, some names were rejected, and others replaced the word.
  - Calling a function that is not declared is an error, as in C11. Before, it was taken for a struixLang word.

**Impact:**

- Programs that call words need `#include <struix.h>`. Programs that only print can use `printf` or `puts` instead.
- Words that are defined outside the program and are not part of struixLang also need a prototype.

---

### Headers, several files and printf in struixCC (23/12/2026)

**Overview:**

- **struixCC:**
  - Added a preprocessor, based on `pcpp`: `#include`, macros, conditions and `#pragma once`. `-I` adds a folder for headers.
  - Programs can have several C files, as in `struixCC.py main.c utils.c`. They share functions and `extern` variables, and `static` names stay in their file.
  - Added `typedef`, `_Bool`, and `/` and `%` in constant expressions.
  - Array parameters are pointers, so they can be assigned to.
  - Added the headers `stdio.h`, `stdlib.h`, `string.h`, `math.h`, `limits.h`, `stdbool.h` and `stddef.h`, with `printf` and other common functions.
  - Declarations of a function or variable have to match. Before, the last one was used.
  - Calling a function that is declared but not defined gives a warning, as it has to be a struixLang word.
  - Error messages name the file. The same message is only shown once.
  - Strings of one character outside ASCII are encoded as UTF-8, like longer strings.

- **struixLang:**
  - Added words for the C library. Their names start with `C.`, such as `C.PRINTF`.

**Impact:**

- `pip install -r requirements.txt` is needed for the new requirement `pcpp`.
- `StruixCC.compile` accepts a file name and header folders. `StruixCC.compile_files` compiles several files.

---

### Hooks for tools that follow a running program (23/12/2026)

**Overview:**

- **struixCC:** `compile(code, trace=True)` marks each statement and condition with a `V.STEP` word and describes the steps and variables in `compiler.trace`. Without `trace`, the generated code is unchanged.
- **struixLang:** An `Observer` in `Terp.observer` is told about each word with its source position, and about the start and end of each user-defined word. `Terp.run` takes an optional source name for these positions.
- These hooks are used by [struixViz](https://github.com/sayak-brm/struixViz), which draws running programs.

---

### Working libraries, a command line and CI (23/12/2026)

**Overview:**

- **struixLang:**
  - Words and blocks take operands that they lack from the code that called them. Before, this was an error, so most library words failed.
  - Rewrote the library words that used their operands wrongly, including `+=` and the other operations on variables.
  - Mathematical, string, list, dictionary, random and time words need no permission for unsafe operations. They use the new word `PYCALL`, which only calls a fixed set of harmless functions. Words for files and networking still need permission.
  - `RAISE` no longer runs its error name and message as Python code, which bypassed the permission for unsafe operations. Names that are not built-in `Exception` classes give a `RuntimeError`.
  - `FOREACH` and `MAP` support `BREAK` and `CONTINUE`.
  - Operators work on the values themselves instead of their text. `-3 2 **` is 9, and `+` joins strings and lists.
  - Fixed strings that start with a space, triple-quoted strings that lost their first word, and comments at the end of a file.
  - `IMPORT` finds the libraries from any working directory, also on systems with case-sensitive file names.
  - The REPL works with Python 3.13.

- **Command line:**
  - Added `struixCC.py example.c -o example.sx`, `struixCC.py -x example.c` and `struixTerp.py example.sx`.

- **struixCC:**
  - An escape in a string constant no longer continues into the next constant, as in `"\x41" "B"`. Escapes above 255 are errors.
  - A string that a struixLang word returns can be passed directly to a word with a prototype.

- **Tests:**
  - Added tests for every library word and the command line, and a GitHub Actions workflow for Linux and Windows.
  - Removed the unused requirement `partpy`.

**Impact:**

- Operators no longer evaluate strings as code: `"1" "2" +` is `"12"`, not 3.
- `DICT_GET` takes the dictionary first and the key second, like `ITEM`.
- A bundled library takes precedence over one with the same name in the working directory.

---

### Real control flow in struixLang and correct C semantics in struixCC (23/12/2026)

**Overview:**

- **struixLang:**
  - `RETURN` now leaves the word at once, also from nested blocks and loops. Before, it did not exit anything. At top level it still leaves the value on the stack.
  - Added `BREAK`, `CONTINUE`, `FOR` and `BREAKABLE`.
  - A new word can call itself, and each recursive call keeps its own variable values. Added `DECLARE` for forward references.
  - Added `COPY`, `CDIV`, `CMOD`, `TOINT`, `TOFLOAT`, `TOSTR` and `TOCHARS`.
  - Fixed `PARAM` also taking values from outer scopes after it had found its argument.
  - Scopes are closed when a word fails, so the interpreter stays usable after an error.

- **struixCC:**
  - `return`, `break` and `continue` exit where they should. The flag variables are gone.
  - Added recursion, prototypes, global variables, block scopes, array initializers, multi-dimensional arrays, compound assignment, increments of array elements, assignments as expressions, the comma operator, `switch` fall-through and short-circuit `&&` and `||`.
  - Integer division and remainder truncate toward zero, and values are converted between `int` and `float`.
  - Character constants are integers.
  - Strings are zero-terminated arrays of character codes that can be indexed. They are converted when they are passed to struixLang words, so `PRINT("text")` still works.
  - Pointers can be compared with 0.
  - Comment markers inside strings are kept.
  - Unsupported code is always an error, also inside blocks. Before, it could be skipped with a warning.

- **Tests:**
  - The runner no longer stops at the first failure, which hid most of the test cases. It works from any directory and its exit code reports failures.

**Impact:**

- struixLang code that continued after `RETURN` inside a word now stops there.
- The new words `BREAK`, `CONTINUE`, `FOR`, `BREAKABLE`, `DECLARE`, `COPY`, `CDIV`, `CMOD`, `TOINT`, `TOFLOAT`, `TOSTR` and `TOCHARS` can no longer be names of constants, e.g. `CONST FOR 1`. struixCC also rejects them as function names.
- C code that assigned to undeclared variables no longer compiles.
- Recompile C programs: struixLang code generated by older versions of struixCC keeps its old flaws.

---

### Refined Immediate Word Handling and Unified Scope Management (27/11/2024)

**Overview:**

- **Immediate Word Behavior:**
  - Immediate word termination (`DEF`...`END`) is unified under the `END` keyword, deprecating the need for `IMMEND`. This simplification enables handling of both regular and immediate words seamlessly.

- **Scope Management:**
  - Introduced `newBlockScope` and `newAotScope` methods for consistent management of runtime and AOT workflows.
  - Replaced the legacy compile stack model with a unified scoped stack and dictionary structure.

- **Error Handling:**
  - Improved error reporting for undefined symbols or misuse of immediate words during runtime or preprocessing.

- **Removed Features:**
  - Removed `IMMEND` as `END` now handles all cases.

**Impact:**

- Enhanced predictability and reduced complexity for immediate word handling.
- Simplified syntax for users with the removal of `IMMEND`.
- Improved debugging and error tracking through refined error handling.

---

### Enhance struixLang functionality and refactor modules for clarity (23/11/2024)

**Overview:**

- **Control Structure Enhancements**:
  - Added `SET_BREAK_FLAG` and `RESET_BREAK_FLAG` functions in `control_ext.sxlib` to improve handling of breakable control structures.

- **Bug Fixes**:
  - Resolved issues with logical operations in `logic_ops.sxlib` for `NAND`, `NOR`, and `XOR`.

- **Lexer Optimization**:
  - Fixed and optimized lexer behavior in `struixLexer.py` to handle multiline strings and improve tokenization accuracy.

- **Compiler Improvements**:
  - Enhanced C-to-struixLang compiler (`struixCC.py`) with better handling of switch-case flows and break statements.

- **Testing and Tools**:
  - Introduced test cases and a test case runner to validate functionality.
  - Added a library listing tool (`src/tools/list_libs.py`) to facilitate easy management of struixLang libraries.

- **Refactoring**:
  - Performed a comprehensive refactor for improved readability, maintainability, and enhanced docstrings for better documentation.

**Impact**:

- Improved functionality and reliability for struixLang users.
- Streamlined the development and debugging processes with better tooling and documentation.

---

### Introduction of struixC: A Subset of C Compiling to struixLang (22/11/2024)

**Overview:**

- **Added `struixC.py`**, a compiler that translates a subset of the C programming language into **struixLang** code.
- Enables developers to write code using familiar **C syntax** and compile it into **struixLang**, leveraging its stack-based execution model.
- Facilitates the integration of C codebases with struixLang applications, enhancing code reusability and flexibility.

**Supported Features:**

- **Function Definitions and Calls:**
  - Supports defining functions in C and invoking them within the code.
  - Manages function parameters and local symbol tables.

- **Variables and Data Types:**
  - Supports basic data types: `int`, `float`, `char`.
  - Allows array declarations and initializations with constant sizes.
  - Maintains a symbol table to track variable names, types, and scopes.

- **Control Structures:**
  - **Conditional Statements:**
    - Supports `if`, `else`, and `switch` statements.
    - Converts `switch` statements into chained `IFELSE` constructs in struixLang.
  - **Loops:**
    - Supports `for`, `while`, and `do-while` loops.
    - Translates loops using `WHILE` and `DOWHILE` primitives in struixLang.

- **Operators:**
  - **Arithmetic Operators:** `+`, `-`, `*`, `/`, `%`.
  - **Relational Operators:** `==`, `!=`, `<`, `<=`, `>`, `>=`.
  - **Logical Operators:** `&&`, `||`, `!`.
  - **Bitwise Operators:** `&`, `|`, `^`, `~`, `<<`, `>>`.
  - **Increment and Decrement Operators:** `++`, `--`.
  - **Unary Operators:** Handles unary minus, logical NOT, and bitwise NOT.

- **Array Operations:**
  - Supports array element assignment and access.
  - Uses `STORE_ITEM` and `ITEM` primitives in struixLang for array manipulations.
  - Initializes arrays with default values and handles array size declarations.

- **Functionality Enhancements:**
  - **Operator Translation:** Maps C operators to corresponding struixLang primitives.
  - **Error and Warning Handling:** Provides meaningful messages during compilation.
  - **Symbol Table Management:** Keeps track of variables and their scopes for accurate code generation.

**Limitations:**

- **Unsupported Features:**
  - **Pointers:** Pointer arithmetic and dereferencing are not supported.
  - **Complex Data Types:** Structures (`struct`), unions, and enums are not implemented.
  - **Dynamic Memory Allocation:** Functions like `malloc` and `free` are not available.
  - **Variable Scoping:** Limited to function-level scope; no block-level scoping within functions.
  - **Standard Libraries:** Standard C libraries (e.g., `stdio.h`, `stdlib.h`) are not directly supported.

- **Error Handling:**
  - Compilation errors may be general; detailed syntax error reporting is limited.
  - Unsupported C constructs may generate warnings or be ignored.

**Implementation Details:**

- **Parser Integration:**
  - Utilizes **`pycparser`** to parse C code into an Abstract Syntax Tree (AST).
  - The AST nodes are visited to generate equivalent struixLang code.

- **Compiler Structure:**
  - Implements a `ToyLangCompiler` class that extends `c_ast.NodeVisitor`.
  - Contains methods to handle various AST node types, such as `FuncDef`, `Decl`, `Assignment`, `BinaryOp`, `UnaryOp`, `If`, `Switch`, `For`, `While`, and `DoWhile`.

- **Code Generation:**
  - Maintains an output list (`self.output`) to accumulate generated struixLang code.
  - Emits code by appending to the output list and joins them into a single string upon completion.
  - Handles variable storage and retrieval using `STORE` and `FETCH` primitives.

- **Control Flow Translation:**
  - **Conditional Statements:** Converts `if` and `else` blocks into `IFTRUE`, `IFFALSE`, and `IFELSE` constructs.
  - **Loops:** Translates loops into `WHILE` and `DOWHILE` primitives with condition and body blocks.
  - **Switch Statements:** Converts `switch` cases into chained `IFELSE` statements, evaluating cases sequentially.

- **Operator Handling:**
  - Translates C operators into struixLang equivalents, ensuring correct operator precedence and associativity.
  - Supports both unary and binary operations with appropriate stack manipulation.

**Testing and Examples:**

- **Example Program:**
  - Included an example C program demonstrating:
    - Array declaration and initialization.
    - Loop constructs (`for` loops).
    - Arithmetic operations and accumulation.
    - Function definition (`main` function) and return statements.

- **Compilation and Output:**
  - The compiler processes the example C code and outputs equivalent struixLang code.
  - The generated code can be executed in the struixLang interpreter to verify correctness.

---

### 21/11/2024: Restructuring, Code Cleanup, and New Features Added

- **Updated Documentation to Include New Primitives and Features**

  - **New Data Types:**
    - **Arrays**: Introduced arrays (implemented as lists) and explained how to use them with list operations.

  - **Added New Primitives:**

    - **Mathematical Operators:**
      - **BITNOT (`~`)**: Performs bitwise NOT on the top value of the stack.

    - **Unary Operators:**
      - **NEGATE**: Negates the top value of the stack.

        ```plaintext
        10 negate print  # Outputs -10
        ```

      - **INCR**: Increments the value of a variable.

        ```plaintext
        var a
        a = 5
        a incr
        a fetch print  # Outputs 6
        ```

      - **DECR**: Decrements the value of a variable.

        ```plaintext
        var a
        a = 5
        a decr
        a fetch print  # Outputs 4
        ```

    - **List Operations:**
      - **STORE_ITEM**: Stores a value in a list at a given index.

        ```plaintext
        [ 0 0 0 ] 1 99 store_item
        pstack  # Outputs [0, 99, 0]
        ```

  - **Enhanced Control Structures:**

    - **Detailed Explanations and Usage of:**
      - **IFTRUE**, **IFFALSE**, **IFELSE**
      - **TIMES**, **WHILE**, **DOWHILE**

    - **Added Examples:**
      - Demonstrated how to use control structures in various scenarios.

  - **Expanded Built-in Functions:**

    - **Mathematical Functions:**
      - **SIN**, **COS**, **TAN**, **LOG**, **EXP**

    - **Time and Date Functions:**
      - **CURRENT_TIME**, **SLEEP**, **FORMAT_TIME**

    - **Random Number Generation:**
      - **RANDOM**, **RANDINT**, **CHOICE**

    - **File Input/Output:**
      - **OPEN_FILE**, **READ_FILE**, **WRITE_FILE**, **CLOSE_FILE**

    - **Networking Functions:**
      - **HTTP_GET**, **HTTP_POST**

  - **Improved String Manipulation:**
    - Added functions like **STRCAT**, **STRLEN**, **SUBSTR** with usage examples.

  - **Enhanced Examples Section:**

    - **New Examples Added:**
      - **Factorial Calculation**: Demonstrated using loops and variables.
      - **Fibonacci Sequence**: Showed iterative calculation using variables and loops.
      - **File Reading**: Illustrated basic file I/O operations.

  - **Abstracted Implementation Details:**

    - Removed references to custom libraries and source code.
    - Focused on providing clear documentation on how to use the available words.
    - Simplified explanations to enhance understanding without unnecessary complexity.

  - **Organized Content for Clarity:**

    - Updated the **Table of Contents** to reflect new sections and features.
    - Reorganized sections for better flow and readability.
    - Ensured consistency in formatting and examples throughout the documentation.
