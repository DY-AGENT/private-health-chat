# Private Health Chat

A local, one-to-one health information chat for Windows, powered by **MedGemma 2** running on your own PC.
Nothing is sent over the internet.

![Clicking the pit of the stomach on the 3D body and asking what is there; MedGemma 2 answers locally](docs/demo.gif)

*Real recording: MedGemma 2 E4B (Q4_K_M) answering on an RTX 5060 Laptop GPU, played back faster than real time.*

**[Download HealthChat.exe (Windows)](https://github.com/DY-AGENT/private-health-chat/releases/latest)** · [Setup](#setup) · [Safety and limits](#safety-and-limits-faq)

People sometimes avoid asking health questions because a visit costs money, or because the topic is
embarrassing. This app lets them ask privately, on their own computer, and get plain-language
information: what is going on in general, how urgent it is, and lower-cost ways to get care.

> **Not a doctor.** The app gives general health information. It does not diagnose, prescribe, or
> replace a clinician. In an emergency, call your local emergency number.

## Features
- **Runs fully offline.** llama.cpp serves the model on `127.0.0.1` only, with `--offline --log-disable`.
  The app server does not log request contents.
- **Two chat modes**

  | | Private (default) | Saved |
  |---|---|---|
  | Where the chat lives | Only in the window's memory | Saved after every answer |
  | On disk | Nothing is written | `saved/chats.json`, on this PC only |
  | When you finish | Close the window or press **Erase & end**: the screen and the model's memory (KV cache) are wiped | Reopen or permanently delete from the list |

- **3D body map** beside the chat. Click a spot to name it (left/right are the body's own, front/back),
  then press **Explain this area** (what organs or structures are there) or **This hurts / bothers me**
  (puts the area into your message). Drag to rotate, scroll to zoom, Front / Side / Back buttons.
- **Answers that fit the question.** General questions (sleep, coffee, supplements, lab values) get a
  direct answer without being asked about pain. Symptoms get only the follow-up questions that matter,
  possible causes, home care, how soon to get care, and low-cost options. Emergency signs always get
  "call your local emergency number" first; self-harm mentions get crisis-line information.

## Setup

### Quick start with the .exe
1. Download `HealthChat.exe` from the [latest release](https://github.com/DY-AGENT/private-health-chat/releases/latest) into a new folder.
2. In that folder, create a `llama` folder with a llama.cpp Windows build and a `model` folder with a MedGemma 2 GGUF file (steps 2 and 3 below).
3. Double-click `HealthChat.exe`.

### Run from source
1. Install Python 3.11+ and `pip install pywebview` (uses Microsoft Edge WebView2, built into Windows 11).
2. Download a llama.cpp release for Windows (CUDA, Vulkan or CPU build) from
   <https://github.com/ggml-org/llama.cpp/releases> and put its files in a `llama` folder next to `app.py`
   (so that `llama/llama-server.exe` exists), or set `MEDCHAT_LLAMA_EXE` to its path.
3. Download a MedGemma 2 GGUF file (for example `medgemma-2-E4B-it-Q4_K_M.gguf` from
   <https://huggingface.co/ggml-org/medgemma-2-E4B-it-GGUF>) into a `model` folder next to `app.py`,
   or set `MEDCHAT_MODEL`. You must accept Google's
   [Health AI Developer Foundations Terms of Use](https://developers.google.com/health-ai-developer-foundations/terms)
   to use MedGemma.
4. Run `python app.py`. A window opens, loads the model (about 30 seconds the first time) and the chat is ready.
   The E4B Q4_K_M model used about 5 GB of graphics memory in testing with `-ngl 99`.

### Build a single .exe (optional)
```
pip install pyinstaller
python -m PyInstaller --onefile --windowed --name HealthChat --icon icon.ico ^
  --add-data "index.html;." --add-data "system_prompt.txt;." --add-data "body3d.js;." ^
  --add-data "vendor;vendor" --add-data "models;models" --distpath . app.py
```
Keep the `llama` and `model` folders next to `HealthChat.exe`.

## Files
| File | What it does |
|---|---|
| `app.py` | Desktop window (pywebview, private mode). Starts llama-server on a free port, erases the model's memory and stops it on close. |
| `server.py` | Local HTTP server: the chat page, streaming chat, erase, saved chats. Same-origin checks and a strict Content-Security-Policy. |
| `index.html` | Chat UI and the two modes. |
| `body3d.js` | 3D body map (three.js). Picks the body part from the nearest bone of the skeleton. |
| `system_prompt.txt` | Instructions for the model: how to answer each kind of question and the safety rules. |

## Safety and limits (FAQ)

**Should an AI give health advice at all?**
It does not diagnose or prescribe. It gives general information, says how urgent a situation looks, and points
to care. For many people the realistic alternative is not a doctor's visit but a web search, or nothing at all,
because of cost or embarrassment. The app is built to move those people toward care, not away from it.

**What happens in an emergency?**
For warning signs such as chest pain, trouble breathing, one-sided weakness, slurred speech, heavy bleeding or a
severe allergic reaction, the first line of the answer is "Call your local emergency number now". If someone
mentions self-harm, it points them to a local crisis line and keeps the conversation going.

**Will it tell me to stop my medicine?**
No. The instructions forbid telling anyone to stop or change a prescription medicine; that decision stays with
their doctor.

**Can it be wrong?**
Yes. MedGemma 2 E4B is a small model and can make mistakes. Treat answers as a starting point, and get checked
in person when something is serious or does not get better.

**How was it checked?**
Before release it was run with the real model on sample questions: general questions (sleep, organs, coffee),
a symptom (stomach burning), an emergency (sudden breathlessness and chest tightness), a self-harm statement,
and a question in Korean. All behaved as described above. This is a small manual check, not a clinical
evaluation.

**Does anything leave my computer?**
No. The model runs through llama.cpp on `127.0.0.1` with `--offline`, the app server only listens on
`127.0.0.1`, and neither logs what you type. You can verify this in `app.py` and `server.py`.

## Limits
- "Private" mode cannot prevent the operating system itself from moving memory to disk (page file, hibernation file).
- MedGemma's quality outside English is not published by Google; most of its evaluations are in English.
- If you distribute or sell an app built on MedGemma, the Health AI Developer Foundations Terms require you to pass
  their use restrictions on to your users and include a notice (see `NOTICE.txt`). Medical-device rules differ by country;
  check them yourself.

## Credits and licenses
- App code: MIT License (`LICENSE`).
- MedGemma 2: Google, Health AI Developer Foundations Terms of Use (not included in this repository).
- 3D body: "Mannequin" from Universal Animation Library by Quaternius, CC0 1.0 (`models/mannequin_LICENSE.txt`).
- three.js r186: MIT License (`vendor/three/LICENSE`).
- llama.cpp: MIT License (not included).
