"""Intégration ECC — 72 agents spécialisés dans AISATOU."""
import pathlib
import subprocess

_ECC_AGENTS_DIR = pathlib.Path.home() / ".claude/plugins/cache/ecc/ecc/2.2.3/agents"

_CAT_COLOR = {
    "reviewer":  "#00D4FF",
    "resolver":  "#FF6B6B",
    "architect": "#7C3AFF",
    "security":  "#FF9A3C",
    "marketing": "#FFD93D",
    "analysis":  "#4ECDC4",
    "ops":       "#6BCB77",
    "other":     "#A78BFA",
}

ECC_AGENTS: list[dict] = [
    # Reviewers
    {"id":"fastapi-reviewer",     "name":"FASTAPI",    "role":"FastAPI Reviewer",       "cat":"reviewer"},
    {"id":"python-reviewer",      "name":"PYTHON",     "role":"Python Reviewer",        "cat":"reviewer"},
    {"id":"code-reviewer",        "name":"CODE",       "role":"Code Reviewer",          "cat":"reviewer"},
    {"id":"react-reviewer",       "name":"REACT",      "role":"React Reviewer",         "cat":"reviewer"},
    {"id":"typescript-reviewer",  "name":"TYPESCRIPT", "role":"TypeScript Reviewer",    "cat":"reviewer"},
    {"id":"vue-reviewer",         "name":"VUE",        "role":"Vue.js Reviewer",        "cat":"reviewer"},
    {"id":"go-reviewer",          "name":"GOLANG",     "role":"Go Reviewer",            "cat":"reviewer"},
    {"id":"rust-reviewer",        "name":"RUST",       "role":"Rust Reviewer",          "cat":"reviewer"},
    {"id":"java-reviewer",        "name":"JAVA",       "role":"Java Reviewer",          "cat":"reviewer"},
    {"id":"kotlin-reviewer",      "name":"KOTLIN",     "role":"Kotlin Reviewer",        "cat":"reviewer"},
    {"id":"ruby-reviewer",        "name":"RUBY",       "role":"Ruby Reviewer",          "cat":"reviewer"},
    {"id":"php-reviewer",         "name":"PHP",        "role":"PHP Reviewer",           "cat":"reviewer"},
    {"id":"cpp-reviewer",         "name":"C++",        "role":"C++ Reviewer",           "cat":"reviewer"},
    {"id":"csharp-reviewer",      "name":"C#",         "role":"C# Reviewer",            "cat":"reviewer"},
    {"id":"django-reviewer",      "name":"DJANGO",     "role":"Django Reviewer",        "cat":"reviewer"},
    {"id":"flutter-reviewer",     "name":"FLUTTER",    "role":"Flutter Reviewer",       "cat":"reviewer"},
    {"id":"swift-reviewer",       "name":"SWIFT",      "role":"Swift Reviewer",         "cat":"reviewer"},
    {"id":"database-reviewer",    "name":"DATABASE",   "role":"DB Reviewer",            "cat":"reviewer"},
    {"id":"mle-reviewer",         "name":"ML-ENG",     "role":"ML Engineering Rev.",    "cat":"reviewer"},
    {"id":"rag-pipeline-reviewer","name":"RAG",        "role":"RAG Pipeline Reviewer",  "cat":"reviewer"},
    {"id":"healthcare-reviewer",  "name":"HEALTH",     "role":"Healthcare Reviewer",    "cat":"reviewer"},
    {"id":"fsharp-reviewer",      "name":"F#",         "role":"F# Reviewer",            "cat":"reviewer"},
    {"id":"gdscript-reviewer",    "name":"GODOT",      "role":"GDScript Reviewer",      "cat":"reviewer"},
    # Security
    {"id":"security-reviewer",    "name":"SECURITY",   "role":"Security Reviewer",      "cat":"security"},
    {"id":"opensource-forker",    "name":"FORK",       "role":"Open Source Forker",     "cat":"security"},
    {"id":"opensource-packager",  "name":"PACKAGE",    "role":"Open Source Packager",   "cat":"security"},
    {"id":"opensource-sanitizer", "name":"SANITIZE",   "role":"Open Source Sanitizer",  "cat":"security"},
    {"id":"network-config-reviewer","name":"NETCFG",   "role":"Network Config Reviewer","cat":"security"},
    # Build Resolvers
    {"id":"build-error-resolver",   "name":"BUILD",   "role":"Build Error Resolver",   "cat":"resolver"},
    {"id":"react-build-resolver",   "name":"RBUILD",  "role":"React Build Resolver",   "cat":"resolver"},
    {"id":"go-build-resolver",      "name":"GOBUILD", "role":"Go Build Resolver",      "cat":"resolver"},
    {"id":"rust-build-resolver",    "name":"RBLD",    "role":"Rust Build Resolver",    "cat":"resolver"},
    {"id":"java-build-resolver",    "name":"JBUILD",  "role":"Java Build Resolver",    "cat":"resolver"},
    {"id":"kotlin-build-resolver",  "name":"KBUILD",  "role":"Kotlin Build Resolver",  "cat":"resolver"},
    {"id":"dart-build-resolver",    "name":"DART",    "role":"Dart Build Resolver",    "cat":"resolver"},
    {"id":"django-build-resolver",  "name":"DJBLD",   "role":"Django Build Resolver",  "cat":"resolver"},
    {"id":"cpp-build-resolver",     "name":"CPBLD",   "role":"C++ Build Resolver",     "cat":"resolver"},
    {"id":"pytorch-build-resolver", "name":"TORCH",   "role":"PyTorch Resolver",       "cat":"resolver"},
    {"id":"swift-build-resolver",   "name":"SWBLD",   "role":"Swift Build Resolver",   "cat":"resolver"},
    {"id":"harmonyos-app-resolver", "name":"HARMONY",  "role":"HarmonyOS Resolver",    "cat":"resolver"},
    # Architects
    {"id":"architect",         "name":"ARCHITECT","role":"Software Architect",          "cat":"architect"},
    {"id":"code-architect",    "name":"CARCH",    "role":"Code Architect",              "cat":"architect"},
    {"id":"planner",           "name":"PLANNER",  "role":"Feature Planner",            "cat":"architect"},
    {"id":"a11y-architect",    "name":"A11Y",     "role":"Accessibility Architect",     "cat":"architect"},
    {"id":"network-architect", "name":"NETARCH",  "role":"Network Architect",           "cat":"architect"},
    {"id":"homelab-architect", "name":"HOMELAB",  "role":"Homelab Architect",           "cat":"architect"},
    # Analysis
    {"id":"code-explorer",        "name":"EXPLORE",  "role":"Code Explorer",           "cat":"analysis"},
    {"id":"code-simplifier",      "name":"SIMPLIFY", "role":"Code Simplifier",         "cat":"analysis"},
    {"id":"comment-analyzer",     "name":"COMMENT",  "role":"Comment Analyzer",        "cat":"analysis"},
    {"id":"commit-reviewer",      "name":"COMMIT",   "role":"Commit Reviewer",         "cat":"analysis"},
    {"id":"refactor-cleaner",     "name":"REFACTOR", "role":"Refactor Cleaner",        "cat":"analysis"},
    {"id":"silent-failure-hunter","name":"HUNTER",   "role":"Silent Failure Hunter",   "cat":"analysis"},
    {"id":"type-design-analyzer", "name":"TYPES",    "role":"Type Design Analyzer",    "cat":"analysis"},
    {"id":"pr-test-analyzer",     "name":"PR-TEST",  "role":"PR Test Analyzer",        "cat":"analysis"},
    {"id":"spec-miner",           "name":"SPEC",     "role":"Spec Miner",              "cat":"analysis"},
    {"id":"agent-evaluator",      "name":"EVALUATOR","role":"Agent Evaluator",         "cat":"analysis"},
    # Ops
    {"id":"chief-of-staff",       "name":"CHIEF",   "role":"Chief of Staff",           "cat":"ops"},
    {"id":"loop-operator",        "name":"LOOP",    "role":"Loop Operator",            "cat":"ops"},
    {"id":"harness-optimizer",    "name":"HARNESS", "role":"Harness Optimizer",        "cat":"ops"},
    {"id":"conversation-analyzer","name":"CONVANA", "role":"Conversation Analyzer",    "cat":"ops"},
    {"id":"e2e-runner",           "name":"E2E",     "role":"E2E Test Runner",          "cat":"ops"},
    {"id":"tdd-guide",            "name":"TDD",     "role":"TDD Guide",                "cat":"ops"},
    {"id":"network-troubleshooter","name":"NETFIX", "role":"Network Troubleshooter",   "cat":"ops"},
    {"id":"performance-optimizer","name":"PERF",    "role":"Performance Optimizer",    "cat":"ops"},
    {"id":"doc-updater",          "name":"DOCS",    "role":"Doc Updater",              "cat":"ops"},
    # Marketing
    {"id":"marketing-agent", "name":"MARKETING","role":"Marketing Agent",              "cat":"marketing"},
    {"id":"seo-specialist",  "name":"SEO",      "role":"SEO Specialist",               "cat":"marketing"},
    # GAN
    {"id":"gan-planner",   "name":"GAN-PLAN","role":"GAN Planner",                     "cat":"other"},
    {"id":"gan-generator", "name":"GAN-GEN", "role":"GAN Generator",                   "cat":"other"},
    {"id":"gan-evaluator", "name":"GAN-EVAL","role":"GAN Evaluator",                   "cat":"other"},
    # Other
    {"id":"docs-lookup",      "name":"LOOKUP",  "role":"Docs Lookup",                  "cat":"other"},
    {"id":"bengali-reviewer", "name":"BENGALI", "role":"Bengali Text Reviewer",        "cat":"other"},
]

