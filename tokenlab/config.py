from dataclasses import dataclass
import os
from pathlib import Path
import re
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Config:
    api_url: str
    token: str
    repositories: frozenset[str]
    evidence_dir: Path
    evidence_ttl: int = 3600
    evidence_budget: int = 2000
    max_archive_bytes: int = 16 * 1024 * 1024
    max_expanded_bytes: int = 32 * 1024 * 1024
    max_entries: int = 1000
    max_log_lines: int = 200000
    max_pages: int = 20
    timeout: float = 20
    concurrency: int = 4

    @classmethod
    def from_env(cls) -> "Config":
        url = os.getenv("TOKENLAB_API_URL", "https://api.github.com").rstrip("/")
        parsed = urlsplit(url)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
        ):
            raise ValueError("GitHub API requires HTTPS or a loopback replay server")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("invalid API base URL")
        return cls(
            api_url=url,
            token=os.getenv("TOKENLAB_GITHUB_TOKEN", ""),
            repositories=frozenset(
                repo.strip().lower()
                for repo in os.getenv("TOKENLAB_REPOS", "").split(",")
                if repo.strip()
            ),
            evidence_dir=Path(os.getenv("TOKENLAB_EVIDENCE_DIR", ".tokenlab/evidence")),
        )

    def authorize(self, repo: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("expected owner/repository")
        if any(part in {".", ".."} for part in repo.split("/")):
            raise ValueError("invalid repository")
        if repo.lower() not in self.repositories:
            raise PermissionError("repository is outside the configured allowlist")

