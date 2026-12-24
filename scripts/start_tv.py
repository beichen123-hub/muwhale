"""Start CineFlow plus the isolated QR authorization component with a local random secret."""
from pathlib import Path
import os
import secrets
import subprocess

root = Path(__file__).resolve().parent.parent
secret = root / ".env.tv"
if not secret.exists():
    fd = os.open(secret, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("CINEFLOW_TV_PASSWORD=" + secrets.token_hex(32) + "\n")
cmd = ["docker", "compose"]
if (root / ".env").exists():
    cmd += ["--env-file", ".env"]
cmd += ["--env-file", ".env.tv", "-f", "docker-compose.yml", "-f", "docker-compose.tv.yml", "up", "-d"]
raise SystemExit(subprocess.call(cmd, cwd=root))
