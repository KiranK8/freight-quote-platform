# Phase 1 study notes: project foundation

## What was set up and why
| What | Why |
|---|---|
| Tool check (git, Python 3.12, Docker, Node, disk, execution policy, git identity) | Find problems before they break later phases. |
| Git repository on branch `main` | Version history for every change. |
| Local exclude file `.git/info/exclude` | Hide personal local files without listing them in `.gitignore`. |
| Local Git hooks (pre-commit, commit-msg, pre-push) | Automatic checks before a commit or push: forbidden words, foreign co-author lines, wrong author email. |
| Folder structure with README files | Every later phase has a clear home; Git does not store empty folders. |
| Virtual environment `.venv` with Python 3.12 | Project packages are isolated from the rest of the computer. |
| Pinned requirements and `pyproject.toml` | Same package versions on every machine; tool settings in one place. |
| `.env`, `.env.example`, `config/company.yaml`, `common/config.py` | Secrets separate from code; settings in YAML; one loader that fails with a clear message. |
| `.gitignore`, `.gitattributes`, `.editorconfig`, `.vscode/` | Keep junk and secrets out of Git, consistent line endings, consistent editor behaviour. |
| Documentation and tests | Explain the project; prove the configuration is correct. |

## Commands used
| Command | What it does |
|---|---|
| `git --version` | Shows the installed Git version. |
| `py -0p` | Lists all installed Python versions and their paths (Windows launcher). |
| `docker --version`, `docker compose version` | Shows Docker and Compose versions. |
| `docker info --format '{{.ServerVersion}}'` | Answers only if the Docker engine is running. |
| `node --version`, `npm --version` | Shows Node.js and npm versions. |
| `Get-PSDrive K` | Shows free space on drive K:. |
| `Get-ExecutionPolicy -List` | Shows which PowerShell scripts may run, per scope. |
| `git config --global user.name` / `user.email` | Shows the identity written into every commit. |
| `git init -b main` | Creates the repository with the first branch named `main`. |
| `git check-ignore -v <file>` | Tells whether a file is ignored and by which rule. |
| `git status --short -uall` | Lists every file Git sees (`??` = untracked). |
| `git add <file>` / `git rm --cached <file>` | Stage a file / unstage it but keep it on disk. |
| `sh .git/hooks/pre-commit` | Runs a hook by hand, exactly as Git would. |
| `py -3.12 -m venv .venv` | Creates the virtual environment with Python 3.12. |
| `.venv\Scripts\Activate.ps1` | Activates the venv in the current terminal (`deactivate` to leave). |
| `python -m pip install --upgrade pip` | Updates the package installer. |
| `pip install -r requirements-dev.txt` | Installs all pinned packages from the file. |
| `pip list` | Shows installed packages and versions. |
| `Copy-Item .env.example .env` | Creates the local environment file from the template. |
| `ruff check .` | Checks all Python code for errors and style problems. |
| `pytest` | Runs all tests in `tests/`. |
| `.\scripts\check_env.ps1` | Prints tool versions and whether `.env` exists. |

## How to check that phase 1 works
```powershell
.venv\Scripts\python --version     # Python 3.12.x
git status --short -uall           # .env, .venv must not appear
git check-ignore -v .env           # shows the .gitignore rule
ruff check .                       # All checks passed!
pytest                             # all tests passed
.\scripts\check_env.ps1            # versions + ".env exists"
```

## Common problems and fixes
| Problem | Cause | Fix |
|---|---|---|
| "running scripts is disabled on this system" | Execution policy too strict | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `python --version` shows 3.13 | venv not active, system Python used | Activate the venv or call `.venv\Scripts\python` |
| "LF will be replaced by CRLF" warning | Windows line-ending conversion | `.gitattributes` with `eol=lf` handles it |
| `.env` appears in `git status` | `.gitignore` missing or wrong | Check with `git check-ignore -v .env` |
| A hook does not run | Hook saved with CRLF line endings, or hooks missing after a fresh clone | Save with LF; reinstall from the backup folder `C:\dev\git-guard\` |
| `ConfigError: Missing values in .env` | Key missing or empty | Compare `.env` with `.env.example` |
| `ModuleNotFoundError: No module named 'yaml'` | Packages not installed in the active Python | Activate the venv, `pip install -r requirements-dev.txt` |

## 10 questions to answer about phase 1
1. What is the difference between `.gitignore` and `.git/info/exclude`?
2. Why are Git hooks not copied when someone clones the repository, and how are they restored?
3. What does a pre-commit hook do, and what happens when it exits with code 1?
4. What is a virtual environment, and why use one per project?
5. Why are package versions pinned with `==`?
6. What belongs in `.env`, what in `config/*.yaml`, and what in database tables?
7. Why is `.env.example` committed but `.env` is not?
8. Why does `.gitattributes` force LF line endings, and why do `.ps1` files keep CRLF?
9. Why is the PLZ stored as text and the VAT rate converted to `Decimal`?
10. What do `ruff check` and `pytest` each check?
