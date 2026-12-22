test_cases = [
    {
        "description": "Basic variable declaration and assignment",
        "code": r'''
        int main() {
            int a;
            a = 5;
            return a;
        }
        ''',
        "output": 5
    },
    {
        "description": "Arithmetic expressions with variables",
        "code": r'''
        int main() {
            int a = 5;
            int b = 10;
            int c = a + b * 2;
            return c;
        }
        ''',
        "output": 25
    },
    {
        "description": "If statement with else clause",
        "code": r'''
        int main() {
            int a = 5;
            int b;
            if (a > 0) {
                b = 1;
            } else {
                b = 2;
            }
            return b;
        }
        ''',
        "output": 1
    },
    {
        "description": "While loop summing numbers",
        "code": r'''
        int main() {
            int i = 0;
            int sum = 0;
            while (i < 5) {
                sum = sum + i;
                i = i + 1;
            }
            return sum;
        }
        ''',
        "output": 10
    },
    {
        "description": "Function call with two arguments",
        "code": r'''
        int add(int x, int y) {
            return x + y;
        }
        int main() {
            int result = add(5, 10);
            return result;
        }
        ''',
        "output": 15
    },
    {
        "description": "Switch statement with cases and break",
        "code": r'''
        int main() {
            int x = 2;
            int y;
            switch(x) {
                case 1:
                    y = 10;
                    break;
                case 2:
                    y = 20;
                    break;
                default:
                    y = 30;
                    break;
            }
            return y;
        }
        ''',
        "output": 20
    },
    {
        "description": "For loop summing numbers",
        "code": r'''
        int main() {
            int sum = 0;
            int i;
            for (i = 0; i < 5; i = i + 1) {
                sum = sum + i;
            }
            return sum;
        }
        ''',
        "output": 10
    },
    {
        "description": "Array usage and summation",
        "code": r'''
        int main() {
            int arr[3];
            arr[0] = 5;
            arr[1] = 10;
            arr[2] = 15;
            int sum = arr[0] + arr[1] + arr[2];
            return sum;
        }
        ''',
        "output": 30
    },
    {
        "description": "Post-increment operator",
        "code": r'''
        int main() {
            int a = 5;
            a++;
            return a;
        }
        ''',
        "output": 6
    },
    {
        "description": "Logical AND operator in if statement",
        "code": r'''
        int main() {
            int a = 5;
            int b = 10;
            int c;
            if (a < b && b > 0) {
                c = 1;
            } else {
                c = 0;
            }
            return c;
        }
        ''',
        "output": 1
    },
    {
        "description": "Bitwise AND operator",
        "code": r'''
        int main() {
            int a = 5;  // Binary: 0101
            int b = 3;  // Binary: 0011
            int c = a & b;  // Result: 0001
            return c;
        }
        ''',
        "output": 1
    },
    {
        "description": "Nested for loops",
        "code": r'''
        int main() {
            int i, j;
            int sum = 0;
            for (i = 0; i < 3; i++) {
                for (j = 0; j < 2; j++) {
                    sum = sum + i + j;
                }
            }
            return sum;
        }
        ''',
        "output": 9
    },
    {
        "description": "Do-while loop summing numbers",
        "code": r'''
        int main() {
            int i = 0;
            int sum = 0;
            do {
                sum = sum + i;
                i = i + 1;
            } while (i < 5);
            return sum;
        }
        ''',
        "output": 10
    },
    {
        "description": "Break statement in for loop",
        "code": r'''
        int main() {
            int i;
            int sum = 0;
            for (i = 0; i < 10; i++) {
                if (i == 5) {
                    break;
                }
                sum = sum + i;
            }
            return sum;
        }
        ''',
        "output": 10
    },
    {
        "description": "Continue statement in for loop",
        "code": r'''
        int main() {
            int i;
            int sum = 0;
            for (i = 0; i < 5; i++) {
                if (i == 2) {
                    continue;
                }
                sum = sum + i;
            }
            return sum;
        }
        ''',
        "output": 8
    },
    {
        "description": "Ternary operator usage",
        "code": r'''
        int main() {
            int a = 5;
            int b = (a > 0) ? 1 : -1;
            return b;
        }
        ''',
        "output": 1
    },
    {
        "description": "Nested if statements",
        "code": r'''
        int main() {
            int a = 5;
            int b = 10;
            int c;
            if (a > 0) {
                if (b > 0) {
                    c = 1;
                } else {
                    c = 2;
                }
            } else {
                c = 3;
            }
            return c;
        }
        ''',
        "output": 1
    },
    {
        "description": "Recursive function (factorial)",
        "code": r'''
        int factorial(int n) {
            if (n <= 1) {
                return 1;
            } else {
                return n * factorial(n - 1);
            }
        }
        int main() {
            int result = factorial(5);
            return result;
        }
        ''',
        "output": 120
    },
    {
        "description": "Array initialization with constants",
        "code": r'''
        int main() {
            int arr[3] = {1, 2, 3};
            int sum = arr[0] + arr[1] + arr[2];
            return sum;
        }
        ''',
        "output": 6
    },
    {
        "description": "Pointer usage to modify variable (unsupported)",
        "code": r'''
        int main() {
            int a = 5;
            int *p = &a;
            *p = 10;
            return a;
        }
        ''',
        "output": "Error: Unsupported unary operator '&'"
    },
    {
        "description": "Cast to int truncates",
        "code": r'''
        int main() {
            int a = (int)5.5;
            return a;
        }
        ''',
        "output": 5
    },
    {
        "description": "Post-increment operator assignment",
        "code": r'''
        int main() {
            int a = 5;
            int b = a++;
            return b;
        }
        ''',
        "output": 5
    },
    {
        "description": "Pre-increment operator assignment",
        "code": r'''
        int main() {
            int a = 5;
            int b = ++a;
            return b;
        }
        ''',
        "output": 6
    },
    {
        "description": "Complex arithmetic expression",
        "code": r'''
        int main() {
            int a = 5;
            int b = 10;
            int c = (a + b) * (a - b);
            return c;
        }
        ''',
        "output": -75
    },
    {
        "description": "Logical NOT operator",
        "code": r'''
        int main() {
            int a = 0;
            int b = !a;
            return b;
        }
        ''',
        "output": 1
    },
    {
        "description": "Unary minus operator",
        "code": r'''
        int main() {
            int a = 5;
            int b = -a;
            return b;
        }
        ''',
        "output": -5
    },
    {
        "description": "Global variable usage",
        "code": r'''
        int a = 5;
        int main() {
            return a;
        }
        ''',
        "output": 5
    },
    {
        "description": "Array indexing with variable",
        "code": r'''
        int main() {
            int arr[5];
            int i;
            for (i = 0; i < 5; i++) {
                arr[i] = i * i;
            }
            int sum = 0;
            for (i = 0; i < 5; i++) {
                sum = sum + arr[i];
            }
            return sum;
        }
        ''',
        "output": 30
    },
    {
        "description": "Function with no parameters",
        "code": r'''
        int get_five() {
            return 5;
        }
        int main() {
            int a = get_five();
            return a;
        }
        ''',
        "output": 5
    },
    {
        "description": "Function with multiple parameters",
        "code": r'''
        int add_three(int a, int b, int c) {
            return a + b + c;
        }
        int main() {
            int result = add_three(1, 2, 3);
            return result;
        }
        ''',
        "output": 6
    },
    {
        "description": "Assignment in condition",
        "code": r'''
        int main() {
            int a = 0;
            if (a = 5) {
                return a;
            } else {
                return 0;
            }
        }
        ''',
        "output": 5
    },
    {
        "description": "Undefined variable usage",
        "code": r'''
        int main() {
            int a = b + 5;
            return a;
        }
        ''',
        "output": "Error: Undefined variable 'b'"
    },
    {
        "description": "Division by zero",
        "code": r'''
        int main() {
            int a = 5 / 0;
            return a;
        }
        ''',
        "output": "Error: Division by zero"
    },
    {
        "description": "Modulus operator usage",
        "code": r'''
        int main() {
            int a = 10 % 3;
            return a;
        }
        ''',
        "output": 1
    },
    {
        "description": "Left shift operator",
        "code": r'''
        int main() {
            int a = 1 << 3;
            return a;
        }
        ''',
        "output": 8
    },
    {
        "description": "Bitwise XOR operator",
        "code": r'''
        int main() {
            int a = 5 ^ 3;
            return a;
        }
        ''',
        "output": 6
    },
    {
        "description": "Compound assignment operator +=",
        "code": r'''
        int main() {
            int a = 5;
            a += 3;
            return a;
        }
        ''',
        "output": 8
    },
    {
        "description": "Empty for loop body",
        "code": r'''
        int main() {
            int i;
            for (i = 0; i < 5; i++);
            return i;
        }
        ''',
        "output": 5
    },
    {
        "description": "Variable shadowing with global and local",
        "code": r'''
        int a = 5;
        int main() {
            int a = 10;
            return a;
        }
        ''',
        "output": 10
    },
    {
        "description": "String constant assigned to a char pointer",
        "code": r'''
        int main() {
            char *s = "Hello";
            return 0;
        }
        ''',
        "output": 0
    },
    {
        "description": "Multiple variable declarations",
        "code": r'''
        int main() {
            int a, b, c;
            a = 1;
            b = 2;
            c = 3;
            return a + b + c;
        }
        ''',
        "output": 6
    },
    {
        "description": "Variable initialization at declaration",
        "code": r'''
        int main() {
            int a = 5;
            int b = a + 2;
            return b;
        }
        ''',
        "output": 7
    },
    {
        "description": "Variable usage before declaration (error)",
        "code": r'''
        int main() {
            a = 5;
            int a;
            return a;
        }
        ''',
        "output": "Error: Variable 'a' used before declaration"
    },
    {
        "description": "Function prototype and definition",
        "code": r'''
        int add(int, int);
        int main() {
            int result = add(5, 10);
            return result;
        }
        int add(int x, int y) {
            return x + y;
        }
        ''',
        "output": 15
    },
    {
        "description": "Struct definitions (unsupported)",
        "code": r'''
        struct Point {
            int x;
            int y;
        };
        int main() {
            struct Point p;
            p.x = 5;
            p.y = 10;
            return p.x + p.y;
        }
        ''',
        "output": "Error: Unsupported node type 'Struct'"
    },
    {
        "description": "Conditional compilation directives",
        "code": r'''
        int main() {
        #ifdef TEST
            return 1;
        #else
            return 0;
        #endif
        }
        ''',
        "output": 0
    },
    {
        "description": "Enum usage (unsupported)",
        "code": r'''
        enum Color { RED, GREEN, BLUE };
        int main() {
            enum Color c = GREEN;
            return c;
        }
        ''',
        "output": "Error: Unsupported node type 'Enum'"
    },
    {
        "description": "Pointer arithmetic (unsupported)",
        "code": r'''
        int main() {
            int arr[3] = {1, 2, 3};
            int *p = arr;
            int sum = *p + *(p + 1) + *(p + 2);
            return sum;
        }
        ''',
        "output": "Error: Pointer arithmetic not supported"
    },
    {
        "description": "Conditional operator with logical expressions",
        "code": r'''
        int main() {
            int a = 5;
            int b = 10;
            int max = (a > b) ? a : b;
            return max;
        }
        ''',
        "output": 10
    },
    {
        "description": "Nested ternary operators",
        "code": r'''
        int main() {
            int a = 5;
            int b = 10;
            int c = 15;
            int max = (a > b) ? (a > c ? a : c) : (b > c ? b : c);
            return max;
        }
        ''',
        "output": 15
    },
    {
        "description": "Chained assignments",
        "code": r'''
        int main() {
            int a, b, c;
            a = b = c = 5;
            return a + b + c;
        }
        ''',
        "output": 15
    },
    {
        "description": "Comma operator in for loop",
        "code": r'''
        int main() {
            int sum = 0;
            int i, j;
            for (i = 0, j = 5; i < 5; i++, j--) {
                sum = sum + i + j;
            }
            return sum;
        }
        ''',
        "output": 25
    },
    {
        "description": "Function returning void (unsupported)",
        "code": r'''
        void display() {
            // Do nothing
        }
        int main() {
            display();
            return 0;
        }
        ''',
        "output": 0
    },
    {
        "description": "Array passed to function",
        "code": r'''
        int sum_array(int arr[], int size) {
            int i, sum = 0;
            for (i = 0; i < size; i++) {
                sum = sum + arr[i];
            }
            return sum;
        }
        int main() {
            int arr[3] = {1, 2, 3};
            int result = sum_array(arr, 3);
            return result;
        }
        ''',
        "output": 6
    },
    {
        "description": 'Compound assignment keeps the old value',
        "code": r'''
        int main() { int x = 5; x += 2; return x; }
        ''',
        "output": 7
    },
    {
        "description": 'All compound assignment operators',
        "code": r'''
        int main() { int x = 7; x -= 1; x *= 5; x /= 4; x %= 4; x <<= 4; x >>= 1; x |= 5; x &= 13; x ^= 1; return x; }
        ''',
        "output": 12
    },
    {
        "description": 'Early return inside if',
        "code": r'''
        int f(int a) { if (a > 0) { return 1; } return 2; } int main() { return f(5) * 10 + f(-5);}
        ''',
        "output": 12
    },
    {
        "description": 'Return inside while',
        "code": r'''
        int main() { int i = 0; while (1) { i++; if (i == 5) { return 42; } } return i; }
        ''',
        "output": 42
    },
    {
        "description": 'Return inside nested loops and switch',
        "code": r'''
        int main() { int i, j; for (i = 0; i < 5; i++) for (j = 0; j < 5; j++) switch (i * j) { case 6: return i * 10 + j; } return 0; }
        ''',
        "output": 23
    },
    {
        "description": 'Break skips following statements',
        "code": r'''
        int main() { int x = 0; while (1) { x = x + 1; break; x = x + 1; } return x; }
        ''',
        "output": 1
    },
    {
        "description": 'Continue in while',
        "code": r'''
        int main() { int i = 0, s = 0; while (i < 4) { i++; if (i == 2) continue; s += i; } return s; }
        ''',
        "output": 8
    },
    {
        "description": 'Continue in for still runs the step',
        "code": r'''
        int main() { int i, s = 0; for (i = 0; i < 4; i++) { if (i == 1) continue; s += i; } return s; }
        ''',
        "output": 5
    },
    {
        "description": 'Continue in do-while still tests the condition',
        "code": r'''
        int main() { int i = 0, s = 0; do { i++; if (i == 2) continue; s += i; } while (i < 4); return s; }
        ''',
        "output": 8
    },
    {
        "description": 'Break only leaves the inner loop',
        "code": r'''
        int main() { int i, j, n = 0; for (i = 0; i < 3; i++) { for (j = 0; j < 3; j++) { if (j == 1) break; n++; } } return n; }
        ''',
        "output": 3
    },
    {
        "description": 'Break in a caller loop is unaffected by callee loops',
        "code": r'''
        int f(int n) { while (1) { if (n > 3) break; n++; } return n; } int main() { int s = 0, i; for (i = 0; i < 3; i++) s += f(i); return s; }
        ''',
        "output": 12
    },
    {
        "description": 'Recursion keeps locals separate',
        "code": r'''
        int f(int n) { if (n <= 1) return 1; int r = f(n - 1); return r * n; } int main() { return f(5); }
        ''',
        "output": 120
    },
    {
        "description": 'Recursion with the call on the left',
        "code": r'''
        int f(int n) { if (n <= 1) return 1; return f(n - 1) * n; } int main() { return f(5); }
        ''',
        "output": 120
    },
    {
        "description": 'Double recursion (fibonacci)',
        "code": r'''
        int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); } int main() { return fib(10); }
        ''',
        "output": 55
    },
    {
        "description": 'Mutual recursion',
        "code": r'''
        int odd(int n); int even(int n) { return n == 0 ? 1 : odd(n - 1); } int odd(int n) { return n == 0 ? 0 : even(n - 1); } int main() { return even(6) * 10 + odd(6); }
        ''',
        "output": 10
    },
    {
        "description": 'Recursion with a local array',
        "code": r'''
        int f(int n) { int a[2]; a[0] = n; if (n > 0) f(n - 1); return a[0]; } int main() { return f(3); }
        ''',
        "output": 3
    },
    {
        "description": 'Calls nested in expressions',
        "code": r'''
        int g(int a, int b) { return a - b; } int f(int x) { return 100 + g(x, 1); } int main() { return 3 + f(g(9, 4)) * 2; }
        ''',
        "output": 211
    },
    {
        "description": 'Integer division and modulus',
        "code": r'''
        int main() { return (17 % 5) * 10 + 17 / 5; }
        ''',
        "output": 23
    },
    {
        "description": 'Division and remainder truncate toward zero',
        "code": r'''
        int main() { int a = -7, b = 2; return (a / b) * 100 + (a % b); }
        ''',
        "output": -301
    },
    {
        "description": 'Float division',
        "code": r'''
        int main() { float x = 7; x = x / 2; return x * 2; }
        ''',
        "output": 7
    },
    {
        "description": 'Float to int conversion truncates',
        "code": r'''
        int main() { int a = 7.9; int b = -7.9; return a * 10 + b; }
        ''',
        "output": 63
    },
    {
        "description": 'Postfix increment on an array element',
        "code": r'''
        int main() { int a[3] = {5, 7, 9}; a[1]++; return a[1]; }
        ''',
        "output": 8
    },
    {
        "description": 'Increment and decrement values on array elements',
        "code": r'''
        int main() { int a[2] = {5, 7}; int x = a[0]++; int y = --a[1]; return x * 1000 + a[0] * 100 + y * 10 + a[1]; }
        ''',
        "output": 5666
    },
    {
        "description": 'Compound assignment evaluates the index once',
        "code": r'''
        int main() { int a[3] = {1, 2, 3}; int i = 0; a[i++] += 10; return a[0] * 10 + i; }
        ''',
        "output": 111
    },
    {
        "description": 'Comma operator as an argument',
        "code": r'''
        int add(int a, int b) { return a + b; } int main() { int i = 5; return add(10, (i++, 1)); }
        ''',
        "output": 11
    },
    {
        "description": 'Error inside an if block fails the build',
        "code": r'''
        int main() { int a = 1; int p = 0; if (a) { *p = 1; } return 0; }
        ''',
        "output": 'Error: Unsupported assignment to pointer dereference'
    },
    {
        "description": 'Error inside a loop body fails the build',
        "code": r'''
        int main() { while (1) { goto end; } end: return 0; }
        ''',
        "output": "Error: Unsupported node type 'Goto'"
    },
    {
        "description": 'Break outside a loop',
        "code": r'''
        int main() { break; return 0; }
        ''',
        "output": "Error: 'break' outside a loop or switch"
    },
    {
        "description": 'Continue inside a switch only',
        "code": r'''
        int main() { switch (1) { case 1: continue; } return 0; }
        ''',
        "output": "Error: 'continue' outside a loop"
    },
    {
        "description": 'Switch fall-through',
        "code": r'''
        int main() { int y = 0; switch (2) { case 1: y += 1; case 2: y += 10; case 3: y += 100; break; case 4: y += 1000; } return y; }
        ''',
        "output": 110
    },
    {
        "description": 'Switch with shared labels and default in the middle',
        "code": r'''
        int main() { int i, y = 0; for (i = 0; i < 5; i++) { switch (i) { case 0: case 1: y += 1; break; default: y += 10; case 3: y += 100; } } return y; }
        ''',
        "output": 322
    },
    {
        "description": 'Continue inside a switch continues the loop',
        "code": r'''
        int main() { int i, s = 0; for (i = 0; i < 4; i++) { switch (i) { case 1: continue; default: break; } s += i; } return s; }
        ''',
        "output": 5
    },
    {
        "description": 'Logical operators short-circuit',
        "code": r'''
        int main() { int n = 0; (0 && n++); (1 || n++); (1 && n++); (0 || n++); return n; }
        ''',
        "output": 2
    },
    {
        "description": 'Logical operators yield 0 or 1',
        "code": r'''
        int main() { return (5 && 3) * 10 + (0 || 7); }
        ''',
        "output": 11
    },
    {
        "description": 'Block scope shadows outer variable',
        "code": r'''
        int main() { int x = 1; { int x = 2; x++; } return x; }
        ''',
        "output": 1
    },
    {
        "description": 'Loop variables declared twice',
        "code": r'''
        int main() { int s = 0; for (int i = 0; i < 3; i++) s += i; for (int i = 0; i < 3; i++) s += i; return s; }
        ''',
        "output": 6
    },
    {
        "description": 'Global variables shared by functions',
        "code": r'''
        int n; int a[2] = {3, 4}; void inc(void) { n += a[1]; } int main() { inc(); inc(); return n; }
        ''',
        "output": 8
    },
    {
        "description": 'Two-dimensional array',
        "code": r'''
        int main() { int a[2][2] = {{1, 2}, {3, 4}}; a[1][0] += 5; return a[0][0] + a[0][1] + a[1][0] + a[1][1]; }
        ''',
        "output": 15
    },
    {
        "description": 'Local arrays are fresh on each call',
        "code": r'''
        int f() { int a[2] = {1}; a[0]++; a[1]++; return a[0] * 10 + a[1]; } int main() { f(); return f(); }
        ''',
        "output": 21
    },
    {
        "description": 'Void function with early return',
        "code": r'''
        int g = 0; void f(int x) { if (x) return; g = 1; } int main() { f(1); return g; }
        ''',
        "output": 0
    },
    {
        "description": 'Character and prefixed integer constants',
        "code": r'''
        int main() { char c = 'A'; return c + 1 + 0x10 + 010 + '\n' + 5L; }
        ''',
        "output": 105
    },
    {
        "description": 'Comment markers inside a string',
        "code": r'''
        int main() { char *s = "http://x /* y */"; return 3; /* "x" */ }
        ''',
        "output": 3
    },
    {
        "description": 'Void calls in a ternary statement',
        "code": r'''
        int g = 0; void say(int x) { g += x; } int main() { int x = 1; x ? say(1) : say(2); 0 ? say(10) : say(20); return g; }
        ''',
        "output": 21
    },
    {
        "description": 'Value of a void ternary',
        "code": r'''
        int g = 0; void say(int x) { g += x; } int main() { int x = 1; return x ? say(1) : say(2); }
        ''',
        "output": 'Error: Value of a void expression used'
    },
    {
        "description": 'String indexing yields character codes',
        "code": r'''
        int main() { char *s = "Hello"; char c = s[1]; return s[0] * 1000 + (s[0] == 72) * 200 + (s[0] == 'H') * 100 + c + 1; }
        ''',
        "output": 72402
    },
    {
        "description": 'String length loop',
        "code": r'''
        int main() { char *s = "Hello"; int n = 0; while (s[n]) n++; return n * 10 + s[5]; }
        ''',
        "output": 50
    },
    {
        "description": 'Empty string is not a null pointer',
        "code": r'''
        int main() { char *s = ""; if (s) return 1 + s[0]; return 0; }
        ''',
        "output": 1
    },
    {
        "description": 'String escapes and leading whitespace',
        "code": r'''
        int main() { char *s = " a\n\"\x41\101\\"; return s[0] == 32 && s[2] == 10 && s[3] == 34 && s[4] == 65 && s[5] == 65 && s[6] == 92 && !s[7]; }
        ''',
        "output": 1
    },
    {
        "description": 'Char arrays initialized from strings',
        "code": r'''
        int main() { char a[] = "abc"; char b[5] = "xy"; char c[2] = "pq"; char d[2][3] = {"ab", "cd"}; a[0]++; return a[0] + a[3] + b[2] + b[4] + c[1] + d[1][1]; }
        ''',
        "output": 311
    },
    {
        "description": 'Strings as arguments and results',
        "code": r'''
        int len(char *s) { int n; for (n = 0; s[n]; n++); return n; } char *pick(int i) { return i ? "no" : "seven"; } int main() { return len(pick(0)) * 10 + len("four"); }
        ''',
        "output": 54
    },
    {
        "description": 'Pointers compared with 0',
        "code": r'''
        int main() { char *s = "x"; char *n = 0; return (s != 0) * 1000 + (n == 0) * 100 + (0 == s) * 10 + (n != (char *)0); }
        ''',
        "output": 1100
    },
    {
        "description": 'Pointers compared with each other (unsupported)',
        "code": r'''
        int main() { char *s = "x"; char *t = s; return s == t; }
        ''',
        "output": 'Error: Pointer comparison not supported'
    },
    {
        "description": 'Wide string constant (unsupported)',
        "code": r'''
        int main() { int *s = L"x"; return 0; }
        ''',
        "output": 'Error: Unsupported string constant'
    },
    {
        "description": 'Strings passed to struixLang words',
        "code": r'''#include <struix.h>
        int main() { char *s = "Hi"; char a[3] = "yo"; PRINT("plain text"); PRINT(s); PRINT(a); PRINT(" x\ty"); PRINT(s[0]); return 0; }
        ''',
        "output": 0,
        "printed": 'plain text\nHi\nyo\n x\ty\n72\n'
    },
    {
        "description": 'struixLang words that return strings',
        "code": r'''#include <struix.h>
        char *greet(void); char *other(void); int main() { char *a = greet(); char *b = other(); return a[0] * 1000 + b[0]; }
        ''',
        "output": 72111,
        "setup": 'DEF greet "Hi" END DEF other "ok" END'
    },
    {
        "description": 'Wrong number of arguments',
        "code": r'''
        int f(int a) { return a; } int main() { return f(1, 2); }
        ''',
        "output": "Error: Function 'f' expects 1 argument(s), got 2"
    },
    {
        "description": 'Main without a return yields 0',
        "code": r'''
        int main() { int a = 5; a++; }
        ''',
        "output": 0
    },
    {
        "description": 'struixLang: RETURN leaves the word from nested blocks',
        "sx": r'''
        DEF f VAR n n PARAM [ TRUE ] [ n FETCH 3 > [ n FETCH RETURN ] IFTRUE n FETCH 1 + n SWAP STORE ] WHILE 99 END 0 f
        ''',
        "output": 4
    },
    {
        "description": 'struixLang: RETURN at top level leaves the value',
        "sx": r'''
        VAR b 7 b SWAP STORE b FETCH RETURN
        ''',
        "output": 7
    },
    {
        "description": 'struixLang: BREAK leaves WHILE',
        "sx": r'''
        VAR i i = 0 [ TRUE ] [ i FETCH 4 == [ BREAK ] IFTRUE i FETCH 1 + i SWAP STORE ] WHILE i FETCH
        ''',
        "output": 4
    },
    {
        "description": 'struixLang: BREAK leaves TIMES',
        "sx": r'''
        VAR i i = 0 [ i FETCH 2 == [ BREAK ] IFTRUE i FETCH 1 + i SWAP STORE ] 10 TIMES i FETCH
        ''',
        "output": 2
    },
    {
        "description": 'struixLang: CONTINUE in DOWHILE',
        "sx": r'''
        VAR i i = 0 VAR s s = 0 [ i FETCH 4 < ] [ i FETCH 1 + i SWAP STORE i FETCH 2 == [ CONTINUE ] IFTRUE s FETCH i FETCH + s SWAP STORE ] DOWHILE s FETCH
        ''',
        "output": 8
    },
    {
        "description": 'struixLang: FOR runs the step after CONTINUE',
        "sx": r'''
        VAR i i = 0 VAR s s = 0 [ i FETCH 4 < ] [ i FETCH 1 + i SWAP STORE ] [ i FETCH 1 == [ CONTINUE ] IFTRUE s FETCH i FETCH + s SWAP STORE ] FOR s FETCH
        ''',
        "output": 5
    },
    {
        "description": 'struixLang: BREAKABLE catches BREAK',
        "sx": r'''
        VAR s s = 1 [ s = 2 BREAK s = 3 ] BREAKABLE s FETCH
        ''',
        "output": 2
    },
    {
        "description": 'struixLang: BREAK outside a loop is an error',
        "sx": r'''
        BREAK
        ''',
        "output": 'BREAK used outside a loop'
    },
    {
        "description": 'struixLang: a word cannot break its caller loop',
        "sx": r'''
        DEF f BREAK END [ f ] 3 TIMES
        ''',
        "output": 'BREAK used outside a loop'
    },
    {
        "description": 'struixLang: recursion keeps locals separate',
        "sx": r'''
        DEF f VAR n n PARAM n FETCH 2 < [ 1 RETURN ] IFTRUE n FETCH 1 - f n FETCH * END 5 f
        ''',
        "output": 120
    },
    {
        "description": 'struixLang: redefining a word can wrap the old one',
        "sx": r'''
        DEF f 1 END DEF f f 1 + END f
        ''',
        "output": 2
    },
    {
        "description": 'struixLang: DECLARE allows forward references',
        "sx": r'''
        DECLARE g DEF f g 1 + END DEF g 5 END f
        ''',
        "output": 6
    },
    {
        "description": 'struixLang: calling an undefined DECLAREd word',
        "sx": r'''
        DECLARE g g
        ''',
        "output": 'declared but not defined'
    },
    {
        "description": 'struixLang: PARAM takes only its own argument',
        "sx": r'''
        DEF g VAR x x PARAM x FETCH 1 + END 10 4 g +
        ''',
        "output": 15
    },
    {
        "description": 'struixLang: COPY duplicates nested lists',
        "sx": r'''
        VAR a [ [ 1 2 ] ] DUP COPY a SWAP STORE 9 a FETCH 0 ITEM 0 STORE_ITEM DROP 0 ITEM 0 ITEM
        ''',
        "output": 1
    },
    {
        "description": 'struixLang: CDIV and CMOD truncate toward zero',
        "sx": r'''
        -7 2 CDIV 100 * -7 2 CMOD +
        ''',
        "output": -301
    },
    {
        "description": 'struixLang: TOINT and TOFLOAT',
        "sx": r'''
        -2.9 TOINT 2 TOFLOAT 4 / +
        ''',
        "output": -1.5
    },
    {
        "description": 'String from a word without a prototype',
        "code": r'''#include <struix.h>
        void PRINT(char *s); int main() { PRINT(CHOICE()); char *s = CHOICE(); PRINT(s); return 0; }
        ''',
        "output": 0,
        "printed": 'ok\nok\n',
        "setup": 'DEF CHOICE "ok" END'
    },
    {
        "description": 'Escapes end at the end of their string constant',
        "code": r'''
        int main() { char *s = "\x41" "B" "\x4" "1" "\1" "2"; return s[0] == 65 && s[1] == 66 && s[2] == 4 && s[3] == 49 && s[4] == 1 && s[5] == 50 && !s[6]; }
        ''',
        "output": 1
    },
    {
        "description": 'Escape out of range',
        "code": r'''
        int main() { char *s = "\x41B"; return 0; }
        ''',
        "output": 'Error: Unsupported string constant'
    },
    {
        "description": 'Backslash before an escape-like text',
        "code": r'''
        int main() { char *s = "\\x41"; char c = '\x41'; return (s[0] == 92 && s[1] == 120 && s[4] == 0) * 100 + c; }
        ''',
        "output": 165
    }
]
