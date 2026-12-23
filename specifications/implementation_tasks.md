# struixLang Implementation Tasks

This document outlines the detailed implementation tasks derived from the project specifications, organized by priority and optimized for minimal friction and blocker resolution.

## Shipped

### Header File Support (Foundation for struixC)
struixCC preprocesses `#include` with standard and user headers, shares declarations from headers, tells prototypes
from definitions and compiles programs of several files. See [the guide](../docs/struixCC.md) and
`src/tests/test_includes.py`.

### struixViz Core
[struixViz](https://github.com/sayak-brm/struixViz), a separate repository, runs a C program through struixCC and makes
a web page that steps through it: line highlighting, variables, arrays and the call stack, with play, pause, speed,
restart and step backward. It records the run first and then replays it.

Not yet covered by struixViz: structs, pointers, `malloc` and `scanf`, and so the display of memory allocations.

## Medium Priority Tasks (Incremental Enhancements)

### Language Features (Building on Existing Code)
- **Expand struixLang with new data types** - complex numbers and user-defined types
- **Implement enhanced control structures** - SWITCH statement and FOREACH loop
- **Add exception handling** - try-catch blocks and custom exception types
- **Implement object-oriented features** - classes, objects, inheritance, and polymorphism

### Compiler Extensions (Extending Existing Functionality)
- **Extend struixC compiler with additional C features** - long integers, doubles, enums, pointers, structs, unions
- **Improve error handling in struixC** - detailed error messages, warnings, linting, and static analysis

### Library Expansions (Adding to Existing Systems)
- **Expand sxlibs with new libraries** - enhanced math, string manipulation, file system operations

### struixViz UI (Building on Core)
- **Build interactive code editor** - with syntax highlighting, autocomplete, and inline error detection for C code
- **Implement visual debugging tools** - hover variable inspection, call stack visualization, and watch expressions
- **Add breakpoint and step execution controls** - pause/resume at specific points, step forward/backward
- **Implement control flow diagrams** - automatic flowchart generation for branching logic, loops, and function calls

## Low Priority Tasks (Advanced Features & Optimizations)

### Performance & Optimization
- **Develop bytecode compilation for struixLang** - to improve execution performance
- **Implement garbage collection and reference counting** - for automatic memory management
- **Optimize struixC code generation** - efficient stack usage, function inlining, and AST processing enhancements

### Advanced Libraries
- **Add networking capabilities** - HTTP client/server and WebSocket support
- **Implement database connectivity** - drivers for SQLite, MySQL, PostgreSQL with ORM-like functionality

### Advanced struixViz Features
- **Add advanced debugging features** - conditional breakpoints, watchpoints, and event-driven breakpoints
- **Implement performance analysis tools** - execution time tracking, memory usage graphs, and profiling metrics
- **Add visual memory management** - heap/stack visualization and garbage collection display

## Implementation Strategy

1. **Move to language enhancements** - Easier incremental improvements to existing struixLang code
2. **Extend compiler and libraries** - Building on existing struixC and sxlibs functionality
3. **Add advanced features** - Complex optimizations and new capabilities last

This ordering ensures easier tasks come before complex ones. Header file support and the struixViz core, the earlier
foundations, have shipped.