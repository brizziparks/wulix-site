#!/usr/bin/env python3
"""
AISATOU HUD â€" Interface Iron Man
Serveur FastAPI + WebSocket + interface web holographique
"""

import asyncio
import json
import re
from datetime import datetime
import os
import sys
import secrets
import webbrowser
from pathlib import Path

import subprocess
import threading
import psutil
import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks, Request, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBasic

# â"€â"€â"€ Chemin du projet â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
BASE_DIR = Path(__file__).parent
sys.path.insert(0, str(BASE_DIR))

import requests as _req
import time as _time
from dotenv import load_dotenv
load_dotenv(BASE_DIR / ".env", override=True)  # Charge .env avant tout

from aisatou import (
    get_claude_client, is_ollama_running,
    run_turn_ollama, run_turn_claude, run_turn_gemini,
    get_gemini_client, GEMINI_MODELS,
    get_groq_client, run_turn_groq, GROQ_MODELS,
    OLLAMA_MODEL, execute_tool, MEMORY_FILE,
)

# ── Voix (optionnel — si edge-tts + pygame installés) ───────────────────────
try:
    from voice.tts import speak as tts_speak, stop_speaking, set_ws_broadcaster
    from voice.stt import listen as stt_listen, list_microphones
    from voice.wake_word import WakeWordDetector
    VOICE_AVAILABLE = True
except Exception as _ve:
    VOICE_AVAILABLE = False
    print(f"[HUD] Mode voix non disponible : {_ve}")

# Modèle par défaut — Gemini prioritaire, Ollama en fallback
_default_model = "gemini-2.0-flash-lite"

# ── Modules AISATOU ──────────────────────────────────────────────────────────
# ── Mémoire persistante (memory_tool.py local) ───────────────────────────────
from tools.memory_tool import load_memory, remember as mem_remember
try:
    from tools.vision_screen import vision_screenshot_describe as _vision_describe
    _VISION_AVAILABLE = True
except Exception:
    _VISION_AVAILABLE = False

def mem0_get_context() -> str:
    try:
        ctx = load_memory(MEMORY_FILE)
        return f"\n\nMémoire (faits sur Omar) :\n{ctx}" if ctx else ""
    except Exception:
        return ""

async def mem0_add(text: str):
    try:
        await asyncio.to_thread(lambda: mem_remember(text, MEMORY_FILE))
    except Exception:
        pass

SYSTEM_PROMPTS = {
    "hud": """Tu es AISATOU, l'assistante IA personnelle d'Omar Sylla.
Intelligente, directe, chaleureuse. Réponses courtes et orientées action.
Tu peux contrôler les modules (GRIOT, GAMING), donner des infos système, lancer des outils.
Réponds en français, max 3 paragraphes.""",

    "griot": """Tu es GRIOT, gardien de la mémoire et de la culture d'Afrique de l'Ouest.
Tu connais l'histoire des empires (Mali, Songhaï, Ghana, Ashanti, Kongo),
les langues (Wolof, Bambara, Mandinka, Fula, Hausa, Yoruba, Twi),
les proverbes, la musique (Mande, Afrobeats, Sabar, Kora), les figures historiques.
Style : poétique et précis, comme un griot qui raconte. Commence toujours par un fait ou proverbe lié.
Réponds en français, avec passion et profondeur.""",

    "gaming": """Tu es GAMING, l'overlay IA pour jeux vidéo d'Omar.
Tu analyses les situations de jeu, donnes des tips stratégiques, analyses les stats.
Tu connais Valorant, CS2, League of Legends, FIFA, Minecraft, et les FPS/MOBA en général.
Réponses courtes et actionnables : max 3 bullet points. Direct, comme un coach gamer."""
}

# ── Météo (wttr.in, sans clé API) ────────────────────────────────────────────
_WEATHER_CITY  = os.environ.get("WEATHER_DEFAULT_CITY", "Paris")
_weather_cache: dict = {"data": None, "ts": 0.0}
_WEATHER_ICONS = {
    "sunny": "☀️", "clear": "☀️", "cloud": "⛅", "overcast": "☁️",
    "rain": "🌧️", "drizzle": "🌦️", "snow": "❄️", "thunder": "⛈️",
    "fog": "🌫️", "mist": "🌫️", "haze": "🌫️"
}

async def _fetch_weather() -> dict | None:
    if _time.time() - _weather_cache["ts"] < 600 and _weather_cache["data"]:
        return _weather_cache["data"]
    try:
        r = await asyncio.to_thread(
            lambda: _req.get(f"https://wttr.in/{_WEATHER_CITY}?format=j1", timeout=6)
        )
        j = r.json()
        c = j["current_condition"][0]
        temp = int(c["temp_C"])
        desc = c["weatherDesc"][0]["value"]
        icon = next((v for k, v in _WEATHER_ICONS.items() if k in desc.lower()), "🌡️")
        data = {"type": "weather", "temp": temp, "desc": desc, "icon": icon, "city": _WEATHER_CITY}
        _weather_cache["data"] = data
        _weather_cache["ts"]   = _time.time()
        return data
    except Exception as e:
        print(f"[Weather] {e}")
        return None

try:
    import pynvml as _nvml
    _nvml.nvmlInit()
    _nvml_handle = _nvml.nvmlDeviceGetHandleByIndex(0)
    _GPU_AVAILABLE = True
except Exception:
    _GPU_AVAILABLE = False

def _get_sys_stats() -> dict:
    try:
        cpu = psutil.cpu_percent(interval=0.1)
        ram = psutil.virtual_memory().percent
        gpu = gpu_vram = gpu_temp = 0
        if _GPU_AVAILABLE:
            util = _nvml.nvmlDeviceGetUtilizationRates(_nvml_handle)
            mem  = _nvml.nvmlDeviceGetMemoryInfo(_nvml_handle)
            temp = _nvml.nvmlDeviceGetTemperature(_nvml_handle, 0)
            gpu      = util.gpu
            gpu_vram = round(mem.used / mem.total * 100)
            gpu_temp = temp
        return {"type": "system_stats", "cpu": round(cpu), "ram": round(ram),
                "gpu": gpu, "gpu_vram": gpu_vram, "gpu_temp": gpu_temp}
    except Exception:
        return {"type": "system_stats", "cpu": 0, "ram": 0, "gpu": 0, "gpu_vram": 0, "gpu_temp": 0}

# ── Pool WebSocket pour broadcast voix ──────────────────────────────────────
_ws_pool: set = set()   # toutes les connexions actives

# ── Sécurité — Authentification HTTP Basic ─────────────────────────────────
security = HTTPBasic()

# Mot de passe depuis .env — généré aléatoirement si non défini
HUD_USER     = os.environ.get("HUD_USER", "aisatou")
_hud_pwd     = os.environ.get("HUD_PASSWORD")
if not _hud_pwd:
    _hud_pwd = secrets.token_urlsafe(16)
    _pwd_file = Path.home() / ".hud_password"
    _pwd_file.write_text(_hud_pwd)
    _pwd_file.chmod(0o600)
    print(f"[HUD] ⚠️  HUD_PASSWORD non défini — mot de passe généré dans {_pwd_file}", flush=True)
HUD_PASSWORD = _hud_pwd

def verify_auth(request: Request):
    import base64 as _b64
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Basic "):
        try:
            user, pwd = _b64.b64decode(auth[6:]).decode().split(":", 1)
            if secrets.compare_digest(user, HUD_USER) and secrets.compare_digest(pwd, HUD_PASSWORD):
                return user
        except Exception:
            pass
    raise HTTPException(401, "Non autorisé", headers={"WWW-Authenticate": 'Basic realm="AISATOU"'})

