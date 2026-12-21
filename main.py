import os
import threading
import uuid
from pathlib import Path
from flask import Flask, jsonify, render_template, request
from dotenv import load_dotenv
from app.agent import GroqAgent, WORKSPACE

load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET", "skydesk-local-development-key")
TASKS = {}
LOCK = threading.Lock()
DEFAULT_MODEL = "openai/gpt-oss-120b"
SUPPORTED_MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}

@app.get("/")
def home():
    return render_template("index.html")

@app.get("/api/config")
def config():
    key = app.config.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
    model = app.config.get("GROQ_MODEL") or os.getenv("GROQ_MODEL", DEFAULT_MODEL)
    return jsonify({"key_configured": bool(key), "model": model, "workspace": str(WORKSPACE)})

@app.post("/api/settings")
def settings():
    data = request.get_json(force=True)
    key = (data.get("api_key") or "").strip()
    model = (data.get("model") or DEFAULT_MODEL).strip()
    if not key:
        return jsonify({"error": "Please enter your Groq API key."}), 400
    if model not in SUPPORTED_MODELS:
        return jsonify({"error": "Please select a supported Groq model."}), 400
    # Keep key only in process memory; user can add it to .env for persistence.
    app.config["GROQ_API_KEY"] = key
    app.config["GROQ_MODEL"] = model
    return jsonify({"ok": True, "message": "API key saved for this running session."})

@app.post("/api/run")
def run_task():
    data = request.get_json(force=True)
    prompt = (data.get("prompt") or "").strip()
    if not prompt: return jsonify({"error": "Enter a task first."}), 400
    key = app.config.get("GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
    model = app.config.get("GROQ_MODEL") or os.getenv("GROQ_MODEL", DEFAULT_MODEL)
    if not key: return jsonify({"error": "Add your Groq API key using Settings first."}), 400
    task_id = str(uuid.uuid4())
    with LOCK: TASKS[task_id] = {"status": "running", "logs": ["SkyDesk agent started…"], "result": ""}
    def log(line):
        with LOCK: TASKS[task_id]["logs"].append(line)
    def worker():
        try:
            result = GroqAgent(key, model).run(prompt, log)
            with LOCK:
                TASKS[task_id]["status"] = "done"
                TASKS[task_id]["result"] = result
                TASKS[task_id]["logs"].append("Task completed.")
        except Exception as exc:
            with LOCK:
                TASKS[task_id]["status"] = "error"
                TASKS[task_id]["result"] = str(exc)
                TASKS[task_id]["logs"].append("Task stopped because of an error.")
    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"task_id": task_id})

@app.get("/api/task/<task_id>")
def task_status(task_id):
    with LOCK: task = TASKS.get(task_id)
    if not task: return jsonify({"error": "Task not found"}), 404
    return jsonify(task)

@app.get("/api/status")
def system_status():
    from app.agent import execute_tool
    result = execute_tool("system_status", {}, lambda _: None)
    return jsonify(result)

if __name__ == "__main__":
    print("\nSkyDesk AI is starting…")
    print("Open http://127.0.0.1:5055 in your browser")
    app.run(host="127.0.0.1", port=5055, debug=False, threaded=True)
