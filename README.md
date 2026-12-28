# Nebula StarDeck

Локальний реєстр GitHub-зірок: тріаж, перевірка "живості" репозиторіїв, категорії з вкладками й drag-n-drop.
Лише стандартна бібліотека Python 3.10+ та [GitHub CLI](https://cli.github.com) (`gh auth login`).
Працює на Windows, macOS і Linux.

## Два репозиторії

Код і дані розділені, бо реєстр зірок персональний.

| Що | Де | Git |
|---|---|---|
| Код (ця папка) | `nebula-stardeck/` | публічний або приватний, на вибір |
| Дані: `stardeck.db`, `settings.json` | папка даних (див. нижче) | **обов'язково приватний** |

Папка даних створюється при першому запуску (`init`). У ній є власний `.gitignore`:
`settings.json` (персональний порядок вкладок і розмір пачки) і `site/` (згенерований HTML) не комітяться.

## Налаштування

Задайте папку даних змінною середовища `STARDECK_DATA_DIR`. Без неї використовується `<папка коду>/data`.

Windows (PowerShell, один раз):

```powershell
[Environment]::SetEnvironmentVariable("STARDECK_DATA_DIR", "D:\PersonalProjects\Astral_Alternative\data", "User")
```

macOS / Linux (додайте в `~/.zshrc` або `~/.bashrc`):

```sh
export STARDECK_DATA_DIR="$HOME/PersonalProjects/Astral_Alternative/data"
```

Потім `git init` у папці даних і приватний remote (наприклад, на GitHub з прапорцем private).

## Команди

Запускати з папки коду:

```
python -m stardeck init
python -m stardeck import-file <шлях/до/repos.txt>
python -m stardeck import-starred [--count 25]
python -m stardeck sync
python -m stardeck list [--decision pending|keep|review|drop]
python -m stardeck build
python -m stardeck serve [--open]
```

- `import-starred` бере наступну пачку зірок GitHub, яких ще немає в реєстрі (від найновіших).
- `sync` оновлює метадані: зірки, дата останнього пуша, архівність, ліцензія.
- Архівовані репозиторії автоматично отримують рішення `review`: їх треба переглянути, а не видаляти.
- `serve` запускає інтерфейс на `http://127.0.0.1:8765/`. Тріаж, категорії та порядок вкладок працюють лише через нього.

## Рішення у реєстрі

`pending` (ще не розібрано) → `keep` (залишити), `review` (переглянути), `drop` (відкинути).
Категорій у репозиторію може бути кілька. Категоризація репозиторію зі статусом `pending` або `review` переводить його в `keep`.
Видалення категорії переносить у `review` ті розібрані репозиторії, що були лише в ній.
