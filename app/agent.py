import json
import os
import platform
import subprocess
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus

import psutil
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
WORKSPACE = (BASE_DIR / "workspace").resolve()
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are SkyDesk AI, a careful Windows desktop agent. Understand the user's natural-language request, plan, and use tools to complete it. Be concise and report what actually happened. Never claim an action succeeded unless its tool returned success. Work only inside the SkyDeskAI/workspace folder for file creation and edits. Do not access passwords, browser cookies, private account data, or banking. Do not delete files. Do not install software or run arbitrary shell commands. Ask the user to do those manually. For a coding project, create all necessary files in workspace and give exact run instructions. Use tools when useful; don't just describe actions. You may open apps and public websites. If a request needs a risky action, explain why you cannot do it and offer a safe alternative."""

TOOLS = [
    {"type": "function", "function": {"name": "open_app", "description": "Open a Windows application or common app by name (for example notepad, calculator, vscode, chrome, explorer).", "parameters": {"type": "object", "properties": {"app": {"type": "string"}}, "required": ["app"]}}},
    {"type": "function", "function": {"name": "open_website", "description": "Open a public website URL in the default browser.", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {"name": "web_search", "description": "Open a Google search for a query in the default browser.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "create_file", "description": "Create or overwrite a text file inside the SkyDesk workspace. Use relative paths only.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read a text file from the SkyDesk workspace. Use relative paths only.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "list_files", "description": "List files and folders in the SkyDesk workspace.", "parameters": {"type": "object", "properties": {"path": {"type": "string", "default": "."}}}}},
    {"type": "function", "function": {"name": "system_status", "description": "Get CPU, RAM, disk usage and Windows version.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "type_text", "description": "Type text into the currently focused desktop window. This is a real keyboard action.", "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}},
    {"type": "function", "function": {"name": "take_screenshot", "description": "Capture the current desktop screenshot and save it inside workspace as desktop_screenshot.png.", "parameters": {"type": "object", "properties": {}}}}
]

APP_ALIASES = {
    "notepad": ["notepad.exe"], "calculator": ["calc.exe"], "calc": ["calc.exe"],
    "chrome": ["cmd", "/c", "start", "", "chrome"], "edge": ["cmd", "/c", "start", "", "msedge"],
    "vscode": ["cmd", "/c", "start", "", "code"], "vs code": ["cmd", "/c", "start", "", "code"],
    "explorer": ["explorer.exe"], "file explorer": ["explorer.exe"],
    "paint": ["mspaint.exe"], "settings": ["cmd", "/c", "start", "", "ms-settings:"]
}

def safe_path(rel):
    target = (WORKSPACE / rel).resolve()
    if target != WORKSPACE and WORKSPACE not in target.parents:
        raise ValueError("Path is outside the workspace. Access blocked.")
    return target

def execute_tool(name, args, log):
    try:
        if name == "open_app":
            app = args["app"].strip().lower()
            cmd = APP_ALIASES.get(app)
            if not cmd:
                return {"ok": False, "error": "App not in safe launch list. Supported: Notepad, Calculator, Chrome, Edge, VS Code, Explorer, Paint, Settings."}
            subprocess.Popen(cmd, shell=False)
            log(f"Opened application: {args['app']}")
            return {"ok": True, "message": f"Launch requested for {args['app']}"}
        if name == "open_website":
            url = args["url"].strip()
            if not url.startswith(("https://", "http://")):
                url = "https://" + url
            webbrowser.open(url)
            log(f"Opened website: {url}")
            return {"ok": True, "url": url}
        if name == "web_search":
            url = "https://www.google.com/search?q=" + quote_plus(args["query"])
            webbrowser.open(url)
            log(f"Searching the web for: {args['query']}")
            return {"ok": True, "query": args["query"]}
        if name == "create_file":
            path = safe_path(args["path"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(args["content"], encoding="utf-8")
            log(f"Created/updated workspace file: {path.relative_to(WORKSPACE)}")
            return {"ok": True, "path": str(path.relative_to(WORKSPACE)), "bytes": path.stat().st_size}
        if name == "read_file":
            path = safe_path(args["path"])
            return {"ok": True, "path": args["path"], "content": path.read_text(encoding="utf-8")[:18000]}
        if name == "list_files":
            path = safe_path(args.get("path", "."))
            if not path.exists(): return {"ok": False, "error": "Folder does not exist"}
            items = []
            for p in list(path.iterdir())[:100]:
                items.append({"name": p.name, "type": "folder" if p.is_dir() else "file"})
            return {"ok": True, "items": items}
        if name == "system_status":
            disk = psutil.disk_usage(str(WORKSPACE.anchor))
            return {"ok": True, "cpu_percent": psutil.cpu_percent(interval=0.4), "ram_percent": psutil.virtual_memory().percent, "ram_total_gb": round(psutil.virtual_memory().total / 1024**3, 1), "disk_percent": disk.percent, "disk_free_gb": round(disk.free / 1024**3, 1), "os": platform.platform()}
        if name == "type_text":
            import pyautogui
            pyautogui.write(args["text"], interval=0.01)
            log("Typed text into the focused window")
            return {"ok": True, "message": "Text typed"}
        if name == "take_screenshot":
            import pyautogui
            out = WORKSPACE / "desktop_screenshot.png"
            pyautogui.screenshot().save(out)
            log("Saved desktop screenshot in workspace")
            return {"ok": True, "path": "desktop_screenshot.png"}
        return {"ok": False, "error": f"Unknown tool: {name}"}
    except Exception as exc:
        log(f"Tool error ({name}): {exc}")
        return {"ok": False, "error": str(exc)}

class GroqAgent:
    def __init__(self, api_key, model):
        self.api_key = api_key
        self.model = model

    def run(self, prompt, log):
        messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}]
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        for _ in range(10):
            body = {"model": self.model, "messages": messages, "tools": TOOLS, "tool_choice": "auto", "temperature": 0.2}
            response = requests.post(GROQ_URL, headers=headers, json=body, timeout=90)
            if response.status_code >= 400:
                raise RuntimeError(f"Groq API error {response.status_code}: {response.text[:1200]}")
            msg = response.json()["choices"][0]["message"]
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return msg.get("content") or "Task finished."
            for call in calls:
                fn = call["function"]["name"]
                try: args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError: args = {}
                log(f"Agent action: {fn}")
                result = execute_tool(fn, args, log)
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result, ensure_ascii=False)})
        return "I reached the maximum action limit for this run. Please check the task log and give me the next instruction."
