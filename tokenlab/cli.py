import argparse
import os
import sys

from .service import Service
from .github import GitHubError


def main():
    parser = argparse.ArgumentParser(prog="tokenlab")
    parser.add_argument("--session", default=os.getenv("TOKENLAB_SESSION"),
                        help="Required session identifier for local evidence access")
    sub = parser.add_subparsers(dest="action", required=True)
    failed = sub.add_parser("failed-workflows")
    failed.add_argument("repo")
    failed.add_argument("--branch")
    failed.add_argument("--limit", type=int, default=5)
    evidence = sub.add_parser("get-evidence")
    evidence.add_argument("ref")
    evidence.add_argument("--offset", type=int, default=0)
    evidence.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    if not args.session:
        parser.error("set TOKENLAB_SESSION or supply --session")
    try:
        service = Service(args.session)
        if args.action == "failed-workflows":
            print(service.failed_workflows(args.repo, args.branch, args.limit))
        else:
            print(service.get_evidence(args.ref, args.offset, args.limit))
    except (ValueError, PermissionError, GitHubError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

