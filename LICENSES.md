# Licences

What The Nightwatch is built from, and what each part asks of anyone who passes the program on. Read from the parts themselves unless marked "not checked". The Nightwatch's own code is under [PolyForm Noncommercial 1.0.0](LICENSE.md); the parts below keep their own licences.
Not legal advice.

| Part | Licence | In this repository? | When passing it on |
|---|---|---|---|
| Our own code (`app`, `agent`, `start.cmd`) | PolyForm Noncommercial 1.0.0 (`LICENSE.md`) | yes | keep that file and its notice; no commercial use |
| Pi 1.11.0 (earendil-works/pi) | MIT (`package.json`) | no, downloaded | include its copyright and licence text; the release zip holds no licence file, take it from its repository |
| Parts built into `pi.exe` (runtime and libraries) | not checked | no | check before shipping `pi.exe` ourselves; not needed while each user downloads it |
| llama.cpp | MIT (not checked against the release: it holds only `LICENSE-LLVM-OpenMP`) | no | include both licence texts |
| Nvidia CUDA files beside llama.cpp | Nvidia's own terms, not checked | no | let each user download them |
| Model Qwen4-35B-A3B, Unsloth's compressed file | Apache-2.0 (stated in the file) | no | include the licence text and any notice, and say that the file was changed (compressed) |
| Microsoft WebView2, 1.0.4402.50 (nuget.org, package sha256 CE932A5FC2E49A050839434EEC3D31F8FF0B7CB8E2FFCC79CB541B256F4B1F2B; three DLLs in `app\window`) | BSD-style, `app\window\WebView2-LICENSE.txt` | yes | keep that file beside the DLLs |
| ComfyUI 0.50.0, portable (Comfy-Org/ComfyUI) | GPL-3.0 (`LICENSE` in it); the parts packed with it were not checked | no, downloaded | a separate program we only talk to; let each user download it |
| Picture model Z-Image Turbo (Tongyi-MAI), files repacked by Comfy-Org | Apache-2.0 (stated on its page); its text reader (Qwen 3 4B) and `ae.safetensors` were not checked on their own | no | include the licence text; let each user download them |
| Video model Wan 2.2 TI2V 5B (Wan-AI), files repacked by Comfy-Org, with its text reader umt5 xxl and its VAE | Apache-2.0 (stated on its page); the text reader and VAE were not checked on their own | no | include the licence text; let each user download them |
| Its chat template, changed by us (`agent\template-think.jinja`) | Apache-2.0 like the model (text in `Apache-2.0.txt`) | yes | keep that text with it. It was changed from the original |

Downloaded by the installer from their makers on the user's PC. Nothing of them is in the installer file. Licences as their projects state them, not read part by part:

| Part | Licence |
|---|---|
| Python | PSF licence |
| Git for Windows (portable) | GPL-2.0 |
| Models Qwen3.5 9B and 4B, compressed files | Apache-2.0 |
| FFmpeg, a build with GPL parts | GPL |
| whisper.cpp and its speech model | MIT |
| Pandoc | GPL-2.0 or later |
| Typst | Apache-2.0 |
| ImageMagick | ImageMagick licence |
| DuckDB | MIT |
| pygame-ce | LGPL 2.1 |
| Phaser 3, three.js | MIT |
| Node.js | MIT, with parts under other terms; not checked |
| python-docx, openpyxl, python-pptx, et-xmlfile | MIT |
| pypdf, lxml | BSD-3-Clause |
| XlsxWriter | BSD-2-Clause |
| Pillow | MIT-CMU |
| typing-extensions | PSF-2.0 |
| pypdfium2, with PDFium | BSD-3-Clause, Apache-2.0 and those of its parts |
| pandas, NumPy, contourpy, cycler, kiwisolver, python-dateutil | BSD-3-Clause; NumPy with parts under other free terms |
| Matplotlib | its own, like the PSF licence |
| fonttools, pyparsing | MIT |
| packaging, tzdata | Apache-2.0 (packaging also BSD-2-Clause) |
| sherpa-onnx 1.13.8 | Apache-2.0; it speaks with espeak-ng, GPL-3.0 or later. Let each user download it. Not newer: version 2 leaves out words it does not know |
| Voices Kokoro v0.19, English | Apache-2.0 (`LICENSE` in it); the espeak-ng data beside it GPL-3.0 or later |

Services `app/web.py` asks when the user switches the web on (nothing of them is passed on with the program):

| Service | Terms |
|---|---|
| Marginalia Search | its shared key "public", often rate-limited. Results from its free keys are under CC-BY-NC-SA 4.0: not for commercial use. Shipped with the shared key, for non-commercial use |
| Google News (its feed for news readers) | no account; for personal use only. Its terms were not read in full |
| DuckDuckGo short answers, Stack Exchange, Open-Meteo | their public interfaces without an account; Open-Meteo's free one is for non-commercial use. Their terms were not read in full yet |
| GitHub and Wikipedia | their public interfaces without an account; their terms were not read yet |

Not used, and not to be copied from: free-claude-code (AGPL-3.0) and Claude Code (proprietary).