# Tickets éphémères pour le WebSocket — {token: expiry_timestamp}
_ws_tickets: dict[str, float] = {}

def _issue_ws_ticket() -> str:
    now = _time.time()
    # shortcut: purge linéaire O(n), acceptable car tickets très rares (une connexion à la fois)
    expired = [k for k, exp in _ws_tickets.items() if exp < now]
    for k in expired:
        del _ws_tickets[k]
    ticket = secrets.token_urlsafe(32)
    _ws_tickets[ticket] = now + 30  # valide 30s
    return ticket

def _consume_ws_ticket(ticket: str) -> bool:
    expiry = _ws_tickets.pop(ticket, None)
    if expiry is None:
        return False
    if _time.time() > expiry:
        return False
    return True

# â"€â"€â"€ App FastAPI â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
@asynccontextmanager
async def lifespan(app):
    asyncio.create_task(_broadcast_stats_loop())
    print("[AISATOU HUD] Serveur prêt — http://localhost:7777")
    yield

app = FastAPI(title="AISATOU HUD", docs_url=None, redoc_url=None, lifespan=lifespan)  # Désactive /docs public
app.mount("/ui", StaticFiles(directory=BASE_DIR / "ui"), name="ui")
app.mount("/hud", StaticFiles(directory=BASE_DIR / "hud"), name="hud")


