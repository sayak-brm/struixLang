import os
import re

import pcpp


INCLUDE_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'include').replace(os.sep, '/')
WORDS_HEADER = INCLUDE_DIR + '/struix.h'  # Allows a file to call struixLang words
MAX_INCLUDE_DEPTH = 40


class PreprocessorError(Exception):
    """Raised after an error that leaves nothing useful to compile, such as a missing header."""


def full_path(path):
    """Return the unique absolute form of a path. Slashes need no escaping in C strings."""
    return os.path.realpath(path).replace(os.sep, '/')


class Preprocessor(pcpp.Preprocessor):
    """
    The C preprocessor of struixCC.

    pcpp expands macros and evaluates conditions. This class finds the headers and
    reports errors. Files below the working directory go by their relative path, and
    built-in headers by names such as <stdio.h>.
    """

    def __init__(self, include_paths, report_error, report_warning, restrict_includes=False):
        """
        Prepare for one source file.

        Parameters:
            include_paths (iterable): Folders to search before the built-in headers.
            report_error (callable): Called with a message, a file name and a line.
            report_warning (callable): Called in the same way.
            restrict_includes (bool): Whether to read headers only from include_paths and the
                built-in folder, for programs that are not trusted.
        """
        super().__init__()
        self.include_folders = [full_path(path) for path in include_paths] + [INCLUDE_DIR]
        self.report_error = report_error
        self.report_warning = report_warning
        self.restrict_includes = restrict_includes
        self.open_files = []
        self.allows_words = False  # Whether the file includes WORDS_HEADER, other than through a built-in header
        self.ignore = {}
        # The names of files in messages and line markers. Restricted programs do not learn the folders.
        shortened_folders = [full_path('.')]
        if restrict_includes:
            shortened_folders = self.include_folders[:-1] + shortened_folders
        self.rewrite_paths = [('^' + re.escape(INCLUDE_DIR) + '/(.*)', r'<\1>')] + [
            ('^' + re.escape(folder.rstrip('/') + '/'), '') for folder in shortened_folders]
        # The detection of include guards overlooks an #else branch, and guards work without it
        self.auto_pragma_once_enabled = False

    def process(self, code, filename):
        """
        Preprocess a source file.

        Parameters:
            code (str): The C code.
            filename (str): Its path, or '' if it does not come from a file.

        Returns:
            str: C code with line markers.

        Raises:
            PreprocessorError: If the program cannot be compiled. The reason has been reported.
        """
        path = full_path(filename) if filename else ''
        self.open_files = [path]
        self.parser = self.parsegen(code, path, path)
        output = []
        try:
            self.write(type('Output', (), {'write': staticmethod(output.append)}))
        except IndexError:  # pcpp expects complete directives
            self.stop(f"Malformed directive '#{self.lastdirective.value}'")
        return ''.join(output)

    def stop(self, message):
        """Report an error in the current directive and give up."""
        self.report_error(message, self.lastdirective.source, self.lastdirective.lineno)
        raise PreprocessorError(message)

    def include(self, tokens, original_line):
        """Yield the tokens of an included file. Replaces the search order of pcpp."""
        name = ''.join(token.value for token in tokens)
        match = re.fullmatch(r'"([^"]+)"|<([^>]+)>', name)
        if not match:
            self.stop("Malformed #include, expected \"file.h\" or <file.h>")
        name = match.group(1) or match.group(2)
        folders = list(self.include_folders)
        if match.group(1):
            folders.insert(0, full_path(os.path.dirname(self.open_files[-1])))
        folders = list(dict.fromkeys(folders))
        for folder in folders:
            path = os.path.join(folder, name)
            # The name is checked first, as looking for a path such as //host/file opens a connection
            if not self.is_allowed(os.path.normpath(path).replace(os.sep, '/')):
                continue
            path = full_path(path)
            if self.is_allowed(path) and os.path.isfile(path):
                break
        else:
            if self.restrict_includes:  # Does not tell which files or folders exist
                self.stop(f"Header '{name}' not found in the allowed folders")
            self.stop(f"Header '{name}' not found in {', '.join(folders)}")
        if path == WORDS_HEADER and os.path.dirname(self.open_files[-1]) != INCLUDE_DIR:
            self.allows_words = True
        if path in self.include_once:
            return
        if len(self.open_files) > MAX_INCLUDE_DEPTH:
            cycle = self.open_files[self.open_files.index(path):] if path in self.open_files else [path]
            cycle = cycle[:cycle.index(path, 1)] if path in cycle[1:] else cycle
            names = ' -> '.join(os.path.basename(file) for file in [*cycle, path])
            self.stop(f"Headers are nested too deeply, is an include guard missing? {names}")
        try:
            with open(path, encoding='utf-8-sig') as file:
                code = file.read()
        except (OSError, UnicodeDecodeError) as e:
            self.stop(f"Cannot read header '{name}': {getattr(e, 'strerror', None) or e}")
        self.open_files.append(path)
        yield from self.parsegen(code, name, path)
        self.open_files.pop()

    def is_allowed(self, path):
        """Tell whether the program can include a file. The path must not contain '..'."""
        return not self.restrict_includes or any(
            path.startswith(folder.rstrip('/') + '/') for folder in self.include_folders)

    # Hooks of pcpp

    def on_error(self, file, line, msg):
        """Report an error found by pcpp."""
        if file == 'unknown':
            file, line = self.lastdirective.source, self.lastdirective.lineno
        self.report_error(msg, file, line)

    def on_directive_unknown(self, directive, toks, ifpassthru, precedingtoks):
        """Handle the directives that pcpp does not execute. None leaves them in the output."""
        text = ''.join(token.value for token in toks)
        if directive.value in ('line', 'pragma') or directive.value.isdigit():
            return None
        if directive.value == 'warning':
            self.report_warning(f"#warning {text}", directive.source, directive.lineno)
        elif directive.value == 'error':
            self.report_error(f"#error {text}", directive.source, directive.lineno)
        else:
            self.report_error(f"Unknown directive '#{directive.value}'", directive.source, directive.lineno)
        return True

    def on_comment(self, tok):
        """Keep a line break of a multi-line comment, so that the code after it has the right line."""
        if '\n' in tok.value:
            tok.type, tok.value = 'CPP_WS', '\n'
            return True
        return None
