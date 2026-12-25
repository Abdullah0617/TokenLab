import json
import secrets

from .config import Config
from .evidence import EvidenceStore
from .workflow import Workflow


class Service:
    def __init__(self, session: str | None = None, config: Config | None = None):
        self.config = config or Config.from_env()
        self.store = EvidenceStore(
            self.config.evidence_dir, session or secrets.token_urlsafe(24),
            self.config.evidence_ttl, self.config.token,
        )
        self.workflow = Workflow(self.config, self.store)

    def failed_workflows(self, repo: str, branch: str | None = None, limit: int = 5) -> str:
        return self.encode(self.workflow.failed_workflows(repo, branch, limit))

    def get_evidence(self, ref: str, offset: int = 0, limit: int = 30) -> str:
        return self.encode(self.store.get(ref, offset, limit, self.config.authorize))

    @staticmethod
    def encode(result: dict) -> str:
        return json.dumps(result, separators=(",", ":"), ensure_ascii=True)

