<p align="center"><img src="app/icon.png" width="150" alt="The Nightwatch owl"></p>
<h1 align="center">The Nightwatch</h1>
<p align="center">An AI assistant that runs entirely on your own PC.<br>Leave it a list of jobs before bed, or just talk to it. No account, no subscription.</p>
<p align="center"><a href="../../releases/latest"><b>Download for Windows</b></a> &nbsp;&middot;&nbsp; <a href="GUIDE.md">Guide</a> &nbsp;&middot;&nbsp; <a href="../../issues">Report a problem</a></p>
<p align="center"><b>Version 0.1.0, early beta.</b> Free to use, change and share for non-commercial purposes (<a href="LICENSE.md">PolyForm Noncommercial</a>). Selling it is not allowed.</p>

<p align="center"><img src="docs/hero.png" alt="The Nightwatch on a PC and a phone, with example content"></p>

## What it does

- **Works through a job list.** Put chores on the list and it does them one by one, or at a time you set. Big jobs are split into steps.
- **Keeps its results.** Files it makes are saved in `Documents\The Nightwatch` and can be opened from the page.
- **Remembers.** It keeps short notes about you and how you like things done, which you can read and delete.
- **Works on your project.** Jobs that belong to your project follow its rules. Work that fails your checks is undone.
- **Chats, from the PC or your phone.** Casual or about your project. Send it pictures, videos and documents, and let it help you word a request.
- **Makes pictures and short video clips** (optional, Nvidia cards only).
- **Extras you can add:** office documents and PDF, video and sound editing, transcripts, read aloud, photo batches, data and charts, web coding and game making.
- **Tries what it builds** in a hidden browser, and can build small tools for itself.
- **Helps port programs:** reads game files and compares screenshots.
- **Keeps to your PC.** The AI model runs locally. Web search is off until you turn it on; on its own it only asks GitHub at each start whether there is a newer version.
- **Can work on your screen** (experimental, off by default), asking before every click.
- **Fits around you.** Start with Windows, switch the PC off at a time you name, or let other AI agents on your PC ask it things.
- **Runs commands on your PC.** To do its jobs it writes files and runs commands by itself, without asking first. A guard checks each step.

## On your phone

<p align="center"><img src="docs/phones.png" alt="The job list, chat and live log on a phone, with example content"></p>

<sub>Screenshots show made-up example content.</sub>

## What you need

- Windows 11, 64-bit. No administrator rights.
- An Nvidia graphics card with 8 GB and 32 GB of memory is what it was built and tested on. The installer picks a smaller model for smaller PCs, but those setups are untested.
- Free disk space: about 40 GB for the main model, more for extras. The installer shows the exact figure before it downloads anything.

## Install

1. Download `The Nightwatch Setup.exe` from the [latest release](../../releases/latest).
2. Run it. Windows will warn you because the file is not signed: choose **More info**, then **Run anyway**.
3. Check what it found about your PC, pick your extras, and start the download. If it breaks off, it continues where it stopped.
4. Open **The Nightwatch** from your desktop. The owl will show you around.

## Updating and removing

- **Update:** when there is a newer version, a button appears at the top of the page. Press it, or **Update** under **Control**. The Nightwatch restarts by itself; your settings, memories and job list stay.
- **Remove:** Windows Settings, Installed apps. Your settings and its memories are kept unless you tick the box to delete them.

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
