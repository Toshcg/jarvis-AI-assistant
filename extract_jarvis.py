"""extract_jarvis.py - turns the Jarvis docs into real files, so nothing has to be copied by hand.

1. Open each Jarvis doc and download it as Markdown (from the doc's menu).
2. Run this script. Give the older doc first, because later documents win:
       python extract_jarvis.py "Jarvis v2 part 1.md" "Jarvis v3.md" --dry-run
       python extract_jarvis.py "Jarvis v2 part 1.md" "Jarvis v3.md"
Use --into FOLDER to write somewhere other than the current folder. A file that already exists is kept as a .bak
copy before it is replaced. Run python check_install.py afterwards."""
import argparse
import re
import sys
from pathlib import Path

KNOWN = {
    "jarvis.py", "jarvis_ui.py", "jarvis_dialogs.py", "jarvis_web.py", "jarvis_hud.html", "jarvis_access.py",
    "jarvis_monitor.py", "jarvis_memory.py", "jarvis_extra_pt2.py", "jarvis_tools_b.py", "jarvis_plugins.py",
    "jarvis_background.py", "jarvis_senses.py", "jarvis_telegram.py", "jarvis_speech.py", "jarvis_usage.py",
    "jarvis_settings.py", "jarvis_brains.py", "jarvis_semantic.py", "jarvis_secrets.py", "brains_check.py",
    "example_dice.py",
}
PLACE = {"example_dice.py": "plugins/example_dice.py"}
NAMES = "|".join(sorted((re.escape(n) for n in KNOWN), key=len, reverse=True))
FIRST_LINE = re.compile(r'^(?:"""|#)\s*(' + NAMES + r")\b")
HEADING_NAME = re.compile(r"(?<!\w)(" + NAMES + r")\b")
FENCE = re.compile(r"^(```|~~~)\s*(\w*)\s*$")


def find_blocks(text):
    """Yield (nearest heading, language, code) for every fenced code block."""
    heading, current, language = "", None, ""
    for line in text.splitlines():
        stripped = line.strip()
        fence = FENCE.match(stripped)
        if current is None:
            if fence:
                current, language = [], fence.group(2).lower()
            elif stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
        elif fence and not fence.group(2):
            yield heading, language, "\n".join(current)
            current = None
        else:
            current.append(line)


def name_of(heading, code):
    """The file a code block belongs to: named on its first line, or in the heading above it."""
    first = next((line for line in code.splitlines() if line.strip()), "")
    match = FIRST_LINE.match(first.strip())
    if match:
        return match.group(1), True
    match = HEADING_NAME.search(heading)
    return (match.group(1), False) if match else (None, False)


def main():
    parser = argparse.ArgumentParser(description="Turn the Jarvis docs (as Markdown) into real files.")
    parser.add_argument("docs", nargs="+", help="the Markdown files, older first")
    parser.add_argument("--into", default=".", help="the folder to write into")
    parser.add_argument("--dry-run", action="store_true", help="only show what would be written")
    args = parser.parse_args()

    found = {}
    for doc in args.docs:
        text = Path(doc).read_text(encoding="utf-8", errors="replace")
        for heading, language, code in find_blocks(text):
            name, from_code = name_of(heading, code)
            if not name:
                continue
            extension = name.rsplit(".", 1)[1]
            if language not in ("", extension, "python" if extension == "py" else extension):
                continue
            if not from_code and code.count("\n") < 15:          # a short snippet under a heading, not the file
                continue
            found[name] = (code, doc)

    if not found:
        print("No Jarvis files were found. Check that the documents were downloaded as Markdown.")
        return 1
    folder = Path(args.into)
    print(f"{'WOULD WRITE' if args.dry_run else 'WRITING'} {len(found)} files into {folder.resolve()}\n")
    problems = 0
    for name in sorted(found):
        code, doc = found[name]
        target = folder / PLACE.get(name, name)
        print(f"  {PLACE.get(name, name):26} {code.count(chr(10)) + 1:5} lines   from {Path(doc).name}")
        if args.dry_run:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_text(encoding="utf-8", errors="replace") != code + "\n":
            target.replace(target.with_name(target.name + ".bak"))
        target.write_text(code + "\n", encoding="utf-8")
        if name.endswith(".py"):
            try:
                compile(code + "\n", str(target), "exec")
            except SyntaxError as error:
                problems += 1
                print(f"    SYNTAX PROBLEM: line {error.lineno}: {error.msg}")
    missing = sorted(n for n in KNOWN if n not in found and n != "jarvis_ui.py")
    if missing:
        print("\nNot found in these documents: " + ", ".join(missing))
    print("\n" + ("Done." if not problems else f"Done, but {problems} file(s) have syntax problems."))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
