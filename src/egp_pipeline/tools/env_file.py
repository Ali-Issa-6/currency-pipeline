"""Create a local ``.env`` from ``.env.example`` with freshly generated secrets.

Run with ``just env`` (or ``uv run python -m egp_pipeline.tools.env_file``).
An existing ``.env`` is never overwritten.
"""

import base64
import secrets
import sys
from collections.abc import Callable
from pathlib import Path

_GENERATORS: dict[str, Callable[[], str]] = {
    "AIRFLOW_JWT_SECRET": lambda: secrets.token_urlsafe(48),
    # Same format as cryptography.fernet.Fernet.generate_key().
    "AIRFLOW_FERNET_KEY": lambda: base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
}


def fill_secrets(template: str) -> str:
    """Return ``template`` with every empty known secret line given a new random value."""
    out: list[str] = []
    for line in template.splitlines(keepends=True):
        name, sep, value = line.rstrip("\r\n").partition("=")
        if sep and not value and name in _GENERATORS:
            newline = line[len(line.rstrip("\r\n")) :]
            line = f"{name}={_GENERATORS[name]()}{newline}"
        out.append(line)
    return "".join(out)


def create_env_file(project_dir: Path) -> bool:
    """Write ``project_dir/.env`` from ``.env.example``. Return False if it already exists."""
    target = project_dir / ".env"
    if target.exists():
        return False
    template = (project_dir / ".env.example").read_text(encoding="utf-8")
    target.write_text(fill_secrets(template), encoding="utf-8")
    return True


def main() -> int:
    """CLI entry point: create ``.env`` in the current directory."""
    if create_env_file(Path.cwd()):
        print("Created .env with generated secrets.")
    else:
        print(".env already exists; left unchanged.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
