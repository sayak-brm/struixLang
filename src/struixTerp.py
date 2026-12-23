##   Copyright 2016-2026 Sayak Brahmachari

import sys
import threading

from struixLang import struixPrimitives
from struixLang.struixMemory import describeLeaks
from struixLang.struixTerp import Terp


# Python functions that can run inside each other, and the memory for them. This is enough for about
# 7000 nested calls of a struixLang word, or half as many if each call is inside a block.
RECURSION_LIMIT = 30000
THREAD_STACK_SIZE = 240 * 1024 * 1024  # Windows allows less than 256 MB


def runCode(code):
    ''' Runs struixLang code in a new interpreter. Exits with an error if it fails. '''
    result = []

    def run():
        terp = Terp()
        struixPrimitives.AddWords(terp)
        try:
            terp.run(code)
        except Exception as e:
            result.append(f'Error: {e}')
            return
        except SystemExit as e:
            result.append(e.code)
        leaks = describeLeaks(terp)
        if leaks:
            sys.stdout.flush()
            print(leaks, file=sys.stderr)

    # Only a new thread can have a larger stack, which deep recursion needs
    sys.setrecursionlimit(RECURSION_LIMIT)
    threading.stack_size(THREAD_STACK_SIZE)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    while thread.is_alive():
        thread.join(0.1)  # Without a timeout, Ctrl+C would not work on Windows
    if result:
        sys.exit(result[0])


def main():
    ''' Runs a struixLang file from the command line. '''
    if len(sys.argv) != 2:
        sys.exit('Usage: python struixTerp.py <file>')
    try:
        with open(sys.argv[1], encoding='utf-8') as file:
            code = file.read()
    except OSError as e:
        sys.exit(f'Error: {e}')
    runCode(code)


if __name__ == '__main__':
    main()
