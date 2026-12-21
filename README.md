# SkyDesk AI — Personal Windows Desktop Agent

A Skydive-inspired, locally hosted AI desktop-agent starter for Windows 10/11. It combines a polished web dashboard with Groq tool-calling and a small set of real desktop actions.

## What works
- Natural-language task interface with Groq tool calling.
- Opens a safe allow-list of Windows apps (Notepad, Calculator, Chrome, Edge, VS Code, Explorer, Paint, Settings).
- Opens public URLs and Google searches in the default browser.
- Creates, reads and lists files inside the project's `workspace` folder only.
- Reports CPU, RAM and disk usage.
- Optional desktop typing and screenshot tools (requires local desktop permissions and dependencies).
- Voice input in supported Chrome browsers.

## Important limitations
This is a working starter, not a complete Skydive replacement. It does not yet have robust visual reasoning, unrestricted mouse navigation, reliable multi-app workflows, or guaranteed autonomous completion of every task. Browser navigation currently opens the browser; it does not inspect or interact with arbitrary page content. The agent is intentionally prevented from deleting files, reading outside its workspace, installing software, or executing arbitrary shell commands.

## Requirements
- Windows 10/11
- Python 3.10 or 3.11 recommended
- Internet connection and a Groq API key

## Setup (PowerShell)

```powershell
cd SkyDeskAI
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and add your key:

```env
GROQ_API_KEY=gsk_your_key_here
GROQ_MODEL=openai/gpt-oss-120b
```

Get a key from https://console.groq.com/keys. Keep it private. The dashboard Settings form can also accept a key for the current run only.

Start:

```powershell
python main.py
```

Open http://127.0.0.1:5055

## Optional Playwright browser installation
The current starter uses the system default browser for URL/search launching. If you later extend it with Playwright browser control, install a browser with:

```powershell
python -m playwright install chromium
```

## Safety
- The web server binds to `127.0.0.1` only; do not expose it publicly.
- File operations are restricted to `workspace`.
- Do not paste API keys into chat or commit `.env` to GitHub.
- Review any generated code before running it.
- Desktop typing sends keystrokes to whichever window is currently focused. Use it carefully.

## Project structure

```text
SkyDeskAI/
├── app/
│   ├── __init__.py
│   └── agent.py
├── static/
│   ├── app.js
│   └── style.css
├── templates/
│   └── index.html
├── workspace/
├── .env.example
├── .gitignore
├── main.py
├── requirements.txt
└── README.md
```