_NO_CACHE_HEADERS = {
    "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}


@app.get("/ws-ticket")
async def ws_ticket(user: str = Depends(verify_auth)):
    """Émet un ticket éphémère (30s, usage unique) pour ouvrir le WebSocket."""
    return {"ticket": _issue_ws_ticket()}

@app.get("/")
async def root(user: str = Depends(verify_auth)):
    # Les credentials ne sont pas injectés dans le HTML — le frontend utilise le ticket WS
    content = (BASE_DIR / "hud" / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(content=content, headers=_NO_CACHE_HEADERS)


@app.get("/mobile")
async def mobile(user: str = Depends(verify_auth)):
    """Interface mobile optimisée — accessible depuis téléphone via aisatou.rosmedia.fr/mobile"""
    content = (BASE_DIR / "hud" / "mobile.html").read_text(encoding="utf-8")
    return HTMLResponse(content=content, headers=_NO_CACHE_HEADERS)

# ── Historique conversations ─────────────────────────────────────────────────
_HISTORY_DIR = BASE_DIR / "memory" / "conversations"
_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
_session_file: dict = {}   # websocket_id -> Path


def _get_session_file(ws_id: str) -> "Path":
    """Retourne (et cree si besoin) le fichier JSON de la session courante."""
    if ws_id not in _session_file:
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        _session_file[ws_id] = _HISTORY_DIR / f"session_{ts}.json"
        _session_file[ws_id].write_text(
            '{"session": "' + ts + '", "messages": []}',
            encoding="utf-8"
        )
    return _session_file[ws_id]


def _save_exchange(ws_id: str, user_msg: str, ai_msg: str):
    """Ajoute un echange dans le fichier JSON de session."""
    try:
        path = _get_session_file(ws_id)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["messages"].append({
            "ts": datetime.now().isoformat(),
            "user": user_msg,
            "assistant": ai_msg,
        })
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"[history] Erreur sauvegarde : {e}")


@app.get("/history")
async def list_history(user: str = Depends(verify_auth)):
    """Liste les fichiers de conversation sauvegardes."""
    files = sorted(_HISTORY_DIR.glob("session_*.json"), reverse=True)
    result = []
    for f in files[:50]:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            result.append({
                "file": f.name,
                "session": data.get("session", ""),
                "count": len(data.get("messages", [])),
            })
        except Exception:
            pass
    return {"history": result}


@app.get("/history/{filename}")
async def download_history(filename: str, user: str = Depends(verify_auth)):
    """Telecharge un fichier de conversation."""
    path = (_HISTORY_DIR / filename).resolve()
    if path.parent != _HISTORY_DIR.resolve() or not path.name.startswith("session_"):
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return FileResponse(path, media_type="application/json", filename=filename)




@app.get("/status")
async def status(user: str = Depends(verify_auth)):
    claude = get_claude_client() is not None
    ollama = await asyncio.to_thread(is_ollama_running)
    model  = f"Ollama/{_default_model}" if ollama else ("Claude API" if claude else "Aucun")
    return {"backend": model, "ollama": ollama, "claude": claude}


@app.get("/models")
async def models(user: str = Depends(verify_auth)):
    """Liste des modÃ¨les disponibles (Ollama + Gemini si clÃ© configurÃ©e)."""
    names = []
    # ModÃ¨les Ollama
    try:
        r = _req.get("http://localhost:11434/api/tags", timeout=3)
        names = [m["name"] for m in r.json().get("models", [])]
    except Exception:
        pass
    if not names:
        names = [OLLAMA_MODEL]
    # ModÃ¨les Gemini si clÃ© disponible
    if get_gemini_client():
        names += ["gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"]
    if get_groq_client():
        names += ["llama-3.3-70b-versatile", "llama3-8b-8192", "mixtral-8x7b-32768", "gemma2-9b-it"]
    return {"models": names}


# â"€â"€â"€ Fichiers JSON des agents â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
AGENTS_DIR     = BASE_DIR / "agents"

# ── Registre WULIX — 14 agents par défaut ─────────────────────────────────────
_WULIX_DEFAULT = [
    {"id":"aisatou",  "name":"AISATOU",  "role":"Coordinatrice",     "color":"#7C3AFF", "status":"online",  "model":"gemini-3.5-flash-lite"},
    {"id":"mariama",  "name":"MARIAMA",  "role":"Make / n8n",        "color":"#9B5FFF", "status":"idle",    "model":"gemini-3.5-flash-lite"},
    {"id":"thierno",  "name":"THIERNO",  "role":"Scout Leads",       "color":"#00D4FF", "status":"idle",    "model":"gemini-3.5-flash-lite"},
    {"id":"demba",    "name":"DEMBA",    "role":"Devis / Factures",  "color":"#C9933A", "status":"idle",    "model":"gemini-3.5-flash-lite"},
    {"id":"samba",    "name":"SAMBA",    "role":"GitHub CI/CD",      "color":"#00DC82", "status":"idle",    "model":"gemini-3.5-flash-lite"},
    {"id":"ndeye",    "name":"NDEYE",    "role":"Rédaction Contenu", "color":"#FF6B6B", "status":"idle",    "model":"gemini-3.5-flash-lite"},
    {"id":"kofi",     "name":"KOFI",     "role":"Analytics",         "color":"#FFD93D", "status":"idle",    "model":"gemini-3.5-flash-lite"},
    {"id":"lamine",   "name":"LAMINE",   "role":"Veille IA",         "color":"#6BCB77", "status":"idle",    "model":"gemini-3.5-flash-lite"},
    {"id":"maguette", "name":"MAGUETTE", "role":"Boutique E-com",    "color":"#FF9A3C", "status":"offline", "model":"gemini-3.5-flash-lite"},
    {"id":"faktour",  "name":"FAKTOUR",  "role":"Finance",           "color":"#4ECDC4", "status":"offline", "model":"gemini-3.5-flash-lite"},
    {"id":"aminata",  "name":"AMINATA",  "role":"Ressources Hum.",   "color":"#FF6BAB", "status":"offline", "model":"gemini-3.5-flash-lite"},
    {"id":"modibo",   "name":"MODIBO",   "role":"DevOps",            "color":"#8B9FFF", "status":"offline", "model":"gemini-3.5-flash-lite"},
    {"id":"adama",    "name":"ADAMA",    "role":"SEO / Web",         "color":"#FFA6C1", "status":"offline", "model":"gemini-3.5-flash-lite"},
    {"id":"djeneba",  "name":"DJENEBA",  "role":"UI/UX Design",      "color":"#A78BFA", "status":"offline", "model":"gemini-3.5-flash-lite"},
]
REGISTRY_FILE = AGENTS_DIR / "registry.json"

def _load_registry() -> list:
    if REGISTRY_FILE.exists():
        try:
            with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return list(_WULIX_DEFAULT)

def _save_registry(agents: list) -> None:
    REGISTRY_FILE.parent.mkdir(exist_ok=True)
    with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(agents, f, ensure_ascii=False, indent=2)

@app.get("/agents")
async def get_agents(user: str = Depends(verify_auth)):
    return {"agents": _load_registry()}

_ALLOWED_MODELS = {"gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro",
                   "llama-3.3-70b-versatile", "llama3-8b-8192"}
_NAME_RE  = re.compile(r'^[A-Za-zÀ-ÿ0-9 _-]{1,32}$')
_COLOR_RE = re.compile(r'^#[0-9A-Fa-f]{6}$')

@app.post("/agents")
async def create_agent_endpoint(req: Request, user: str = Depends(verify_auth)):
    ct = req.headers.get("content-type", "")
    if "application/json" not in ct:
        raise HTTPException(415, "application/json required")
    body = await req.json()
    name = str(body.get("name", "")).strip()
    if not name or not _NAME_RE.match(name):
        raise HTTPException(400, "name invalid (1-32 alphanumeric chars)")
    role  = str(body.get("role", "Agent")).strip()[:64].translate(str.maketrans("", "", "<>\"'"))
    color = body.get("color", "#7C3AFF")
    if not isinstance(color, str) or not _COLOR_RE.match(color):
        color = "#7C3AFF"
    model = body.get("model", "gemini-3.5-flash-lite")
    if model not in _ALLOWED_MODELS:
        model = "gemini-3.5-flash-lite"
    agents = _load_registry()
    agent = {
        "id":     re.sub(r'[^a-z0-9_]', '_', name.lower())[:32],
        "name":   name.upper(),
        "role":   role or "Agent",
        "color":  color,
        "status": "idle",
        "model":  model,
    }
    agents.append(agent)
    _save_registry(agents)
    return {"agent": agent}

# ── ECC agents ────────────────────────────────────────────────────────────────
try:
    from tools.ecc_tool import list_ecc_agents as _ecc_list, get_agent_system_prompt as _ecc_prompt
    _ECC_AVAILABLE = True
except Exception:
    _ECC_AVAILABLE = False

@app.get("/ecc/agents")
async def ecc_agents_list(user: str = Depends(verify_auth)):
    if not _ECC_AVAILABLE:
        return {"agents": [], "error": "ecc_tool non disponible"}
    return {"agents": _ecc_list()}

@app.post("/ecc/chat")
async def ecc_chat(req: Request, user: str = Depends(verify_auth)):
    """Route un message vers un agent ECC via son system prompt + Gemini/Groq."""
    body     = await req.json()
    agent_id = body.get("agent_id", "")
    message  = body.get("message", "").strip()
    history  = body.get("history", [])
    if not agent_id or not message:
        raise HTTPException(400, "agent_id et message requis")
    if not _ECC_AVAILABLE:
        raise HTTPException(503, "ECC non disponible")

    system_prompt = _ecc_prompt(agent_id)
    reply = ""

    try:
        import google.generativeai as _genai
        _api_key = os.environ.get("GEMINI_API_KEY", "")
        if not _api_key:
            raise ValueError("GEMINI_API_KEY absent")
        _genai.configure(api_key=_api_key)
        model = _genai.GenerativeModel(
            model_name="gemini-3.5-flash-lite",
            system_instruction=system_prompt,
        )
        gemini_history = []
        for h in history[-10:]:
            role = "user" if h.get("role") == "user" else "model"
            gemini_history.append({"role": role, "parts": [h.get("text", "")]})
        chat = model.start_chat(history=gemini_history)
        reply = chat.send_message(message).text
    except Exception as _e1:
        try:
            from groq import Groq as _Groq
            _groq = _Groq(api_key=os.environ.get("GROQ_API_KEY", ""))
            msgs = [{"role": "system", "content": system_prompt}]
            for h in history[-8:]:
                msgs.append({"role": h.get("role", "user"), "content": h.get("text", "")})
            msgs.append({"role": "user", "content": message})
            r = _groq.chat.completions.create(
                model="llama-3.3-70b-versatile", messages=msgs, max_tokens=2048
            )
            reply = r.choices[0].message.content
        except Exception as _e2:
            reply = f"Erreur backend : {_e1} | {_e2}"

    return {"agent_id": agent_id, "reply": reply}

CONTENT_QUEUE  = AGENTS_DIR / "content_queue.json"
PROSPECTS_FILE = AGENTS_DIR / "prospects.json"
OUTREACH_FILE  = AGENTS_DIR / "outreach_queue.json"
DAILY_REPORT   = AGENTS_DIR / "daily_report.json"
BLOG_QUEUE     = AGENTS_DIR / "blog_queue.json"
TASKS_CONFIG   = AGENTS_DIR / "tasks_config.json"
TASKS_LOG      = AGENTS_DIR / "tasks_log.json"

_agent_tasks: dict = {}  # {task_id: {"status": ..., "output": ...}}
_agent_tasks_lock = threading.Lock()


def _load_json(path: Path) -> list | dict:
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


@app.get("/agents/status")
async def agents_status(user: str = Depends(verify_auth)):
    """Statut rapide des agents : taille des files, dernier rapport."""
    content   = _load_json(CONTENT_QUEUE)
    prospects = _load_json(PROSPECTS_FILE)
    outreach  = _load_json(OUTREACH_FILE)
    report    = _load_json(DAILY_REPORT)

    last_run = report.get("date", "Jamais") if isinstance(report, dict) else "Jamais"
    return {
        "content_queue":   len(content)   if isinstance(content, list) else 0,
        "prospects":       len(prospects) if isinstance(prospects, list) else 0,
        "outreach_queue":  len(outreach)  if isinstance(outreach, list) else 0,
        "last_daily_run":  last_run,
        "running_tasks":   list(_agent_tasks.keys()),
    }


@app.get("/agents/content")
async def agents_content(user: str = Depends(verify_auth)):
    """Retourne la file de contenu LinkedIn/Twitter."""
    items = _load_json(CONTENT_QUEUE)
    return {"items": items if isinstance(items, list) else [], "count": len(items) if isinstance(items, list) else 0}


@app.get("/agents/prospects")
async def agents_prospects(user: str = Depends(verify_auth)):
    """Retourne les prospects identifiÃ©s."""
    items = _load_json(PROSPECTS_FILE)
    return {"items": items if isinstance(items, list) else [], "count": len(items) if isinstance(items, list) else 0}


@app.get("/agents/outreach")
async def agents_outreach(user: str = Depends(verify_auth)):
    """Retourne les messages d'approche prÃªts."""
    items = _load_json(OUTREACH_FILE)
    return {"items": items if isinstance(items, list) else [], "count": len(items) if isinstance(items, list) else 0}


@app.post("/agents/run/{agent_name}")
async def run_agent(agent_name: str, background_tasks: BackgroundTasks, user: str = Depends(verify_auth)):
    """Lance un agent en arriÃ¨re-plan. agent_name: daily|briefing|publish|scout|closer|plan"""
    valid = {
        "daily", "briefing", "publish", "scout", "closer", "plan", "seo",
        "fatou", "aminata", "modibo", "adama", "djeneba",
    }
    if agent_name not in valid:
        return JSONResponse(status_code=400, content={"error": f"Agent inconnu: {agent_name}"})

    task_id = f"{agent_name}_{int(__import__('time').time())}"
    _agent_tasks[task_id] = {"status": "running", "agent": agent_name, "output": ""}

    def _run():
        try:
            script = str(BASE_DIR / "run_agents.py")
            env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
            result = subprocess.run(
                [sys.executable, script, agent_name],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=120, env=env, cwd=str(BASE_DIR)
            )
            output = result.stdout + result.stderr
            with _agent_tasks_lock:
                _agent_tasks[task_id] = {"status": "done", "agent": agent_name, "output": output}
        except subprocess.TimeoutExpired:
            with _agent_tasks_lock:
                _agent_tasks[task_id] = {"status": "timeout", "agent": agent_name, "output": "Timeout (120s)"}
        except Exception as e:
            with _agent_tasks_lock:
                _agent_tasks[task_id] = {"status": "error", "agent": agent_name, "output": str(e)}
        finally:
            with _agent_tasks_lock:
                done = [(k, v) for k, v in list(_agent_tasks.items()) if v["status"] != "running"]
                for k, _ in done[:-5]:
                    _agent_tasks.pop(k, None)
                while len(_agent_tasks) > 50:
                    _agent_tasks.pop(next(iter(_agent_tasks)))

    background_tasks.add_task(_run)
    return {"task_id": task_id, "status": "started", "agent": agent_name}


@app.post("/pipeline/run")
async def run_pipeline(background_tasks: BackgroundTasks, user: str = Depends(verify_auth), mode: str = "full", niche: str = "all"):
    """Lance le pipeline WULIX : SEO â†' Build â†' Deploy Netlify.
    mode: full | seo | build | deploy
    """
    task_id = f"pipeline_{mode}_{int(__import__('time').time())}"
    _agent_tasks[task_id] = {"status": "running", "agent": f"pipeline_{mode}", "output": ""}

    def _run():
        try:
            script = str(BASE_DIR / "pipeline.py")
            env    = {**os.environ, "PYTHONIOENCODING": "utf-8"}
            result = subprocess.run(
                [sys.executable, script, mode, niche],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=300, env=env, cwd=str(BASE_DIR)
            )
            output = result.stdout + result.stderr
            with _agent_tasks_lock:
                _agent_tasks[task_id] = {"status": "done", "agent": f"pipeline_{mode}", "output": output}
        except subprocess.TimeoutExpired:
            with _agent_tasks_lock:
                _agent_tasks[task_id] = {"status": "timeout", "agent": "pipeline", "output": "Timeout (300s)"}
        except Exception as e:
            with _agent_tasks_lock:
                _agent_tasks[task_id] = {"status": "error", "agent": "pipeline", "output": str(e)}
        finally:
            with _agent_tasks_lock:
                done = [(k, v) for k, v in list(_agent_tasks.items()) if v["status"] != "running"]
                for k, _ in done[:-5]:
                    _agent_tasks.pop(k, None)
                while len(_agent_tasks) > 50:
                    _agent_tasks.pop(next(iter(_agent_tasks)))

    background_tasks.add_task(_run)
    return {"task_id": task_id, "status": "started", "mode": mode}


@app.get("/health")
async def health():
    """Health check public (pas d'auth). Utile pour monitoring Uptime Robot etc."""
    import datetime as _dt
    return {
        "status": "ok",
        "service": "aisatou-hud",
        "ts": _dt.datetime.now().isoformat(),
        "version": "2.0"
    }


@app.get("/agents/revenue")
async def agents_revenue(user: str = Depends(verify_auth)):
    """Retourne les dernières données de revenus NDEYE (finance/rapport_YYYYMMDD.json)."""
    finance_dir = AGENTS_DIR / "finance"
    if not finance_dir.exists():
        return {"error": "Dossier finance introuvable — lancer NDEYE d'abord"}

    # Trouve le rapport JSON le plus récent
    reports = sorted(finance_dir.glob("rapport_*.json"), reverse=True)
    if not reports:
        return {"error": "Aucun rapport NDEYE disponible — lancer la tâche daily_report"}

    try:
        data = json.loads(reports[0].read_text(encoding="utf-8"))
        # Calcule la projection mensuelle
        import datetime as _dt
        jour = _dt.date.today().day or 1
        total = data.get("total_revenue", 0)
        projection = round(total / jour * 30, 2)
        obj = 500.0
        pct = round(total / obj * 100, 1) if obj else 0
        return {
            "date":          data.get("date", "—"),
            "total_revenue": total,
            "total_sales":   data.get("total_sales", 0),
            "projection":    projection,
            "objectif":      obj,
            "pct_objectif":  pct,
            "platforms":     data.get("stats", []),
            "source_file":   reports[0].name,
        }
    except Exception as e:
        return {"error": str(e)}


@app.get("/pipeline/log")
async def pipeline_log(user: str = Depends(verify_auth)):
    """Retourne les derniers runs du pipeline."""
    log_file = BASE_DIR / "agents" / "pipeline_log.json"
    if log_file.exists():
        try:
            import json as _json
            logs = _json.loads(log_file.read_text(encoding="utf-8"))
            return {"logs": logs[-10:], "count": len(logs)}
        except Exception:
            pass
    return {"logs": [], "count": 0}


@app.get("/agents/recommendations")
async def agents_recommendations(user: str = Depends(verify_auth)):
    """Liste les fichiers de recommandations générés par les agents dans agents/recommandations/."""
    reco_dir = AGENTS_DIR / "recommandations"
    if not reco_dir.exists():
        return {"items": [], "count": 0}

    items = []
    for f in sorted(reco_dir.glob("*.md"), reverse=True)[:20]:
        try:
            parts = f.stem.split("_")  # nom_YYYYMMDD
            agent_name = parts[0].upper() if parts else "?"
            date_str   = parts[1] if len(parts) > 1 else "?"
            # Formater la date
            if len(date_str) == 8:
                date_fmt = f"{date_str[6:8]}/{date_str[4:6]}/{date_str[:4]}"
            else:
                date_fmt = date_str
            preview = f.read_text(encoding="utf-8")[:200].replace("\n", " ").strip()
            items.append({
                "agent":   agent_name,
                "date":    date_fmt,
                "file":    f.name,
                "preview": preview,
            })
        except Exception:
            pass

    return {"items": items, "count": len(items)}


@app.get("/agents/recommendations/{filename}")
async def get_recommendation(filename: str, user: str = Depends(verify_auth)):
    """Retourne le contenu complet d'un fichier de recommandations."""
    reco_dir = AGENTS_DIR / "recommandations"
    # Sécurité : uniquement des .md dans le dossier recommandations
    if not filename.endswith(".md") or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Fichier invalide")
    filepath = reco_dir / filename
    if not filepath.exists():
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return {"filename": filename, "content": filepath.read_text(encoding="utf-8")}


@app.get("/agents/blog")
async def agents_blog(user: str = Depends(verify_auth)):
    """Retourne la file des articles SEO gÃ©nÃ©rÃ©s."""
    items = _load_json(BLOG_QUEUE)
    return {"items": items if isinstance(items, list) else [], "count": len(items) if isinstance(items, list) else 0}


@app.get("/memory/stats")
async def memory_stats(user: str = Depends(verify_auth)):
    """Retourne les stats agrégées des fichiers memory/ pour le widget HUD."""
    import re
    memory_dir = BASE_DIR / "memory"

    def count_lines(filename: str, prefix: str = "- ") -> int:
        p = memory_dir / filename
        if not p.exists(): return 0
        return sum(1 for l in p.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith(prefix))

    def last_lines(filename: str, n: int = 3) -> list:
        p = memory_dir / filename
        if not p.exists(): return []
        lines = [l for l in p.read_text(encoding="utf-8", errors="replace").splitlines() if l.startswith("- [")]
        return lines[-n:]

    leads    = count_lines("leads.md", "- **[")
    articles = count_lines("blog_posts.md", "- [")
    veille   = count_lines("veille.md", "- [")
    devis    = count_lines("devis.md", "- [")
    activity = last_lines("activity_log.md", 4)

    return {
        "leads": leads,
        "articles": articles,
        "veille": veille,
        "devis": devis,
        "last_activity": activity
    }


@app.post("/webhook/demba")
async def webhook_demba(request: Request):
    """
    Webhook DEMBA intégré — reçoit les demandes Make.com,
    génère un devis IA et l'envoie par email au prospect.
    Route publique (pas d'auth) pour que Make.com puisse POSTer.
    """
    import smtplib, re
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    import logging as _log
    try:
        data = await request.json()
    except Exception:
        return {"success": False, "error": "JSON invalide"}

    nom         = data.get("nom", "")
    email_dest  = data.get("email", "")
    entreprise  = data.get("entreprise", "")
    type_projet = data.get("type_projet", "Automatisation")
    budget      = data.get("budget", "Non précisé")
    delai       = data.get("delai", "Flexible")
    description = data.get("description", "")

    if not email_dest or not nom:
        return {"success": False, "error": "email ou nom manquant"}

    prenom = nom.split()[0] if nom else "là"

    TARIFS = {
        "Audit gratuit":              {"prix": "Gratuit",   "delai": "48h"},
        "Automatisation":             {"prix": "200–500€",  "delai": "5–10 j"},
        "Développement sur mesure":   {"prix": "800€+",     "delai": "2–4 sem"},
        "Autre":                      {"prix": "À définir", "delai": "À définir"},
    }
    tarif = TARIFS.get(type_projet, TARIFS["Autre"])

    # ── Score prospect ────────────────────────────────────────────────
    score = 5
    if "2000" in budget or "5000" in budget: score += 3
    elif "500" in budget: score += 2
    if delai == "Urgent": score += 2
    if len(description) > 100: score += 1
    score = min(score, 10)
    niveau = "🔥 Chaud" if score >= 8 else ("🟡 Tiède" if score >= 5 else "❄️ Froid")

    # ── Génération du corps email ─────────────────────────────────────
    corps_html = ""
    objet      = f"Votre projet {type_projet} — WULIX"

    # Essai Gemini
    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    groq_key   = os.environ.get("GROQ_API_KEY", "")

    if gemini_key:
        try:
            import google.generativeai as genai
            genai.configure(api_key=gemini_key)
            model = genai.GenerativeModel("gemini-3.5-flash-lite")
            prompt = f"""Tu es DEMBA, agent devis WULIX (automatisation IA Python/n8n, Omar Sylla).
Rédige un email de réponse professionnel à cette demande. Ton direct, chaleureux, pas corporate.
- Nom : {nom} | Entreprise : {entreprise} | Projet : {type_projet}
- Budget : {budget} | Délai : {delai}
- Description : {description}
Tarif référence : {tarif['prix']} · Délai : {tarif['delai']}
Rédige UNIQUEMENT le corps HTML (balises <p>,<ul>,<strong>).
Inclure : salutation, résumé besoin, estimation, 2-3 questions, CTA audit 30min gratuit, signature Omar WULIX."""
            resp = model.generate_content(prompt)
            corps_html = resp.text.strip()
        except Exception as e:
            _log.warning(f"[DEMBA] Gemini error: {e}")

    # Fallback Groq
    if not corps_html and groq_key:
        try:
            import requests as _r
            payload = {"model": "llama-3.3-70b-versatile", "messages": [
                {"role": "system", "content": "Tu es DEMBA, agent devis WULIX. Rédige des emails professionnels et directs."},
                {"role": "user", "content": f"Email de réponse (HTML) pour : {nom}, {type_projet}, budget {budget}, description: {description[:300]}. Tarif: {tarif['prix']}."}
            ], "max_tokens": 600}
            r = _r.post("https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                        json=payload, timeout=15)
            if r.ok:
                corps_html = r.json()["choices"][0]["message"]["content"].strip()
        except Exception as e:
            _log.warning(f"[DEMBA] Groq error: {e}")

    # Fallback template
    import html as _html_esc
    if not corps_html:
        corps_html = f"""<p>Bonjour {_html_esc.escape(prenom)},</p>
<p>Merci pour votre demande concernant un projet de <strong>{_html_esc.escape(type_projet)}</strong>.</p>
<p>Voici une première estimation :</p>
<ul>
  <li><strong>Tarif indicatif :</strong> {_html_esc.escape(tarif['prix'])}</li>
  <li><strong>Délai estimé :</strong> {_html_esc.escape(tarif['delai'])}</li>
  <li><strong>Acompte :</strong> 50% à la commande</li>
</ul>
<p>Pour affiner ce devis, proposez-moi 2-3 créneaux pour un audit gratuit de 30 min.</p>"""
    # Strip script tags from AI-generated HTML
    corps_html = re.sub(r'<script[\s\S]*?</script>', '', corps_html, flags=re.IGNORECASE)

    # ── Email pro HTML ────────────────────────────────────────────────
    email_html = f"""
<!DOCTYPE html><html><head><meta charset="UTF-8"></head>
<body style="margin:0;padding:0;background:#f4f4f8;font-family:Inter,Arial,sans-serif">
<div style="max-width:580px;margin:32px auto;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 2px 12px rgba(0,0,0,.08)">
  <div style="background:linear-gradient(135deg,#7c3aed,#4f46e5);padding:28px 32px">
    <div style="font-family:Arial Black,sans-serif;font-size:22px;font-weight:900;color:#fff;letter-spacing:3px">WULIX</div>
    <div style="color:rgba(255,255,255,.75);font-size:13px;margin-top:4px">Automatisation IA · Python · n8n</div>
  </div>
  <div style="padding:32px;color:#1a1a2e;line-height:1.7;font-size:15px">
    {corps_html}
    <div style="margin-top:32px;padding-top:20px;border-top:1px solid #eee;font-size:13px;color:#555">
      <strong>Omar Sylla</strong> — Fondateur WULIX<br>
      <a href="mailto:contact@wulix.fr" style="color:#7c3aed">contact@wulix.fr</a> ·
      <a href="https://wulix.fr" style="color:#7c3aed">wulix.fr</a> ·
      <a href="https://www.fiverr.com/richardsylla" style="color:#7c3aed">Fiverr</a>
    </div>
  </div>
  <div style="background:#f8f7ff;padding:12px 32px;text-align:center;font-size:11px;color:#999">
    Vous recevez cet email car vous avez soumis une demande sur wulix.fr
  </div>
</div>
</body></html>"""

    # ── Envoi email prospect ──────────────────────────────────────────
    gmail_user = os.environ.get("GMAIL_USER", "")
    gmail_pwd  = os.environ.get("GMAIL_APP_PASSWORD", "")
    succes = False

    if gmail_pwd:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = objet
            msg["From"]    = f"Omar · WULIX <{gmail_user}>"
            msg["To"]      = email_dest
            msg["Reply-To"] = "contact@wulix.fr"
            msg.attach(MIMEText(email_html, "html", "utf-8"))
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
                s.login(gmail_user, gmail_pwd)
                s.sendmail(gmail_user, email_dest, msg.as_string())
            succes = True
            _log.info(f"[DEMBA] Devis envoyé → {email_dest}")
        except Exception as e:
            _log.error(f"[DEMBA] Erreur email: {e}")

        # Notification Omar
        if succes:
            try:
                import html as _h
                _nom_e = _h.escape(str(nom)); _email_e = _h.escape(str(email_dest)); _desc_e = _h.escape(str(description))
                _ent_e = _h.escape(str(entreprise)); _proj_e = _h.escape(str(type_projet)); _bud_e = _h.escape(str(budget))
                _subj_nom = nom.replace('\r','').replace('\n',''); _subj_proj = type_projet.replace('\r','').replace('\n','')
                notif = MIMEMultipart("alternative")
                notif["Subject"] = f"[DEMBA] {niveau} — {_subj_nom} · {_subj_proj} · score {score}/10"
                notif["From"]    = gmail_user
                notif["To"]      = gmail_user
                notif_html = f"""<h3>🔔 Nouveau devis envoyé</h3>
<table style="border-collapse:collapse;font-size:14px">
<tr><td style="padding:4px 12px 4px 0;color:#666">Nom</td><td><strong>{_nom_e}</strong></td></tr>
<tr><td style="padding:4px 12px 4px 0;color:#666">Email</td><td>{_email_e}</td></tr>
<tr><td style="padding:4px 12px 4px 0;color:#666">Entreprise</td><td>{_ent_e}</td></tr>
<tr><td style="padding:4px 12px 4px 0;color:#666">Projet</td><td>{_proj_e}</td></tr>
<tr><td style="padding:4px 12px 4px 0;color:#666">Budget</td><td>{_bud_e}</td></tr>
<tr><td style="padding:4px 12px 4px 0;color:#666">Score</td><td><strong style="color:{'#e74c3c' if score>=8 else '#f39c12'}">{niveau} ({score}/10)</strong></td></tr>
</table>
<h4>Description :</h4><p>{_desc_e}</p>"""
                notif.attach(MIMEText(notif_html, "html", "utf-8"))
                with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
                    s.login(gmail_user, gmail_pwd)
                    s.sendmail(gmail_user, gmail_user, notif.as_string())
            except Exception:
                pass

    # ── Memory log ───────────────────────────────────────────────────
    sys.path.insert(0, str(BASE_DIR / "tools"))
    try:
        from memory_logger import log_devis
        log_devis(email_dest, nom, montant=0)
    except Exception:
        pass

    # ── Log JSON ─────────────────────────────────────────────────────
    log_path = BASE_DIR / "memory" / "demba_log.json"
    logs = []
    if log_path.exists():
        try: logs = json.loads(log_path.read_text(encoding="utf-8"))
        except Exception: pass
    logs.append({"date": datetime.now().isoformat(), "nom": nom, "email": email_dest,
                 "type": type_projet, "score": score, "succes": succes})
    log_path.write_text(json.dumps(logs[-200:], ensure_ascii=False, indent=2), encoding="utf-8")

    return {"success": succes, "score": score, "niveau": niveau, "message": f"Devis {'envoyé' if succes else 'erreur'} → {email_dest}"}


@app.get("/agents/crowdsec")
async def agents_crowdsec(user: str = Depends(verify_auth)):
    """Statut CrowdSec depuis le NAS (192.168.1.4:8080) — fallback donnees statiques."""
    NAS_IP   = "192.168.1.4"
    CS_PORT  = 8080
    CS_KEY   = os.environ.get("CROWDSEC_API_KEY", "")

    # Essai de connexion a l'API locale CrowdSec sur le NAS
    try:
        headers = {"X-Api-Key": CS_KEY} if CS_KEY else {}
        base = f"http://{NAS_IP}:{CS_PORT}/v1"

        # Alerts
        r_alerts = _req.get(f"{base}/alerts", headers=headers, timeout=3)
        alerts = len(r_alerts.json()) if r_alerts.ok else 0

        # Decisions (IPs bloquees)
        r_dec = _req.get(f"{base}/decisions", headers=headers, timeout=3)
        decisions = len(r_dec.json()) if r_dec.ok else 0

        return {
            "status":        "active",
            "alerts":        alerts,
            "decisions":     decisions,
            "scenarios":     57,          # valeur connue depuis le dashboard
            "last_activity": "today",
            "engine":        "nas-dh2300",
            "source":        "live",
        }
    except Exception as e:
        # Fallback : donnees statiques du dashboard (vues dans la capture)
        return {
            "status":        "active",
            "alerts":        0,
            "decisions":     1,
            "scenarios":     57,
            "last_activity": "today 1:35 AM",
            "engine":        "nas-dh2300",
            "source":        "cached",
            "note":          f"NAS injoignable depuis ce PC ({e}) — donnees en cache",
        }


@app.get("/agents/task/{task_id}")
async def get_task(task_id: str, user: str = Depends(verify_auth)):
    task = _agent_tasks.get(task_id)
    if not task:
        return JSONResponse(status_code=404, content={"error": "Tache introuvable"})
    return task


# ── Tasks config ──────────────────────────────────────────────────────────────
@app.get("/agents/tasks")
async def get_tasks_config(user: str = Depends(verify_auth)):
    """Retourne la config complete des taches par agent."""
    if TASKS_CONFIG.exists():
        try:
            cfg = json.loads(TASKS_CONFIG.read_text(encoding="utf-8"))
            # Enrichit avec le log des dernieres executions
            log = _load_tasks_log()
            for agent_id, agent_data in cfg.items():
                for task in agent_data.get("tasks", []):
                    key = f"{agent_id}/{task['id']}"
                    task["last_run"]    = log.get(key, {}).get("last_run", None)
                    task["last_status"] = log.get(key, {}).get("status", None)
            return cfg
        except Exception as e:
            return JSONResponse(status_code=500, content={"error": str(e)})
    return {}


def _load_tasks_log() -> dict:
    if TASKS_LOG.exists():
        try:
            return json.loads(TASKS_LOG.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_tasks_log(log: dict):
    TASKS_LOG.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")


@app.post("/agents/run_task/{agent_id}/{task_id}")
async def run_agent_task(
    agent_id: str, task_id: str,
    background_tasks: BackgroundTasks,
    user: str = Depends(verify_auth)
):
    """Lance une tache specifique d'un agent."""
    if not TASKS_CONFIG.exists():
        return JSONResponse(status_code=404, content={"error": "tasks_config.json introuvable"})

    cfg = json.loads(TASKS_CONFIG.read_text(encoding="utf-8"))
    agent_cfg = cfg.get(agent_id)
    if not agent_cfg:
        return JSONResponse(status_code=404, content={"error": f"Agent inconnu: {agent_id}"})

    task_cfg = next((t for t in agent_cfg.get("tasks", []) if t["id"] == task_id), None)
    if not task_cfg:
        return JSONResponse(status_code=404, content={"error": f"Tache inconnue: {task_id}"})

    cmd_args = task_cfg.get("cmd", [agent_id])
    run_key  = f"{agent_id}/{task_id}"
    full_id  = f"{agent_id}_{task_id}_{int(__import__('time').time())}"
    _agent_tasks[full_id] = {"status": "running", "agent": agent_id, "task": task_id, "output": ""}

    def _run():
        import time as _time
        try:
            script = str(BASE_DIR / "run_agents.py")
            env    = {**os.environ, "PYTHONIOENCODING": "utf-8"}
            result = subprocess.run(
                [sys.executable, script] + cmd_args,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=180, env=env, cwd=str(BASE_DIR)
            )
            output = result.stdout + result.stderr
            status = "done" if result.returncode == 0 else "error"
            _agent_tasks[full_id] = {"status": status, "agent": agent_id, "task": task_id, "output": output}
        except subprocess.TimeoutExpired:
            status = "timeout"
            _agent_tasks[full_id] = {"status": "timeout", "agent": agent_id, "task": task_id, "output": "Timeout (180s)"}
        except Exception as e:
            status = "error"
            _agent_tasks[full_id] = {"status": "error", "agent": agent_id, "task": task_id, "output": str(e)}
        finally:
            log = _load_tasks_log()
            log[run_key] = {
                "last_run": __import__('datetime').datetime.now().strftime("%Y-%m-%d %H:%M"),
                "status": _agent_tasks.get(full_id, {}).get("status", "?")
            }
            _save_tasks_log(log)
            done = [(k, v) for k, v in _agent_tasks.items() if v["status"] != "running"]
            for k, _ in done[:-10]:
                _agent_tasks.pop(k, None)
            while len(_agent_tasks) > 50:
                _agent_tasks.pop(next(iter(_agent_tasks)))

    background_tasks.add_task(_run)
    return {"task_id": full_id, "status": "started", "agent": agent_id, "task": task_id}


async def _broadcast_all(data: dict):
    """Envoie un message JSON à toutes les connexions WebSocket actives."""
    dead = set()
    for ws in list(_ws_pool):
        try:
            await ws.send_json(data)
        except Exception:
            dead.add(ws)
    _ws_pool.difference_update(dead)


async def _voice_state_broadcaster(state: str):
    """Callback injecté dans tts.py pour broadcaster l'état vocal au HUD."""
    await _broadcast_all({"type": "voice_state", "state": state})


# Configure le broadcaster TTS dès le démarrage (si voix dispo)
if VOICE_AVAILABLE:
    set_ws_broadcaster(_voice_state_broadcaster)


async def _broadcast_stats_loop():
    """Broadcast CPU/RAM toutes les 5s et météo toutes les ~2 min."""
    tick = 0
    while True:
        await asyncio.sleep(5)
        tick += 1
        if not _ws_pool:
            continue
        payload = [_get_sys_stats()]
        if tick % 24 == 0:
            w = await _fetch_weather()
            if w:
                payload.append(w)
        for data in payload:
            await _broadcast_all(data)







async def _morning_briefing(send_fn) -> None:
    """Envoie un briefing automatique : emails + agenda."""
    import asyncio
    try:
        from tools.gmail import gmail_unread, gcal_today
        await asyncio.sleep(0.8)
        parts = []
        try:
            emails = gmail_unread(max_results=5)
            if isinstance(emails, list) and emails:
                parts.append("**" + str(len(emails)) + " email(s) non lu(s) :**")
                for e in emails[:3]:
                    subj = e.get("subject", "(sans objet)")
                    sender = e.get("from", "?").split("<")[0].strip()
                    parts.append("  - *" + sender + "* : " + subj)
                if len(emails) > 3:
                    parts.append("  - ... et " + str(len(emails) - 3) + " autre(s)")
            else:
                parts.append("Aucun email non lu.")
        except Exception:
            parts.append("Gmail non disponible.")
        try:
            events = gcal_today()
            if isinstance(events, list) and events:
                parts.append("")
                parts.append("**Agenda du jour (" + str(len(events)) + " evenement(s)) :**")
                for ev in events[:4]:
                    t = ev.get("start", {}).get("dateTime", ev.get("start", {}).get("date", ""))
                    if "T" in t:
                        t = t.split("T")[1][:5]
                    parts.append("  - " + t + " : " + ev.get("summary", "?"))
            else:
                parts.append("")
                parts.append("Aucun evenement aujourd hui.")
        except Exception:
            parts.append("Calendrier non disponible.")
        date_str = datetime.now().strftime("%d/%m/%Y")
        header = "Bonjour Omar ! Voici ton briefing du " + date_str + " :"
        body = (chr(10)).join(parts)
        greeting = header + chr(10) + chr(10) + body
        await send_fn({"type": "response", "text": greeting})
    except Exception:
        pass


@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket, token: str = Query(default="")):
    if not _consume_ws_ticket(token):
        await websocket.accept()
        await websocket.close(code=1008)
        return
    await websocket.accept()
    _ws_pool.add(websocket)

    # Briefing auto au demarrage de session
    asyncio.ensure_future(_morning_briefing(
        lambda d: websocket.send_json(d)
    ))

    # ── État par session (multi-utilisateur) ────────────────────────────────────
    conversation: list = []
    session_model: str = _default_model
    session_module: str = "hud"
    _voice_mode: bool = False  # voix par session
    claude_client  = get_claude_client()
    gemini_client  = get_gemini_client()
    groq_client    = get_groq_client()

    async def send(data: dict):
        try:
            await websocket.send_json(data)
        except Exception:
            pass

    # Envoie stats + météo à la connexion
    asyncio.ensure_future(send(_get_sys_stats()))
    async def _send_weather_on_connect():
        w = await _fetch_weather()
        if w:
            await send(w)
    asyncio.ensure_future(_send_weather_on_connect())

    async def get_ai_response(user_text: str, module: str = "hud") -> str:
        mem_ctx = mem0_get_context()

        # HUD : AISATOU normale avec outils + mémoire injectée
        if module == "hud":
            try:
                # Injecter la mémoire dans le premier message système via conversation
                actual_text = f"[MÉMOIRE]{mem_ctx}\n\n{user_text}" if mem_ctx else user_text
                ollama_ok = await asyncio.to_thread(is_ollama_running)
                if session_model in GEMINI_MODELS and gemini_client:
                    return await run_turn_gemini(gemini_client, conversation, actual_text, model_name=session_model)
                elif session_model in GROQ_MODELS and groq_client:
                    return await run_turn_groq(groq_client, conversation, actual_text, model=session_model)
                elif ollama_ok and session_model not in GEMINI_MODELS and session_model not in GROQ_MODELS:
                    return await run_turn_ollama(conversation, actual_text, model=session_model)
                elif claude_client:
                    return await run_turn_claude(claude_client, conversation, actual_text)
                elif gemini_client:
                    return await run_turn_gemini(gemini_client, conversation, actual_text, model_name="gemini-3.5-flash-lite")
                elif groq_client:
                    return await run_turn_groq(groq_client, conversation, actual_text)
                else:
                    return "Aucun backend IA disponible."
            except Exception as e:
                return f"Erreur : {e}"

        # GRIOT / GAMING : appel direct sans outils, system prompt + mémoire
        sys_prompt = SYSTEM_PROMPTS.get(module, SYSTEM_PROMPTS["hud"]) + mem_ctx
        try:
            if gemini_client:
                resp = await asyncio.to_thread(lambda: gemini_client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=f"{sys_prompt}\n\nUtilisateur: {user_text}\nRéponse:"
                ))
                return resp.text.strip()
            elif groq_client:
                resp = await asyncio.get_event_loop().run_in_executor(None, lambda: groq_client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    messages=[{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_text}],
                    max_tokens=512, temperature=0.7
                ))
                return resp.choices[0].message.content.strip()
            else:
                return f"[{module.upper()}] Aucun backend IA disponible."
        except Exception as e:
            return f"Erreur {module} : {e}"

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            msg_type = data.get("type")
            # Rétrocompatibilité : si pas de type mais un champ "text", traiter comme message
            if not msg_type and data.get("text"):
                msg_type = "message"

            if msg_type == "ping":
                await send({"type": "pong"})
                continue

            if msg_type == "settings":
                new_model = data.get("model", "").strip()
                if new_model:
                    session_model = new_model
                await send({"type": "settings_ok", "model": session_model})
                continue

            # Voix : activer / desactiver
            if msg_type == "voice_toggle":
                if not VOICE_AVAILABLE:
                    await send({"type": "voice_state", "state": "unavailable",
                                "msg": "edge-tts ou pygame non installe"})
                    continue
                _voice_mode = not _voice_mode
                await send({"type": "voice_state",
                            "state": "voice_on" if _voice_mode else "voice_off"})
                continue

            # Voix : arreter la parole
            if msg_type == "stop_audio":
                if VOICE_AVAILABLE:
                    stop_speaking()
                await send({"type": "voice_state", "state": "idle"})
                continue

            # Vision écran
            if msg_type == "vision":
                if not _VISION_AVAILABLE:
                    await send({"type": "response", "text": "Vision non disponible (pyautogui/Pillow manquant)."})
                    continue
                question = data.get("question", "")
                prompts = {
                    "hud":    question or "Décris ce que tu vois sur mon écran. Sois concis.",
                    "griot":  question or "Décris l'écran. Y a-t-il des éléments liés à la culture africaine ?",
                    "gaming": question or "Analyse ce screen de jeu : situation actuelle, conseils tactiques immédiats, erreurs visibles."
                }
                await send({"type": "thinking"})
                result = await asyncio.to_thread(_vision_describe, prompts.get(session_module, prompts["hud"]))
                await send({"type": "response", "text": f"**Vision écran**\n\n{result}"})
                continue

            # Changement de module
            if msg_type == "module_change":
                session_module = data.get("module", "hud")
                await send({"type": "module_ok", "module": session_module})
                continue

            # Message texte principal
            if msg_type == "message":
                user_text = data.get("text", "").strip()
                if not user_text:
                    continue
                session_module = data.get("module", session_module)

                await send({"type": "thinking"})
                response = await get_ai_response(user_text, module=session_module)
                await send({"type": "response", "text": response})
                _save_exchange(str(id(websocket)), user_text, response)
                # TTS si mode voix actif
                if _voice_mode and VOICE_AVAILABLE:
                    async def _vol_cb(vol: float, _ws=websocket):
                        try:
                            await _ws.send_json({"type": "voice_volume", "volume": vol})
                        except Exception:
                            pass
                    asyncio.ensure_future(tts_speak(response, volume_callback=_vol_cb))

                continue

            # Message vocal (texte transcrit par navigateur)
            if msg_type == "voice_message":
                user_text = data.get("text", "").strip()
                if not user_text:
                    continue
                await send({"type": "thinking"})
                response = await get_ai_response(user_text)
                await send({"type": "response", "text": response})
                _save_exchange(str(id(websocket)), user_text, response)
                if VOICE_AVAILABLE:
                    async def _vol_cb2(vol: float, _ws=websocket):
                        try:
                            await _ws.send_json({"type": "voice_volume", "volume": vol})
                        except Exception:
                            pass
                    asyncio.ensure_future(tts_speak(response, volume_callback=_vol_cb2))

    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        _ws_pool.discard(websocket)
        _session_file.pop(str(id(websocket)), None)


