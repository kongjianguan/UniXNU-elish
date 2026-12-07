import re
import shlex
import sys


PATH_OPTIONS = {"-path", "-literalpath"}
COMMANDS = {
    "get-childitem": (PATH_OPTIONS | {"-filter", "-depth"}, {"-force", "-recurse", "-file", "-directory", "-name"}),
    "get-content": (PATH_OPTIONS | {"-totalcount", "-tail", "-encoding"}, {"-raw", "-force"}),
    "test-path": (PATH_OPTIONS | {"-pathtype"}, {"-isvalid"}),
    "select-string": (PATH_OPTIONS | {"-pattern", "-encoding"}, {"-simplematch", "-casesensitive", "-quiet", "-list"}),
    "get-item": (PATH_OPTIONS, {"-force"}),
    "get-process": ({"-name", "-id"}, set()),
    "get-service": ({"-name", "-displayname"}, {"-dependentservices", "-requiredservices"}),
    "where-object": ({"-property", "-value"}, {"-eq", "-ne", "-like", "-notlike", "-gt", "-ge", "-lt", "-le"}),
    "select-object": ({"-property", "-expandproperty", "-first", "-last", "-skip"}, {"-unique"}),
    "format-table": ({"-property"}, {"-autosize", "-wrap", "-hidetableheaders"}),
    "measure-object": ({"-property"}, {"-sum", "-average", "-minimum", "-maximum", "-line", "-word", "-character"}),
    "convertto-json": ({"-depth"}, {"-compress"}),
}
BARE = re.compile(r"[\w\\:/.*?,-]+", re.ASCII)
QUOTED = re.compile(r"""(?:'[\w\\:/.*?, -]+'|"[\w\\:/.*?, -]+")""", re.ASCII)
RUNNER = re.compile(
    r"""&[ \t]+(?:'D:\\devv\\UniXNU-elish\\hil-watchdog\\run_win_hil\.ps1'"""
    r"""|"D:\\devv\\UniXNU-elish\\hil-watchdog\\run_win_hil\.ps1" """
    r"""|D:\\devv\\UniXNU-elish\\hil-watchdog\\run_win_hil\.ps1)"""
    r"""[ \t]+-Serial[ \t]+551038f4"""
    r"""[ \t]+-ImagePath[ \t]+C:\\hil-staging\\(?P<run>[a-z0-9][a-z0-9_-]{0,63})\\candidate\.img"""
    r"""[ \t]+-OutDir[ \t]+C:\\hil-runs\\(?P=run)"""
    r"""[ \t]+-MaxSeconds[ \t]+(?P<seconds>[0-9]{2,3})"""
    r"""[ \t]+-LockPath[ \t]+C:\\hil-runs\\hil\.lock""",
    re.IGNORECASE | re.VERBOSE | re.ASCII,
)


def static_value(token):
    if QUOTED.fullmatch(token):
        return not token[1:-1].startswith(("\\\\", "//"))
    return (
        BARE.fullmatch(token)
        and not token.startswith(("-", "\\\\", "//"))
        and not token.endswith(",")
        and ",," not in token
    )


def allowed_stage(tokens):
    if not tokens:
        return False
    name = tokens[0].lower()
    if name == "fastboot.exe":
        return [arg.lower() for arg in tokens[1:]] == ["devices"]
    if name not in COMMANDS:
        return False
    values, switches = COMMANDS[name]
    value_due = False
    for token in tokens[1:]:
        option = token.lower()
        if value_due:
            if not static_value(token):
                return False
            value_due = False
        elif option in values:
            value_due = True
        elif option not in switches and not static_value(token):
            return False
    return not value_due


def classify(command):
    if not command.isascii() or any(char in command for char in "\r\n"):
        return None
    runner = RUNNER.fullmatch(command)
    if runner:
        run = runner["run"].upper()
        if not re.fullmatch(r"CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]", run):
            if 60 <= int(runner["seconds"]) <= 900:
                return "hil-runner"
        return None
    lexer = shlex.shlex(command, posix=False, punctuation_chars="|")
    lexer.whitespace_split = True
    lexer.commenters = ""
    stage = []
    for token in lexer:
        if token == "|":
            if not allowed_stage(stage):
                return None
            stage = []
        else:
            stage.append(token)
    return "read-only" if allowed_stage(stage) else None


def main():
    try:
        result = classify(sys.stdin.read().strip())
    except ValueError:
        result = None
    if result is None:
        print("FAIL: win-ps only allows static read-only PowerShell commands", file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
