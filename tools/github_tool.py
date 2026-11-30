"""Outils GitHub pour AISATOU — API REST via GITHUB_TOKEN."""
import os
import re
from urllib.parse import quote
import requests

_REPO_RE = re.compile(r'^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$')
_STATES  = {"open", "closed", "all"}


def _validate_repo(repo: str) -> str | None:
    return repo if _REPO_RE.match(repo) else None

_TOKEN = os.getenv("GITHUB_TOKEN", "")
_API   = "https://api.github.com"
_HDR   = lambda: {"Authorization": f"Bearer {_TOKEN}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}


def _get(path: str, params: dict | None = None) -> dict | list:
    if not _TOKEN:
        return {"error": "GITHUB_TOKEN manquant dans .env"}
    r = requests.get(f"{_API}{path}", headers=_HDR(), params=params, timeout=15)
    return r.json()


def _post(path: str, body: dict) -> dict:
    if not _TOKEN:
        return {"error": "GITHUB_TOKEN manquant dans .env"}
    r = requests.post(f"{_API}{path}", json=body, headers=_HDR(), timeout=15)
    return r.json()


def list_repos(org: str = "") -> str:
    """Liste les repos de l'utilisateur (ou d'une org)."""
    path = f"/orgs/{org}/repos?per_page=30" if org else "/user/repos?per_page=30&sort=updated"
    data = _get(path)
    if isinstance(data, dict) and "error" in data:
        return data["error"]
    if isinstance(data, dict) and "message" in data:
        return f"Erreur GitHub : {data['message']}"
    lines = [f"- {r['full_name']} ({'privé' if r['private'] else 'public'}) — {r.get('description','')}" for r in data]
    return "\n".join(lines) if lines else "Aucun repo trouvé."


def list_issues(repo: str, state: str = "open") -> str:
    """Liste les issues d'un repo. repo = 'owner/repo'"""
    if not _validate_repo(repo):
        return "Format repo invalide (attendu: owner/repo)."
    safe_state = state if state in _STATES else "open"
    data = _get(f"/repos/{repo}/issues", params={"state": safe_state, "per_page": 20})
    if isinstance(data, dict):
        return f"Erreur : {data.get('message', data)}"
    lines = [f"#{i['number']} [{i['state']}] {i['title']}" for i in data if 'pull_request' not in i]
    return "\n".join(lines) if lines else "Aucune issue."


def create_issue(repo: str, title: str, body: str = "", labels: list | None = None) -> str:
    """Crée une issue. repo = 'owner/repo'"""
    if not _validate_repo(repo):
        return "Format repo invalide (attendu: owner/repo)."
    payload: dict = {"title": title, "body": body}
    if labels:
        payload["labels"] = labels
    data = _post(f"/repos/{repo}/issues", payload)
    if "html_url" in data:
        return f"Issue créée : {data['html_url']}"
    return f"Erreur : {data.get('message', data)}"


def list_prs(repo: str, state: str = "open") -> str:
    """Liste les pull requests d'un repo."""
    if not _validate_repo(repo):
        return "Format repo invalide (attendu: owner/repo)."
    safe_state = state if state in _STATES else "open"
    data = _get(f"/repos/{repo}/pulls", params={"state": safe_state, "per_page": 20})
    if isinstance(data, dict):
        return f"Erreur : {data.get('message', data)}"
    lines = [f"#{p['number']} {p['title']} ({p['head']['ref']} → {p['base']['ref']})" for p in data]
    return "\n".join(lines) if lines else "Aucune PR."


def get_file(repo: str, path: str, branch: str = "") -> str:
    """Lit le contenu d'un fichier dans un repo (retourne le texte décodé)."""
    import base64
    if not _validate_repo(repo):
        return "Format repo invalide (attendu: owner/repo)."
    safe_path = "/".join(quote(seg, safe="") for seg in path.lstrip("/").split("/"))
    params: dict = {}
    if branch:
        params["ref"] = branch
    data = _get(f"/repos/{repo}/contents/{safe_path}", params=params)
    if isinstance(data, dict) and data.get("encoding") == "base64":
        return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
    if isinstance(data, dict):
        return str(data.get("message", data))
    return "(contenu non décodable)"


def search_code(query: str, repo: str = "") -> str:
    """Cherche du code sur GitHub. query ex: 'verify_auth repo:owner/repo'"""
    q = f"{query} repo:{repo}" if repo else query
    data = _get(f"/search/code?q={quote(q)}&per_page=10")
    if isinstance(data, dict) and "items" in data:
        lines = [f"{i['repository']['full_name']} — {i['path']}" for i in data["items"]]
        return "\n".join(lines) if lines else "Aucun résultat."
    if isinstance(data, dict):
        return str(data.get("message", data))
    return "Aucun résultat."