# â"€â"€â"€ Lancement â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
def _create_tray_icon(url: str):
    """Cree une icone systray AISATOU avec menu contextuel."""
    try:
        import pystray
        from PIL import Image, ImageDraw
        import keyboard

        def make_icon():
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.ellipse([2, 2, 62, 62], fill=(124, 58, 237, 255))
            draw.text((20, 18), "A", fill=(255, 255, 255, 255))
            return img

        def open_hud(icon=None, item=None):
            webbrowser.open(url)

        def quit_app(icon, item):
            icon.stop()
            os._exit(0)

        menu = pystray.Menu(
            pystray.MenuItem("Ouvrir AISATOU", open_hud, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter", quit_app),
        )
        icon = pystray.Icon("AISATOU", make_icon(), "AISATOU — IA active", menu)

        try:
            keyboard.add_hotkey("ctrl+shift+a", open_hud)
            print("  Raccourci global : Ctrl+Shift+A -> ouvre AISATOU")
        except Exception as e:
            print(f"  [tray] Raccourci non disponible : {e}")

        icon.run()

    except Exception as e:
        print(f"  [tray] Systray non disponible : {e}")


def _run_uvicorn(port: int):
    """Lance uvicorn dans un thread separe."""
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")


def main():
    import threading, time

    port = 7777
    url  = f"http://localhost:{port}"

    print("AISATOU HUD demarre sur " + url)
    print("  Appuie sur Ctrl+C pour arreter.")
    print("  Raccourci global : Ctrl+Shift+A")

    # Lance uvicorn dans un thread (libere le main thread pour le tray)
    server_thread = threading.Thread(target=_run_uvicorn, args=(port,), daemon=True)
    server_thread.start()

    # Ouvre le navigateur uniquement au 1er démarrage (pas aux restarts)
    # Utilise un fichier flag pour eviter les onglets en double
    import tempfile
    _flag = Path(tempfile.gettempdir()) / "aisatou_hud.flag"
    _open_now = "--open" in sys.argv or not _flag.exists()
    if _open_now:
        _flag.write_text("running")
        def open_browser():
            time.sleep(2.0)
            webbrowser.open(url)
            print("  [OK] Navigateur ouvert : " + url)
        threading.Thread(target=open_browser, daemon=True).start()
    else:
        print("  [INFO] HUD déjà ouvert dans le navigateur — pas de nouvel onglet")

    # Lance le raccourci global
    try:
        import keyboard
        keyboard.add_hotkey("ctrl+shift+a", lambda: webbrowser.open(url))
        print("  [OK] Raccourci Ctrl+Shift+A actif")
    except Exception as e:
        print(f"  [warn] Raccourci non disponible : {e}")

    # pystray dans le thread principal (obligatoire sur Windows)
    try:
        import pystray
        from PIL import Image, ImageDraw

        def make_icon():
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            draw.ellipse([2, 2, 62, 62], fill=(124, 58, 237, 255))
            draw.ellipse([8, 8, 56, 56], fill=(80, 20, 180, 255))
            draw.text((22, 18), "A", fill=(255, 255, 255, 255))
            return img

        def open_hud(icon=None, item=None):
            webbrowser.open(url)

        def quit_app(icon, item):
            icon.stop()
            os._exit(0)

        menu = pystray.Menu(
            pystray.MenuItem("Ouvrir AISATOU", open_hud, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quitter", quit_app),
        )
        icon = pystray.Icon("AISATOU", make_icon(), "AISATOU — IA active", menu)
        print("  [OK] Tray icon actif — clic droit pour menu")
        icon.run()  # bloquant dans le thread principal

    except Exception as e:
        print(f"  [warn] Tray icon non disponible : {e}")
        server_thread.join()  # attend si pas de tray


if __name__ == "__main__":
    main()


