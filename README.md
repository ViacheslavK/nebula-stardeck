# Nebula StarDeck

A local registry for your GitHub stars: triage new stars, check whether repositories are still alive, and organize them into categories with a small local web UI.

Requires only the Python 3.10+ standard library and the [GitHub CLI](https://cli.github.com) (`gh auth login`). Works on Windows, macOS and Linux.

## Two repositories

Code and data are kept apart, because your star registry is personal.

| What | Where | Git |
|---|---|---|
| Code (this repository) | `nebula-stardeck/` | public |
| Data: `stardeck.db`, `settings.json` | the data folder (see below) | keep it in a **private** repository |

The data folder is created on the first run (`init`). It has its own `.gitignore`, which excludes `settings.json` (personal tab order and batch size) and `site/` (the generated page).

## Setup

Point the `STARDECK_DATA_DIR` environment variable at your data folder. If it is not set, the default is `<code folder>/data`.

Windows (PowerShell, run once, then open a new terminal):

```powershell
[Environment]::SetEnvironmentVariable("STARDECK_DATA_DIR", "D:\Projects\stardeck-data", "User")
```

macOS / Linux (add to `~/.zshrc` or `~/.bashrc`):

```sh
export STARDECK_DATA_DIR="$HOME/projects/stardeck-data"
```

Then run `git init` in the data folder and add a private remote.

## Commands

Run from the code folder:

```
python -m stardeck init
python -m stardeck import-file <path/to/repos.txt>
python -m stardeck import-starred [--count 25]
python -m stardeck sync
python -m stardeck list [--decision pending|keep|review|drop]
python -m stardeck build
python -m stardeck serve [--open]
```

- `import-starred` takes the next batch of your GitHub stars that are not in the registry yet (newest first).
- `sync` refreshes metadata: stars, last push date, archived flag, license.
- Archived repositories get the `review` decision automatically, so you can decide whether to keep them instead of deleting them.
- `serve` starts the UI at `http://127.0.0.1:8765/`. Triage, categories and tab order work only through it.

## Decisions

`pending` (not triaged yet) → `keep`, `review` (look again later), `drop`.
A repository can belong to several categories. Adding a category to a `pending` or `review` repository sets it to `keep`.
Deleting a category moves already triaged repositories that belonged only to it into `review`.
