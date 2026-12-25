"""Local replay API used by all benchmark interfaces."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import re
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
import zipfile


def archive(files: dict[str, str]) -> bytes:
    data = BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as zipped:
        for name, content in files.items():
            zipped.writestr(name, content)
    return data.getvalue()


class ReplayServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, fixture: dict, port: int = 0):
        super().__init__(("127.0.0.1", port), Handler)
        self.fixture = fixture
        self.requests = []
        self.remaining_failures = {key: list(value) for key, value in fixture.get("transient", {}).items()}
        self.lock = Lock()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, body=None, headers=None):
        if isinstance(body, bytes):
            data = body
            content_type = "application/zip"
        else:
            data = json.dumps(body or {}).encode()
            content_type = "application/json"
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def page(self, collection, key, query, path):
        page = max(1, int(query.get("page", ["1"])[0]))
        per_page = min(int(query.get("per_page", ["30"])[0]), self.server.fixture.get("page_size", 100))
        offset = (page - 1) * per_page
        headers = {}
        if offset + per_page < len(collection):
            from urllib.parse import urlencode
            parameters = {**query, "page": [str(page + 1)]}
            headers["Link"] = f'<{self.server.url}{path}?{urlencode(parameters, doseq=True)}>; rel="next"'
        self.reply(200, {"total_count": len(collection), key: collection[offset:offset + per_page]}, headers)

    def do_GET(self):
        split = urlsplit(self.path)
        path = split.path.removeprefix("/api/v3")
        query = parse_qs(split.query)
        fixture = self.server.fixture
        self.server.requests.append({"path": path, "query": query})
        with self.server.lock:
            failures = self.server.remaining_failures.get(path, [])
            failure = failures.pop(0) if failures else None
        if failure:
            return self.reply(failure, {"message": "transient replay failure"}, {"Retry-After": "0"})
        base = "/repos/" + fixture["repo"] + "/actions"
        if path == base + "/runs":
            runs = [run["metadata"] for run in fixture["runs"]]
            if "branch" in query:
                runs = [run for run in runs if run["head_branch"] == query["branch"][0]]
            if "status" in query:
                runs = [run for run in runs if query["status"][0] in {run["status"], run["conclusion"]}]
            return self.page(runs, "workflow_runs", query, path)
        match = re.fullmatch(re.escape(base) + r"/runs/(\d+)(?:/attempts/(\d+))?(/jobs|/logs)?", path)
        if match:
            run_id, attempt, action = match.groups()
            run = next((item for item in fixture["runs"]
                        if str(item["metadata"]["id"]) == run_id), None)
            if run is None:
                return self.reply(404)
            if attempt and int(attempt) != run["metadata"]["run_attempt"]:
                return self.reply(404)
            if action == "/jobs":
                if run.get("jobs_error"):
                    return self.reply(run["jobs_error"])
                return self.page(run["jobs"], "jobs", query, path)
            if action == "/logs":
                if run.get("logs_error"):
                    return self.reply(run["logs_error"])
                return self.reply(302, headers={"Location": self.server.url + "/download/run/" + run_id})
            return self.reply(200, run["metadata"])
        job_match = re.fullmatch(re.escape(base) + r"/jobs/(\d+)(/logs)?", path)
        if job_match:
            job_id, logs = job_match.groups()
            for run in fixture["runs"]:
                for job in run["jobs"]:
                    if str(job["id"]) == job_id:
                        if logs:
                            if run.get("logs_error"):
                                return self.reply(run["logs_error"])
                            return self.reply(302, headers={"Location": self.server.url + "/download/job/" + job_id})
                        return self.reply(200, job)
            return self.reply(404)
        match = re.fullmatch(r"/download/(run|job)/(\d+)", path)
        if match:
            kind, key = match.groups()
            for run in fixture["runs"]:
                if kind == "run" and str(run["metadata"]["id"]) == key:
                    return self.reply(200, archive(run["files"]))
                if kind == "job" and any(str(job["id"]) == key for job in run["jobs"]):
                    return self.reply(200, "\n".join(run["files"].values()).encode())
        if path in {"/", ""}:
            return self.reply(200, {"current_user_url": self.server.url + "/user"})
        if path == "/user":
            return self.reply(200, {"login": "tokenlab-replay", "id": 1})
        self.reply(404, {"message": "fixture endpoint missing"})


@contextmanager
def replay(fixture: dict):
    server = ReplayServer(fixture)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join()

