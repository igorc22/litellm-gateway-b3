"""Serve o mcp-server-b3-finance por HTTP, só para testar o gateway.

O servidor original fala stdio e o repositório dele não é alterado. Este launcher importa o
create_server() de lá e roda o mesmo FastMCP em streamable-http. Rode com o Python do ambiente do MCP:

    ../mcp-server-b3-finance/.venv/Scripts/python.exe scripts/serve_mcp_b3.py

O container do LiteLLM chega aqui por host.docker.internal:8000/mcp.
"""

import os

from mcp.server.transport_security import TransportSecuritySettings
from mcp_server_b3.server import create_server

PORTA = int(os.environ.get("MCP_B3_PORT", "8000"))


def main() -> None:
    server = create_server()
    server.settings.host = "0.0.0.0"
    server.settings.port = PORTA
    # Sem isto o mcp recusa o Host host.docker.internal (proteção contra DNS rebinding)
    server.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=["localhost:*", "127.0.0.1:*", "host.docker.internal:*"],
        allowed_origins=["http://localhost:*", "http://127.0.0.1:*"],
    )
    server.run(transport="streamable-http")


if __name__ == "__main__":
    main()
