# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.28", "pyyaml>=6", "python-dotenv>=1.0"]
# ///
"""Confere se o gateway tem o servidor MCP e os agentes do servidores.yaml, com as permissões de cada um.

As chaves e o time são conferidos pelo próprio bootstrap: rodado de novo, ele diz "igual" quando nada difere.
"""

import argparse
import sys
from pathlib import Path

import httpx
import yaml
from dotenv import dotenv_values

RAIZ = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:4000")
    args = parser.parse_args()
    master_key = dotenv_values(RAIZ / ".env").get("LITELLM_MASTER_KEY")
    cliente = httpx.Client(base_url=args.url, headers={"Authorization": f"Bearer {master_key}"}, timeout=60)
    esperado = yaml.safe_load((RAIZ / "servidores.yaml").read_text(encoding="utf-8"))
    problemas = []

    servidores = {s["server_name"]: s for s in cliente.get("/v1/mcp/server").json()}
    for nome, config in esperado["mcp_servers"].items():
        atual = servidores.get(nome)
        if atual is None:
            problemas.append(f"servidor {nome}: ausente")
        elif atual["server_id"] != config["server_id"] or atual["url"] != config["url"]:
            problemas.append(f"servidor {nome}: id ou url diferente")
        else:
            print(f"servidor {nome}: ok ({atual['url']})")

    agentes = {a["agent_name"]: a for a in cliente.get("/v1/agents").json()}
    for config in esperado["agents"]:
        nome = config["agent_name"]
        atual = agentes.get(nome)
        if atual is None:
            problemas.append(f"agente {nome}: ausente")
            continue
        url = (atual.get("agent_card_params") or {}).get("url")
        tools = ((atual.get("object_permission") or {}).get("mcp_tool_permissions")) or None
        if url != config["agent_card_params"]["url"] or tools != (config.get("object_permission") or {}).get("mcp_tool_permissions"):
            problemas.append(f"agente {nome}: url ou permissão diferente")
        else:
            print(f"agente {nome}: ok ({url})")

    for problema in problemas:
        print(problema, file=sys.stderr)
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
