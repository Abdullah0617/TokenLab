"""Run TokenLab locally against a reproducible, synthetic CI failure."""
import json
from pathlib import Path
import tempfile

from .fixtures import development_case
from .replay import replay
from tokenlab.config import Config
from tokenlab.service import Service


def main():
    fixture, _ = development_case(0)
    with replay(fixture) as server, tempfile.TemporaryDirectory() as directory:
        config = Config(server.url, "replay-only-token", frozenset({fixture["repo"]}), Path(directory))
        service = Service(config=config)
        result = json.loads(service.failed_workflows(fixture["repo"]))
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
