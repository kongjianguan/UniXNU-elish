import re
import sys


DRIVE = re.compile(r"(?<![a-z0-9_])d:|[\\/]d\$(?:[\\/]|$)", re.IGNORECASE)
MUTATION = re.compile(
    r">|\b(?:out-file|set-content|add-content|clear-content|new-item|copy-item|"
    r"move-item|remove-item|rename-item|set-item(?:property)?|new-itemproperty|"
    r"remove-itemproperty|clear-item(?:property)?|move-itemproperty|copy-itemproperty|"
    r"rename-itemproperty|tee-object|export-[\w-]+|start-transcript|"
    r"expand-archive|compress-archive|set-acl|format|format-volume|"
    r"ac|sc|clc|ni|cp|cpi|copy|mv|mi|move|rm|ri|del|erase|rd|rmdir|ren|rni|"
    r"mkdir|md|tee|sp|si|robocopy|xcopy|curl|wget|iwr|"
    r"invoke-expression|iex|invoke-command|start-process|powershell|pwsh|cmd|diskpart)\b"
    r"|::\s*(?:write\w*|append\w*|create\w*|open(?!read)\w*|"
    r"delete|copy|move|replace|set\w*|new)\b",
    re.IGNORECASE,
)


def main():
    command = sys.stdin.read().replace("`", "")
    path_text = re.sub(r"['\"]\s*\+\s*['\"]", "", command)
    if DRIVE.search(path_text) and MUTATION.search(command):
        print("FAIL: win-ps forbids mutation or redirection with Windows D:", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
