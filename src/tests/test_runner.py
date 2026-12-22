import contextlib
import io
import os
import sys

# Make the compiler, the interpreter and the test cases importable from any working directory
tests_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.dirname(tests_dir)
sys.path[:0] = [src_dir, tests_dir]
# IMPORT reads libraries from ./lib, so tests must run from the src directory
os.chdir(src_dir)

from test_cases import test_cases
from struixLang.struixTerp import Terp
from struixLang.struixPrimitives import AddWords
from struixCC import StruixCC, CompilationError


def check_test_case(test):
    """
    Run one test case, given as C ("code") or struixLang ("sx") source.

    A string "output" is text that the resulting error must contain; any other
    "output" is the expected value on top of the stack. Optional keys are "printed",
    the expected printed text, and "setup", struixLang code to run first.

    Parameters:
        test (dict): The test case.

    Returns:
        str or None: A description of the failure, or None if the test passed.
    """
    expected = test['output']
    expects_error = isinstance(expected, str)
    try:
        if 'sx' in test:
            sx_code = test['sx']
        else:
            sx_code = StruixCC().compile(test['code'])
            print(f"Generated struixLang Code:\n{sx_code}")
        terp = Terp()
        AddWords(terp)
        terp.run(test.get('setup', ''))
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            terp.run(sx_code)
            if 'sx' not in test:
                terp.run('main')
        result = terp.stack.pop() if terp.stack else None
    except Exception as e:
        error_kind = 'compilation' if isinstance(e, CompilationError) else 'execution'
        if expects_error and expected in str(e):
            return None
        return f"Expected: {expected!r}, Error during {error_kind}: {type(e).__name__}: {e}"
    if expects_error or result != expected:
        return f"Expected: {expected!r}, Actual Output: {result!r}"
    if printed.getvalue() != test.get('printed', printed.getvalue()):
        return f"Expected print: {test['printed']!r}, Actual print: {printed.getvalue()!r}"
    return None


def run_test_case(index=None):
    """
    Run the specified test case(s) by index. If no index is provided, run all test cases.

    Parameters:
        index (int or list[int]): Index or list of indices of test cases to run.

    Returns:
        int: The number of failed test cases.
    """
    if index is None:
        index = range(1, len(test_cases) + 1)
    elif isinstance(index, int):
        index = [index]
    index = list(index)
    invalid = [i for i in index if not 0 < i <= len(test_cases)]
    if invalid:
        raise ValueError(f"No such test case(s): {invalid}")

    failures = 0
    for idx in index:
        test = test_cases[idx - 1]
        log = io.StringIO()
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            failure = check_test_case(test)
        if failure:
            failures += 1
            print(f"Test Case {idx} Failed! {test['description']}\n{test.get('code', test.get('sx'))}")
            print(f"{log.getvalue()}\n{failure}\n{'-' * 40}")
        else:
            print(f"Test Case {idx} Passed! {test['description']}")
            if len(index) == 1:
                print(log.getvalue())
    print(f"{len(index) - failures} passed, {failures} failed")
    return failures


if __name__ == "__main__":
    # Get the indices of test cases to run from command-line arguments
    try:
        indices = [int(arg) for arg in sys.argv[1:]] or None
        failed = run_test_case(indices)
    except ValueError as e:
        sys.exit(f"Please provide valid test case indices as integers. {e}")
    sys.exit(1 if failed else 0)
