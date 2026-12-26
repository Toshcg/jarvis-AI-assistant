# Working on Jarvis

## 1. Turn the docs into files (no copying by hand)

The Jarvis code is kept in two online docs. `extract_jarvis.py` turns them into real files.

1. Open each doc and download it as **Markdown** from its menu: "Jarvis v2, part 1: many more tools" (this holds `jarvis_extra_pt2.py`) and "Jarvis v3: files and disks, live input, faster start, restart" (everything else).
2. In an empty project folder, run (older doc first, because later documents win):

```cmd
python extract_jarvis.py "Jarvis v2 part 1.md" "Jarvis v3.md" --dry-run
python extract_jarvis.py "Jarvis v2 part 1.md" "Jarvis v3.md"
```
`--dry-run` only lists what it found. A file that already exists is kept as a `.bak` copy. The script also reports syntax problems in the files it writes.

3. Check everything: `python check_install.py`.

## 2. Publish to GitHub safely

Use a folder made only for the project. Never run `git init` in your home folder.

```cmd
cd path\to\the\project
git rev-parse --show-toplevel
git remote -v
git status
```
* `git rev-parse --show-toplevel` must print the project folder, not your home folder.
* `git status` must **not** list `jarvis_config.py`, `agent_files`, or any `agent_*_profile` folder. If it does, check `.gitignore`.

Then:
```cmd
git add .
git diff --staged --stat
git grep -n -I -E "AIza|sk-|gsk_|csk-|nvapi-|xox[abprs]-|AKIA" -- .
git commit -m "Update Jarvis"
git push
```
The `git grep` line should print nothing. If it prints a line, remove the key first. If a key was ever committed, treat it as leaked: revoke it and make a new one, because deleting the file does not remove it from history.

Ask Jarvis to run a **security check** too. It warns if `.gitignore` is missing `jarvis_config.py`.

## 3. Updating later

When the docs change, download them again, run `extract_jarvis.py`, run `check_install.py`, test, then commit. The GitHub check in `.github/workflows/check.yml` runs the syntax check on every push.
