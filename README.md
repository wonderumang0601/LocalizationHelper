# LocalizationHelper

Translate your Android app's `strings.xml` into any language with one command.

It reads `res/values/strings.xml` and writes a translated `res/values-XX/strings.xml` for every language: Hindi, French, German, Chinese and more.

- **Free.** You don't need an API key or an account.
- **One file.** It works on Windows, Mac and Linux.
- **Safe to rerun.** It only adds missing strings and never touches translations you already have.
- **Keeps placeholders.** `%s`, `%1$d`, `\n`, `<b>` tags and `{name}` are never changed, and are moved to the right place in the translated sentence.
- **Fast.** About 700 strings take roughly 20 seconds per language.
- **Supports** `<string>`, `<string-array>` and `<plurals>`.
- **Skips** `translatable="false"` strings and `@string/...` references.

## Quick start

1. Install [Python 3.8+](https://www.python.org/downloads/). On Windows, tick **"Add python.exe to PATH"**.
2. In Android Studio, open the **Terminal** tab at the bottom.
3. Download the script into your project. On Windows, type `curl.exe` instead of `curl`:
   ```
   curl -O https://raw.githubusercontent.com/wonderumang0601/LocalizationHelper/main/translate.py
   ```
4. Translate. Use `python3` on Mac/Linux:
   ```
   python translate.py hi fr de es
   ```
5. You'll get `res/values-hi/strings.xml`, `res/values-fr/strings.xml` and so on. Rebuild your app.

The sections below explain each step in more detail.

## Requirements

You need **Python 3.8 or newer**.

- **Mac / Linux:** Python is usually installed already. Check with `python3 --version`.
- **Windows:** install it from [python.org](https://www.python.org/downloads/). During setup, tick **"Add python.exe to PATH"**, then restart Android Studio.

## Setup (once per project)

Open your project in Android Studio and open the **Terminal** tab at the bottom (or **View → Tool Windows → Terminal**). It opens in your project's root folder. Run:

**Windows:**
```
curl.exe -O https://raw.githubusercontent.com/wonderumang0601/LocalizationHelper/main/translate.py
```
**Mac / Linux:**
```
curl -O https://raw.githubusercontent.com/wonderumang0601/LocalizationHelper/main/translate.py
```

This downloads `translate.py` into your project's root folder, next to `app/` and `settings.gradle`. You can also download the file from this page and copy it there yourself.

## Usage

On Windows, type `python`. On Mac/Linux, type `python3`.

**Add new languages.** This creates the `values-XX` folders for you:
```
python translate.py hi fr de es ar zh-CN pt-BR
```

**Update all the languages you already have.** Run this after adding new strings to `values/strings.xml`:
```
python translate.py
```

**Re-translate everything.** This overwrites existing translations:
```
python translate.py --force
```

**Update the script.** It tells you at the start when a newer version exists:
```
python translate.py --update
```

**Other options:**
```
python translate.py --res mymodule/src/main/res   # use a different module (found automatically if there is only one)
python translate.py --from en                     # set the source language (default: auto-detect)
```

While it runs, you see which language it is on and a progress bar:
```
[1/3] values-de (de)         706 translated
[2/3] values-fr (fr)         [#########-----------]  45%
```
When it finishes:
```
[1/3] values-de (de)         706 translated
[2/3] values-fr (fr)         706 translated
[3/3] values-hi (hi)         already up to date
Done. 1412 strings translated in 3 languages.
```

## Language codes

Use the normal language codes, and the script creates the Android folder names for you:

| You type | Folder created  | Language                |
|----------|-----------------|-------------------------|
| `hi`     | `values-hi`     | Hindi                   |
| `fr`     | `values-fr`     | French                  |
| `es`     | `values-es`     | Spanish                 |
| `ar`     | `values-ar`     | Arabic                  |
| `zh-CN`  | `values-zh-rCN` | Chinese (Simplified)    |
| `zh-TW`  | `values-zh-rTW` | Chinese (Traditional)   |
| `pt-BR`  | `values-pt-rBR` | Portuguese (Brazil)     |
| `in`/`id`| `values-in`/`values-id` | Indonesian      |

Folders that aren't languages, such as `values-night`, `values-v21` and `values-sw600dp`, are ignored.

## Good to know

- **Check the translations.** This is machine translation from Google Translate's free web endpoint. A short word without context can come out wrong, so have a native speaker review your important screens.
- **Your files are protected.** Each translated file is checked to be valid XML before it is saved, and saved in one step. If something goes wrong, or you press Ctrl+C, the existing file stays as it was.
- **Old error message?** If you see "wait a few minutes and run again" and no `[1/5]` counter, you have an old copy of the script. Download it again with the command in **Setup**.
- **Commit first.** Commit your project to git before running it, so you can review and undo the changes.
- **Rate limits are handled for you.** If Google is busy, the script switches to a second endpoint. If both are busy, it prints "Google is busy, retrying in 30 seconds..." and continues by itself. Just leave it running. If it still fails after about 8 minutes of retries, run the same command again later; languages that finished are not redone.
- **"python is not recognized"** on Windows means Python isn't installed or isn't on PATH. Reinstall it with **"Add python.exe to PATH"** ticked, then restart Android Studio. You can also try `py translate.py`.
- **"CERTIFICATE_VERIFY_FAILED"** on Mac means Python's certificates aren't installed. Run *Install Certificates.command* from your `Applications/Python 3.x` folder.
- **Comments aren't copied.** XML comments in `values/strings.xml` aren't copied to the translated files.

## License

MIT