for _a in ECC_AGENTS:
    _a["color"]  = _CAT_COLOR.get(_a["cat"], _CAT_COLOR["other"])
    _a["source"] = "ecc"
    _a["status"] = "idle"
    _a["model"]  = "gemini"


_VALID_IDS = {a["id"] for a in ECC_AGENTS}


def get_agent_system_prompt(agent_id: str) -> str:
    """Lit le system prompt de l'agent depuis son .md ECC (sans frontmatter)."""
    if agent_id not in _VALID_IDS:
        return f"You are a specialized AI agent. Answer in French."
    md = _ECC_AGENTS_DIR / f"{agent_id}.md"
    resolved = md.resolve()
    if not str(resolved).startswith(str(_ECC_AGENTS_DIR)):
        return "Invalid agent path."
    if not resolved.exists():
        return f"You are {agent_id}, a specialized AI agent from the ECC framework. Answer in French."
    text = resolved.read_text(encoding="utf-8", errors="replace")
    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            text = text[end + 3:].strip()
    return text + "\n\nRéponds toujours en français sauf si l'utilisateur écrit dans une autre langue."


def list_ecc_agents() -> list[dict]:
    return ECC_AGENTS


def run_ecc_agent_cli(agent_id: str, task: str, cwd: str = "") -> str:
    """Invoque un agent ECC via claude CLI pour les tâches lourdes (accès fichiers)."""
    if agent_id not in _VALID_IDS:
        return f"Agent inconnu : {agent_id}"
    safe_cwd: str | None = None
    if cwd:
        import pathlib
        resolved = pathlib.Path(cwd).resolve()
        if not resolved.exists() or not resolved.is_dir():
            return f"Répertoire invalide : {cwd}"
        safe_cwd = str(resolved)
    try:
        result = subprocess.run(
            ["claude", "--agent", f"ecc:{agent_id}", "-p", task, "--output-format", "text"],
            capture_output=True, text=True, timeout=120, cwd=safe_cwd,
        )
        return result.stdout.strip() if result.returncode == 0 else f"Erreur : {result.stderr.strip()}"
    except FileNotFoundError:
        return "claude CLI introuvable dans le PATH."
    except subprocess.TimeoutExpired:
        return f"Timeout 120s pour {agent_id}."
    except Exception as e:
        return f"Erreur subprocess : {e}"
