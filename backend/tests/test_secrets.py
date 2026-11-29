from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP = {".env", ".venv", "node_modules", "__pycache__", ".pytest_cache", "dist", ".aws-sam"}


def test_gitignore_excludes_env_file():
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in text.splitlines()


def test_repository_files_do_not_contain_the_api_key():
    env_path = ROOT / ".env"
    key = ""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("GROQ_API_KEY="):
            key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        return
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in SKIP for part in path.parts):
            continue
        if path.suffix.lower() in {".png", ".svg", ".sqlite", ".pyc"}:
            continue
        if path.name == ".env":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if key in text:
            raise AssertionError(f"API key appeared in {path.relative_to(ROOT)}")
