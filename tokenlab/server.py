"""Local stdio MCP interface to the same service used by the CLI."""
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from .service import Service


def create_server(service: Service | None = None) -> MCPServer:
    service = service or Service()
    server = MCPServer("TokenLab")

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
    def failed_workflows(repo: str, branch: str | None = None, limit: int = 5) -> str:
        """Summarize failed GitHub Actions runs with original evidence references."""
        return service.failed_workflows(repo, branch, limit)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))
    def get_evidence(ref: str, offset: int = 0, limit: int = 30) -> str:
        """Read original redacted log lines for a returned evidence reference."""
        return service.get_evidence(ref, offset, limit)

    return server


def main():
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
