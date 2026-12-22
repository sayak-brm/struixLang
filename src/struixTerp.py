##   Copyright 2016-2026 Sayak Brahmachari

import sys

from struixLang import struixPrimitives
from struixLang.struixTerp import Terp


def runCode(code):
    ''' Runs struixLang code in a new interpreter. Exits with an error if it fails. '''
    terp = Terp()
    struixPrimitives.AddWords(terp)
    try:
        terp.run(code)
    except Exception as e:
        sys.exit(f'Error: {e}')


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
