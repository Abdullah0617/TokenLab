"""Read-only GitHub Actions client with bounded pagination and downloads."""

from collections.abc import Iterator
import time
from urllib.parse import urljoin, urlsplit

import httpx

from .config import Config


class GitHubError(RuntimeError):
    pass


class GitHub:
    def __init__(self, config: Config):
        self.config = config
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "TokenLab/0.1",
        }
        if config.token:
            headers["Authorization"] = "Bearer " + config.token
        self.client = httpx.Client(headers=headers, timeout=config.timeout, follow_redirects=False)

    def close(self):
        self.client.close()

    def _origin(self, url: str):
        parsed = urlsplit(url)
        return parsed.scheme, parsed.hostname, parsed.port

    def _request(self, url: str, **kwargs):
        if self._origin(url) != self._origin(self.config.api_url):
            raise GitHubError("unexpected API origin")
        for attempt in range(3):
            try:
                response = self.client.get(url, **kwargs)
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise GitHubError("GitHub transport failed") from exc
                time.sleep(0.2 * (attempt + 1))
                continue
            rate_limited = response.status_code == 403 and (
                "Retry-After" in response.headers or response.headers.get("X-RateLimit-Remaining") == "0"
            )
            if (response.status_code in {429, 502, 503, 504} or rate_limited) and attempt < 2:
                try:
                    delay = float(response.headers.get("Retry-After", "0.5"))
                except ValueError:
                    delay = 0.5
                time.sleep(max(0, min(2, delay)))
                continue
            if response.status_code >= 400:
                raise GitHubError(f"GitHub returned HTTP {response.status_code}")
            return response
        raise GitHubError("request failed")

    def pages(self, path: str, key: str, params: dict | None = None) -> Iterator[dict]:
        url = self.config.api_url + path
        params = {"per_page": 100, **(params or {})}
        for _ in range(self.config.max_pages):
            response = self._request(url, params=params)
            try:
                items = response.json()[key]
                if not isinstance(items, list):
                    raise TypeError
            except (KeyError, ValueError, TypeError) as exc:
                raise GitHubError("invalid GitHub list response") from exc
            yield from items
            link = response.links.get("next")
            if not link:
                return
            url = urljoin(str(response.url), link["url"])
            params = None
        raise GitHubError("pagination limit reached")

    def runs(self, repo: str, branch: str | None):
        self.config.authorize(repo)
        params = {"status": "completed"}
        if branch:
            params["branch"] = branch
        return self.pages(f"/repos/{repo}/actions/runs", "workflow_runs", params)

    def jobs(self, repo: str, run_id: int, attempt: int):
        self.config.authorize(repo)
        return list(self.pages(
            f"/repos/{repo}/actions/runs/{run_id}/attempts/{attempt}/jobs", "jobs"
        ))

    def logs(self, repo: str, run_id: int, attempt: int) -> bytes:
        self.config.authorize(repo)
        url = self.config.api_url + f"/repos/{repo}/actions/runs/{run_id}/attempts/{attempt}/logs"
        # The API returns a signed download URL. Never forward the API credential
        # to the download host.
        response = self._request(url)
        if response.status_code not in {301, 302, 303, 307, 308}:
            raise GitHubError("expected log archive redirect")
        location = response.headers.get("Location")
        if not location:
            raise GitHubError("missing log archive URL")
        download = urljoin(url, location)
        parsed = urlsplit(download)
        if parsed.username or parsed.password or (
            parsed.scheme != "https" and self._origin(download) != self._origin(url)
        ):
            raise GitHubError("invalid archive download URL")
        try:
            with httpx.stream("GET", download, timeout=self.config.timeout,
                              follow_redirects=False, headers={"User-Agent": "TokenLab/0.1"}) as stream:
                if stream.status_code != 200:
                    raise GitHubError(f"archive download returned HTTP {stream.status_code}")
                data = bytearray()
                for chunk in stream.iter_bytes():
                    data.extend(chunk)
                    if len(data) > self.config.max_archive_bytes:
                        raise GitHubError("archive download limit exceeded")
                return bytes(data)
        except httpx.TransportError as exc:
            raise GitHubError("archive download failed") from exc

