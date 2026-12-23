# struixCC Coding Guide

## Table of Contents

- [Introduction](#introduction)
- [Getting Started](#getting-started)
  - [Installation](#installation)
  - [Compiling C Code to struixLang](#compiling-c-code-to-struixlang)
- [Supported Features](#supported-features)
  - [Data Types](#data-types)
  - [Variables and Declarations](#variables-and-declarations)
  - [Operators](#operators)
  - [Control Structures](#control-structures)
  - [Functions](#functions)
  - [Arrays](#arrays)
  - [Pointers](#pointers)
  - [Dynamic Memory](#dynamic-memory)
  - [Structs](#structs)
  - [Strings](#strings)
  - [Preprocessor and Headers](#preprocessor-and-headers)
  - [Several Files](#several-files)
  - [struixLang Words](#struixlang-words)
- [Limitations and Differences from Standard C](#limitations-and-differences-from-standard-c)
  - [Unsupported Features](#unsupported-features)
  - [Scoping and Variable Lifetime](#scoping-and-variable-lifetime)
  - [Standard Libraries](#standard-libraries)
- [Helpful Features and Tips](#helpful-features-and-tips)
  - [Debugging](#debugging)
  - [Optimizing Code](#optimizing-code)
  - [Working with Arrays](#working-with-arrays)
  - [Control Flow Constructs](#control-flow-constructs)
- [Examples](#examples)
  - [Hello, World!](#hello-world)
  - [Factorial Function](#factorial-function)
  - [Array Manipulation](#array-manipulation)
  - [Control Flow Example](#control-flow-example)
- [Conclusion](#conclusion)

---

## Introduction

**struixCC** is a compiler that translates a subset of the C programming language into **struixLang**, a stack-based programming language. struixCC allows developers to write code using familiar C syntax and compiles it into struixLang code, which can then be executed within the struixLang interpreter.

This guide provides an overview of struixCC, including supported features, limitations, and helpful tips for programmers. It aims to assist developers in effectively using struixCC to write and compile C code for execution in the struixLang environment.

---

## Getting Started

### Installation

To use struixCC, ensure you have the following prerequisites:

- **Python 3.x**: struixCC is implemented in Python and requires Python 3.x.
- **Requirements**: Install necessary dependencies using `pip`:

  ```bash
  pip install -r requirements.txt
  ```

- **struixLang Interpreter**: The interpreter for executing compiled struixLang code.

### Compiling C Code to struixLang

1. **Write Your C Code**: Create a C source file (`example.c`) using the supported features of struixC.

2. **Compile Using struixCC**:

   Run the struixCC compiler to translate your C code into struixLang code:

   ```bash
   python struixCC.py example.c -o example.sx
   ```

   This command generates an output file `example.sx` containing the equivalent struixLang code.

3. **Run the struixLang Code**:

   Use the struixLang interpreter to execute the compiled code:

   ```bash
   python struixTerp.py example.sx
   ```

   The compiled program calls `main` and prints the value that it returns.

To compile and run in one step, use `python struixCC.py -x example.c`.

A program can have several files, and `-I` adds a folder to search for headers:

```bash
python struixCC.py main.c utils.c -I include -x
```

---

## Supported Features

struixCC supports a subset of the C programming language. Below are the key features and constructs that you can use.

### Data Types

- **Integers**: `int`
- **Floating-Point Numbers**: `float`
- **Characters**: `char`
- **Booleans**: `_Bool`, or `bool` with `<stdbool.h>`
- **Type Names**: `typedef` for all supported types

### Variables and Declarations

- **Variable Declarations**:

  ```c
  int x;
  float y;
  char c;
  ```

- **Initialization**:

  ```c
  int x = 10;
  float y = 3.14;
  char c = 'A';
  ```

- **Assignments**:

  ```c
  x = 5;
  y = x + 2.5;
  ```

### Operators

- **Arithmetic Operators**:

  - Addition: `+`
  - Subtraction: `-`
  - Multiplication: `*`
  - Division: `/`
  - Modulus: `%`

- **Increment and Decrement**:

  - Increment: `++x`, `x++`
  - Decrement: `--x`, `x--`

- **Relational Operators**:

  - Equal to: `==`
  - Not equal to: `!=`
  - Greater than: `>`
  - Less than: `<`
  - Greater than or equal to: `>=`
  - Less than or equal to: `<=`

- **Logical Operators**:

  - Logical AND: `&&`
  - Logical OR: `||`
  - Logical NOT: `!`

- **Bitwise Operators**:

  - AND: `&`
  - OR: `|`
  - XOR: `^`
  - NOT: `~`
  - Left shift: `<<`
  - Right shift: `>>`

- **Assignment Operators**:

  - Simple assignment: `=`
  - Compound assignments: `+=`, `-=`, `*=`, `/=`, `%=`, `<<=`, `>>=`, `&=`, `|=`, `^=`

- **Other Operators**: `condition ? a : b`, the comma operator, and casts between number types

Integer division and remainder truncate toward zero. `&&` and `||` evaluate their right operand only if it is needed.
A value is converted to the type of the variable, parameter or function result that receives it.

### Control Structures

- **Conditional Statements**:

  - `if` statement:

    ```c
    if (condition) {
      // Code block
    }
    ```

  - `if-else` statement:

    ```c
    if (condition) {
      // Code block
    } else {
      // Code block
    }
    ```

  - `switch` statement:

    ```c
    switch (variable) {
      case value1:
        // Code block
        break;
      case value2:
        // Code block
        break;
      default:
        // Code block
    }
    ```

- **Switch Statements**:

  ```c
  switch (variable) {
      case value1:
          // Code block
          break;  // Terminates the case
      case value2:
          // Code block
          break;  // Terminates the case
      default:
          // Default code block
          break;  // Terminates the switch
  }
  ```

  Switch statements are supported with `break` statements terminating cases effectively:

  - When a `break` is encountered, remaining cases are skipped.
  - The `default` block is executed only if no prior case matched.

- **Loops**:

  - `for` loop:

    ```c
    for (initialization; condition; increment) {
      // Code block
      if (break_condition) {
        break;  // Terminates the loop
      }
    }
    ```

  - `while` loop:

    ```c
    while (condition) {
      // Code block
      if (break_condition) {
        break;  // Terminates the loop
      }
    }
    ```

  - `do-while` loop:

    ```c
    do {
      // Code block
      if (break_condition) {
        break;  // Terminates the loop
      }
    } while (condition);
    ```

### Functions

- **Function Definitions**:

  ```c
  return_type function_name(parameter_list) {
    // Code block
    return value;
  }
  ```

- **Function Calls**:

  ```c
  function_name(arguments);
  ```

- **Main Function**:

  The entry point of the program should be a `main` function:

  ```c
  int main() {
    // Code block
    return 0;
  }
  ```

### Arrays

- **Array Declarations**:

  ```c
  int arr[10];
  float matrix[5][5];
  ```

- **Array Initialization**:

  ```c
  int arr[3] = {1, 2, 3};
  ```

- **Accessing Elements**:

  ```c
  arr[0] = 10;
  int x = arr[2];
  ```

Each access is checked. These mistakes stop the program with an error that names the C line:

| Mistake | Message |
| --- | --- |
| An index outside the array, also in one row of a matrix | `Index 3 is outside 'arr', which has elements 0 to 2 (example.c, line 5)` |
| Use of a local array after its function has returned | `'arr' no longer exists, as its function has returned` |
| Use of a variable or element that has no value yet | `Variable 'x' is used before it has a value` |
| Use of a null pointer | `Null pointer used` |
| A change to a string constant, as in `char *s = "ab"; s[0] = 'x';` | `A string constant cannot be changed` |

Global arrays start at zero. If an array has an initializer list, the elements that are not in the list are zero.

### Pointers

`&` and `*`, arithmetic, comparison, pointers to pointers and pointers to the rows of a matrix work as in C:

```c
void swap(int *a, int *b) { int t = *a; *a = *b; *b = t; }

int length(char *s) {
  char *start = s;
  while (*s) s++;
  return s - start;
}
```

A pointer refers to a cell of an array, or to a variable. It is not a number, so mistakes give an error instead of a wrong value:

- Moving a pointer before the start or beyond the end of its array. The position directly after the last element is allowed, but has no value.
- Subtracting or ordering (`<`, `>`) pointers to different arrays. `==` and `!=` work for all pointers.
- Using a pointer to a local variable after its function has returned, or after the turn of the loop that declares it.
- Using a null pointer or a pointer without a value.

A `void *` can hold any pointer, but has to be converted back to the type of the memory. Converting between other pointer types, including `int *` and `long *`, or between pointers and numbers, is not supported. This includes viewing a number as bytes. The address of a whole array, as in `&arr`, is not supported either: use `arr` or `&arr[0]`.

### Dynamic Memory

`malloc`, `calloc` and `free` from `<stdlib.h>` work with or without a cast:

```c
int *numbers = malloc(n * sizeof(int));
double *zeros = calloc(n, sizeof *zeros);
free(numbers);
```

- The memory gets its type when its pointer is first converted from `void *`, as in both lines above. Using it with another type later is an error, and so is a size that is not a multiple of the size of the type.
- Memory from `malloc` has no values yet. Memory from `calloc` is zero.
- Use after `free`, a second `free`, and `free` of anything other than the start of allocated memory are errors. They name the line that allocated the memory. `free(NULL)` does nothing.
- If memory is not freed when the program ends, the command line prints a note with the lines that allocated it.
- `sizeof` gives the sizes of common 64-bit systems: 1 for `char`, 2 for `short`, 4 for `int` and `float`, 8 for `long`, `double` and pointers. The sizes do not limit the values: integers still do not overflow.

`realloc` is not available. Allocate new memory, copy the elements and free the old memory instead.

### Structs

```c
typedef struct { char name[8]; int age; } Person;

Person older(Person p) { p.age++; return p; }

int main() {
  Person people[2] = { {"Ada", 36}, {"Alan", 41} };
  Person copy = people[0];
  copy = older(copy);
  int *age = &people[1].age;
  return copy.age + *age;
}
```

- Members can be numbers, pointers, arrays and other structs. Structs can be in arrays and in memory from `malloc`.
- Assignment, parameters and results copy the struct. A pointer to a struct or member stays valid when the struct gets new values.
- Members of a local struct have no value until they are set. With an initializer list, the others are zero. Nested arrays and structs need their own braces, except in `{0}`.
- A pointer to a member cannot move to the next member.
- `sizeof` includes the padding of common 64-bit systems.

`p->x` is the member of the struct that `p` points to, and a struct can contain pointers to its own type. Lists and trees work as in C:

```c
struct Node { int value; struct Node *next; };

struct Node *push(struct Node *list, int value) {
  struct Node *node = malloc(sizeof *node);
  node->value = value;
  node->next = list;
  return node;
}

void free_all(struct Node *list) {
  while (list) {
    struct Node *next = list->next;
    free(list);
    list = next;
  }
}
```

The common mistake `free(list); list = list->next;` stops the program with `The memory allocated in example.c, line 4 has already been freed`.

Unions, bit-fields, anonymous members and initializers with names (`{.x = 1}`) are not supported.

### Strings

A string is a zero-terminated array of character codes, as in C:

```c
char *s = "Hello";
char name[] = "Bob";
int length = 0;
while (s[length]) length++;
```

Text is converted to a struixLang string when it is
passed to a [struixLang word](#struixlang-words), so `PRINT("Hello")` and `PRINT(s)` print the text. A string that a word returns is converted
when it is stored in a `char *` variable.

### Preprocessor and Headers

All directives of C99 work, including `#include`, `#define` with parameters, `#if`, `#error` and `#pragma once`.

- `#include "file.h"` searches the folder of the including file, then the `-I` folders in their order, then the built-in headers.
- `#include <file.h>` searches the `-I` folders, then the built-in headers.
- `--restrict-includes`, or `restrict_includes=True` in `StruixCC.compile`, is for programs that you do not trust. Headers then only come from the `-I` folders and the built-in headers, not from the folder of the program, and error messages do not show the folders. It does not limit time or memory.

Error messages name the file and the line, also for errors in headers. The built-in headers are:

| Header | Contents |
| --- | --- |
| `stdio.h` | `printf`, `scanf`, `putchar`, `puts`, `getchar`, `EOF` |
| `stdlib.h` | `malloc`, `calloc`, `free`, `abs`, `rand`, `srand`, `exit`, `RAND_MAX`, `EXIT_SUCCESS`, `EXIT_FAILURE` |
| `string.h` | `strlen`, `strcmp`, `strcpy`, `strcat` |
| `math.h` | `sqrt`, `pow`, `exp`, `log`, `log10`, `log2`, trigonometry, `fabs`, `fmod`, `floor`, `ceil`, `trunc`, `round`, `M_PI`, `M_E` |
| `limits.h` | `INT_MAX`, `INT_MIN` and the limits of the other integer types |
| `stdbool.h` | `bool`, `true`, `false` |
| `stddef.h` | `NULL`, `size_t`, `ptrdiff_t`. `stdio.h`, `stdlib.h` and `string.h` include it |

- Calling one of these functions without its header is an error that names the header.
- The compiler checks the arguments of `printf` against a constant format. A format in a variable is checked when the program runs. `%p`, `%n` and `%#o` are not supported.
- `scanf` takes the same conversions as `printf`, except for `%[`. `%f` and `%lf` both work for `float` and `double`. The program stops if an array is too small for `%s`.
- `strcpy` and `strcat` stop the program if the array is too small.
- `rand` gives the same numbers in each run, unless the program calls `srand`.
- A program can define its own function with the name of a library function, such as `strlen`.

### Several Files

Each file is compiled separately, and all files share their functions and global variables. A header declares what
other files can use:

```c
// utils.h
#pragma once
extern int calls;
int add(int a, int b);

// utils.c
#include "utils.h"
int calls = 0;
int add(int a, int b) { calls++; return a + b; }
```

- A declaration that does not match the definition, a second definition, and a call of a function from another file without a declaration are errors.
- `static` functions and variables belong to their file. With several files, the generated code renames them, e.g. `helper$2`.
- Calling a function that no file declares or defines is an error.

### struixLang Words

A C file can call struixLang words if it includes `<struix.h>`, directly or through its own headers:

```c
#include <struix.h>

int main() {
  PRINT("Hello");
  return RANDINT(1, 6);
}
```

- As for all headers, this only counts for the file that includes it. Each C file that calls words needs the header.
- The header has prototypes for the words with fixed types, such as `PRINT`, `RANDINT` and `STRCAT`. Other words, such as `INPUT`, can be called without a prototype.
- A word that you define in struixLang yourself needs a prototype in the C file. The compiler warns that it has to exist when the program runs.
- These words cannot be called from C, because they do not work like functions: `BITNOT`, `BREAK`, `BREAKABLE`, `CDIV`, `CMOD`, `CONST`, `CONTINUE`, `COPY`, `DECLARE`, `DECR`, `DEF`, `DOWHILE`, `DROP`, `DUP`, `END`, `FALSE`, `FETCH`, `FOR`, `FOREACH`, `IFELSE`, `IFFALSE`, `IFTRUE`, `IMPORT`, `INCR`, `ITEM`, `MAP`, `NEXT`, `NOT`, `OVER`, `PARAM`, `RETURN`, `ROT`, `RUN`, `STORE`, `STORE_ITEM`, `SWAP`, `TIMES`, `TOCHARS`, `TOFLOAT`, `TOINT`, `TOSTR`, `TRUE`, `VAR`, `WHILE`.
- Functions, variables and parameters can have the name of any word, with or without the header. The program's own name takes precedence, and the generated code renames it, e.g. `PRINT$2`.

---

## Limitations and Differences from Standard C

struixCC aims to provide a subset of C features suitable for compilation into struixLang. Below are the limitations and differences compared to standard C on GCC/Linux.

### Unsupported Features

- **Pointers**: Function pointers and conversions between pointer types are not supported. See [Pointers](#pointers).

- **Dynamic Memory Allocation**: `realloc` is not available. See [Dynamic Memory](#dynamic-memory).

- **Unions and Enums**: These are not implemented. See [Structs](#structs) for structs.

- **Integer Limits**: Integers have unlimited size and do not overflow, so `INT_MAX + 1` is larger than `INT_MAX`. `char`, `short`, `unsigned` and similar types behave like `int`.

- **Other Constructs**: `goto`, `static` local variables, and wide strings are not supported.

Unsupported code is a compilation error, wherever it appears in the program.

- **Variable-Length Arrays**: Arrays with sizes determined at runtime are not supported.

- **Variadic Functions**: A program can call `printf`, but cannot define functions with variable numbers of arguments.

- **Standard Library Functions**: Only the functions in [Preprocessor and Headers](#preprocessor-and-headers) are available.

### Scoping and Variable Lifetime

- **Global Variables**: Supported. They start at zero unless they are initialized.

- **Block Scope**: Variables declared inside blocks follow C scoping. The generated code renames a variable that shadows another one, e.g. `x$2`.

- **Recursion Depth**: Deep recursion fails with a Python recursion error. With `struixCC.py -x` or `struixTerp.py`, the limit is about 7000 nested calls for a simple function, about 3600 if the recursive call is inside one block (e.g. an `else` branch), and about 2400 if it is inside two. Python programs that use the interpreter directly keep Python's own limit, which is about 30 times lower.

- **Lifetime**: Each call has its own local variables, including recursive calls. An array inside a loop is a new one in each turn.

### Standard Libraries

- **Input/Output**: `printf`, `scanf`, `puts`, `putchar` and `getchar` are available. There is no file access.

- **struixLang Words**: A file that includes `<struix.h>` can also call [struixLang words](#struixlang-words) such as `PRINT`.

---

## Helpful Features and Tips

### Debugging

- **Generated Code**: Without `-o` or `-x`, the compiler prints the generated struixLang code.

- **Error Messages**: struixC provides basic error messages. Pay attention to compiler warnings and errors to identify issues.

- **Visualization**: [struixViz](https://github.com/sayak-brm/struixViz) steps through a C program and draws its variables and arrays. Other tools can do the same with `StruixCC().compile(code, trace=True)`, which emits `<number> V.STEP` before each statement and condition. The tool has to define the word `V.STEP`; `compiler.trace` describes the steps and variables.

### Optimizing Code

- **Simplify Expressions**: Since struixCC compiles C expressions into stack operations, simplifying expressions can result in more efficient code.

- **Avoid Deep Nesting**: Excessive nesting of control structures can make the generated code complex. Keep the code structure as flat as possible.

### Working with Arrays

- **Initialize Arrays**: Reading an element of a local array before it has a value is an error. Use `= {0}` to start with zeros.

- **Array Bounds**: The error for a wrong index names the array, its size and the C line.

### Control Flow Constructs

- **Switch Statements**: `switch` statements are supported, including fall-through, but the case values are compared one by one. For a large number of cases, consider alternative logic for efficiency.

- **Break and Continue**: `break` is supported within loops and switches, and `continue` within loops. In a `for` loop, `continue` still runs the step.

---

## Examples

### Hello, World

```c
#include <stdio.h>

int main() {
  printf("Hello, World!\n");
  return 0;
}
```

**Note:** After the output of the program, struixLang also prints the value that `main` returns.

### Factorial Function

```c
#include <stdio.h>

int factorial(int n) {
  int result = 1;
  int i;
  for (i = 1; i <= n; i++) {
    result = result * i;
  }
  return result;
}

int main() {
  int number = 5;
  int fact = factorial(number);
  printf("%d\n", fact);
  return 0;
}
```

### Array Manipulation

```c
int main() {
  int arr[5];
  int i;
  for (i = 0; i < 5; i++) {
    arr[i] = i * 2;
  }
  // Access and manipulate array elements
  return 0;
}
```

### Control Flow Example

```c
int main() {
  int x = 10;
  if (x > 5) {
    x = x + 1;
  } else {
    x = x - 1;
  }

  switch (x) {
    case 10:
      // Do something
      break;
    case 11:
      // Do something else
      break;
    default:
      // Default case
      break;
  }
  return 0;
}
```

---

## Conclusion

struixCC offers a way to write programs using familiar C syntax and compile them into struixLang for execution in a stack-based environment. While it supports many fundamental features of C, there are limitations to consider.

When working with struixCC:

- **Understand the Supported Features**: Be aware of what is supported to write compatible code.

- **Adapt to Limitations**: Modify your programming approach to accommodate unsupported features.

- **Use struixLang Features**: Include `<struix.h>` to call struixLang words for operations that the C headers do not offer.

This guide serves as a starting point for developers looking to use struixCC. By keeping the limitations and differences in mind, you can effectively write and compile code for the struixLang interpreter.

Happy coding with struixCC!
