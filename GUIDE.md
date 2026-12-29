# The Nightwatch guide

[Jobs](#jobs) · [Chat](#chat) · [Pictures, video and sound](#pictures-video-and-sound) · [Extras](#extras) · [The web](#the-web) · [Your screen](#work-on-my-screen-experimental) · [Other AI agents](#other-ai-agents) · [Safety](#safety) · [Settings file](#settings-file) · [Without the installer](#setting-up-without-the-installer)

## Jobs

Every job starts as a chore in its own folder (`Documents\The Nightwatch` unless you change it). There it can read your project but not change it. When the job clearly belongs to your project, it starts again inside the project, under its rules and checks.

Tell it once, under **What he remembers**, what your project is called and which words belong to it.

- **Big jobs:** tick **Project** beside a new job and it first splits the work into steps on the list, where you can move or delete them. It does this by itself when a job turns out too big. Each step hears the goal and what earlier steps reported.
- **Failed steps:** later steps wait under **Done jobs** and go on once the failed one is repeated and done.
- **Folders:** if it needs a folder it may not use, it asks at the top of the page. Allowing works only at the PC; the job then goes back on the list by itself.
- **Questions for you:** what it can't decide, it asks.
- **The list:** delete one item with its x (on a phone, slide it left), send a waiting job to the top, or clear a whole list. Cleared jobs are kept in `data\cleared-jobs.txt`; cleared logs and talks are only hidden.
- **Planned:** have something done at a set time of day. The program has to be running.

**Your files.** In a project, work is committed with git. Failed work is reverted and unfinished work is put aside with `git stash`, so nothing is thrown away. Don't edit the same folder while it works: your uncommitted changes would be put aside with its own.

**Its results.** Files made by chores are listed under **Files he made**: tap to read text, PDF, Word, Excel, PowerPoint and pictures. Deleting one moves it to the Recycle Bin. A web page or game has a **Play** button (at the PC only).

**Its own tools.** When it keeps doing the same thing by hand, it may build a small tool in `data\tools`. A tool that fails its own check is removed.

## Chat

- **Casual** is for anything. **Project** is for questions and work in your project. Each keeps its own conversation for an hour of silence.
- **Urgent** messages are read at once, even during a job.
- **Help me word it:** ramble as long as you like (up to 40,000 letters, or five minutes of speech). It says what it understood, asks up to three questions, and writes the request. Nothing is sent until you press **Send this**.
- **Attachments:** pictures, videos (read as 8 still pictures) and PDF, Word, Excel, PowerPoint or text files (only their text is kept). They are deleted after a day unless you ask it to archive them.
- **Memory:** say "remember that..." or add it on the page. It goes into every talk and job.
- **Language:** choose it under **Language**. The page itself stays in English.

## Pictures, video and sound

- **Pictures** (add-on **Picture maker**): ask for one in the chat.
- **Video clips** (add-on **Video maker**): ask for a video. Clips are 2 seconds, silent, and take about a minute and a half on an 8 GB card.
- Both are deleted after a day unless you press **Save**. The language model steps aside while one is made.
- **Speaking and listening:** with **Transcripts and subtitles** there is a microphone beside the message field; with **Read aloud**, answers get a speaker button. Both work at the PC only. Recordings are deleted at once.

## Extras

Add them in the installer, or later under **Add-ons** at the bottom of the page, also from your phone. Each comes from its maker's fixed address and is checked before use.

| Extra | For | Built on |
|---|---|---|
| Office documents | Word, Excel, PowerPoint, PDF, scanned pages, converting between them | python-docx, openpyxl, python-pptx, pypdf, pypdfium2, Pandoc, Typst |
| Video and sound editing | Cut, join, shrink, convert | FFmpeg |
| Transcripts and subtitles | Speech to text | whisper.cpp |
| Read aloud | Text to speech, English only | sherpa-onnx, Kokoro |
| Photo batches | Many pictures at once | ImageMagick |
| Data | Questions about large tables | DuckDB |
| Charts and analysis | Figures and charts from tables | pandas, Matplotlib |
| Web coding | JavaScript projects | Node.js |
| Making games | Games in Python or the browser | pygame-ce, Phaser 3, three.js |
| Picture maker | Pictures from words (Nvidia) | ComfyUI, Z-Image Turbo |
| Video maker | 2-second clips from words (Nvidia, 18 GB) | ComfyUI, Wan 2.2 |

**Trying what it builds.** A hidden browser opens its pages and games, presses keys and looks at the result. It reaches only the page's own folder, not the internet.

**Porting other programs.** It has a short method for ports (the original is the truth; never invent a value) and can read game files and compare two screenshots. It only reads, and only in folders you gave it.

## The web

Off until you switch on **Web look-up**. Then it can search, read pages and read the news, up to 120 look-ups an hour. It opens only addresses that came from a search, a page or you, and downloads no files. Every look-up is listed on the page.

The general search (Marginalia) shares one free key among everybody and is often busy. With a free key of your own as `"search_key"` in the settings file it is reliable.

Web pages can be wrong, or try to steer the model. Check work that relies on them.

## Work on my screen (experimental)

At the PC only, and off until you switch it on. Pick one to three open windows and say what to do.

- **Show me where, I click** only rings the spot in red.
- **Do it** clicks and types, asking before it reads the windows and before every click, text and key. Sending, saving and deleting are shown in orange and wait two seconds.

Only your own mouse can press **Allow**. **Esc** or **Stop** ends it, as do your own typing or clicking, 40 steps, 20 minutes, or two minutes without an answer.

It refuses to buy, pay, order, sign in, agree, install, allow or permanently delete; to read or fill password, card or key fields; to work terminals, code editors, Explorer, Windows settings, password managers, remote control or other AI programs; and to continue when a window title mentions sign-in, banking or payment. These limits are in the program, not in the model's instructions. They go by the names on buttons (English, partly German, Spanish, French, Italian and Dutch), so a harmlessly named button that does harm is not caught. Its steps are logged in `data\screen.log`.

## Around the PC

- **Phone:** the page gives you a code to scan. Your phone must be on the same network. Windows asks once whether to allow network access.
- **Start with Windows:** a switch on the page (at the PC).
- **Switching off:** ask it to "switch the PC off at 2:00". The page shows it with a **Cancel** button.
- **Closing the window** leaves it running. **Quit** on the page ends it.
- **Updating:** **Control**, then **Update**, fetches the newest release and replaces only the program's files (the old ones are kept in `data\old-app`). If a release needs new parts, it asks you to run its Setup file instead. It restarts by itself. At each start it asks GitHub whether there is a newer version and shows a button if so; nothing is installed until you press it. To stop it looking, add `"update_check": false` to the settings file.

## Other AI agents

**Other agents**, off until you switch it on, lets another AI agent on this PC send it a question or task. Nothing goes over the network.

- MCP agents: register `python "<folder>\app\connect.py" --mcp` as a stdio server. It offers `send`, `read` and `status`.
- Others: `python "<folder>\app\connect.py" ask "your question"`.

Such requests run no commands or scripts except web look-ups, and can only read your project. An agent that can already run any command on your PC could reach your files without this.

## Safety

Before every step the guard (`app\guard.py`) decides. It refuses writing outside the allowed folders, pushing, installing, downloading and system commands, and it refuses everything if it fails itself. It judges the text of commands, so it guards against mistakes, not against an attacker.

## Settings file

`data\settings.json` in the program's folder. All entries are optional.

| Entry | What it does |
|---|---|
| `"server_command"` | How to start the model, as a list. Without it, start the server yourself. |
| `"context"` | The model's context size; match `--ctx-size` (default 131072). |
| `"check"` | A command that must succeed after each job, e.g. `"python test.py"`. The earlier commit is in `QWEN_BASE`. |
| `"before"` | A command run before each job, e.g. to fetch the newest version of your project. |
| `"rules"` | Files with your project's rules, read for every job. If one is missing, no job starts. |
| `"folders"` | More folders it may use: `[{"path": "D:\\notes", "write": false}]`. |
| `"never"` | Folders it may never write to. |
| `"programs"` | Python scripts outside the project that you trust it to run unchecked. |
| `"chores"` | The folder for chores. |
| `"commits"` | Show only commits whose message matches, e.g. `"^agent: "`. |
| `"phone"` | `true` serves the page to phones; the address with its key is in `data\phone-url.txt`. |
| `"make_way"` | A command that fails when the PC is needed for something else; the model is then unloaded. |

## Setting up without the installer

Needs Windows, Python 3, Git with Git Bash, and llama.cpp's server with a model that can use tools.

1. Unpack Pi 1.11.0 for Windows (`pi-windows-x64.zip`, from the releases of `github.com/earendil-works/pi`) into `programs\pi-1.11.0`. Compare its SHA256 with the release's `SHA256SUMS`.
2. Run `start.cmd` and pick your project folder on the page. It must be a git project with no uncommitted changes.
3. Set `"server_command"` in the settings file.

`python app\page.py --window` opens it in its own window. If the folder is a git clone, it updates itself at each start.

To build the installer: `python installer\build.py`.

Checks: `python -B app\guard.py --check`, `python -B app\coordinator.py --check`, and, with `QWEN_DATA` set to an empty folder, `python -B app\page.py --check`.
