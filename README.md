<p align="center"><img src="app/icon.png" width="150" alt="The Nightwatch owl"></p>
<h1 align="center">The Nightwatch</h1>
<p align="center">An AI assistant that runs entirely on your own PC.<br>Leave it a list of jobs before bed, or just talk to it. No account, no subscription.</p>
<p align="center"><b>Early beta.</b> Free to use, change and share for non-commercial purposes (<a href="LICENSE.md">PolyForm Noncommercial</a>). Selling it is not allowed.</p>

## What it does

- **Works through a job list.** Put chores on the list and it does them one by one. Files it makes are saved in `Documents\The Nightwatch`.
- **Works on your project.** Jobs that belong to your project follow its rules. Work that fails your checks is undone.
- **Chats, from the PC or your phone.** Send it pictures, videos and documents.
- **Makes pictures and short video clips** (optional, Nvidia cards only).
- **Keeps to your PC.** The AI model runs locally. Web search is off until you turn it on.
- **Runs commands on your PC.** To do its jobs it writes files and runs commands by itself, without asking first. A guard checks each step.

## What you need

- Windows 11, 64-bit. No administrator rights.
- An Nvidia graphics card with 8 GB and 32 GB of memory is what it was built and tested on. The installer picks a smaller model for smaller PCs, but those setups are untested.
- Free disk space: about 40 GB for the main model, more for extras. The installer shows the exact figure before it downloads anything.

## Install

1. Download `The Nightwatch Setup.exe` from this repository's **Releases** page.
2. Run it. Windows will warn you because the file is not signed: choose **More info**, then **Run anyway**.
3. Check what it found about your PC, pick your extras, and start the download. If it breaks off, it continues where it stopped.
4. Open **The Nightwatch** from your desktop. The owl will show you round.

To update, run the newer Setup over the old one. To remove it, use Windows Settings, Installed apps. Your settings and its memories are kept unless you tick the box to delete them.

## The owl's eyes

| Eyes | Meaning |
|---|---|
| Grey, looking around | Idle, keeping watch |
| Green, on you | Working or answering |
| Amber | Jobs are paused |
| Red | Switched off or not connected |

## Before you rely on it

- **It makes mistakes.** Look over its work before you use it.
- **It runs commands as you, and the guard is only a word filter.** It is not a sandbox: it reads the text of each command and refuses the ones that look risky. That catches accidents, but a command worded another way can get past it, so don't give it work from people or pages you don't trust.
- **The phone page is for your home network only.** It is not encrypted. Anyone with its address can give it jobs, so keep the address to yourself.
- **"Work on my screen" is experimental.** It asks before every click. Read each question before you allow it.
- **Web search uses outside services** (listed in [LICENSES.md](LICENSES.md)), and your search words are sent to them. It is off until you turn it on. Some of them are free for personal, non-commercial use only, and the search engine uses a shared key that is often busy.

## Reporting problems

Open an issue in this repository. Say what you asked for, what happened, and what your PC has (processor, memory, graphics card). The **Live log** page shows each step; copy the lines that look wrong. Check them for anything private first.

## More

- [GUIDE.md](GUIDE.md): every feature, the settings file, and setting up without the installer.
- [LICENSES.md](LICENSES.md): what it is built from and on what terms.
