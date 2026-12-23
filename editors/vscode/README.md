# struixLang for Visual Studio Code

Syntax highlighting for struixLang programs (`.sx`) and libraries (`.sxlib`).

It colors comments, strings, numbers, the built-in and library words, and the names that follow `DEF`, `VAR`,
`CONST` and `IMPORT`. It also sets up `#` for commenting lines and indents `DEF ... END` and `[ ... ]`.

## Install

The extension is not on the Marketplace. Copy this folder into your extensions folder and restart VS Code.

Linux and macOS:

```sh
cp -r editors/vscode ~/.vscode/extensions/struixlang
```

Windows (PowerShell):

```powershell
Copy-Item -Recurse editors\vscode "$env:USERPROFILE\.vscode\extensions\struixlang"
```

To try it without installing, run this from the repository:

```sh
code --extensionDevelopmentPath="$PWD/editors/vscode" src/lib/control_ext.sxlib
```

## Limits

- Words are case-sensitive, like in the interpreter.
- Words that your program defines are colored where they are defined, not where they are used.
