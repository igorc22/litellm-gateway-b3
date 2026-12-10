# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.28", "pyyaml>=6", "python-dotenv>=1.0"]
# ///
"""Cria pela API de administração do gateway o que o config.yaml não aceita: times e chaves virtuais.

Uso, da raiz do repositório e com o gateway de pé:

    uv run bootstrap/bootstrap.py                 # aplica
    uv run bootstrap/bootstrap.py --simular       # só diz o que faria

Pode rodar de novo: cada time e cada chave é procurado pelo alias e só muda o que difere. Nenhuma chave é impressa.
"""

import argparse
import re
import sys
from pathlib import Path

import httpx
import yaml
from dotenv import dotenv_values

RAIZ = Path(__file__).resolve().parent.parent
# Respostas de erro e algumas rotas ecoam a chave enviada: tudo o que o script mostra passa por aqui.
_CHAVE = re.compile(r"sk-[A-Za-z0-9_-]+")


def _sem_chave(texto: str) -> str:
    return _CHAVE.sub("sk-***", texto)


class ErroDeBootstrap(RuntimeError):
    pass


class Gateway:
    def __init__(self, url: str, master_key: str) -> None:
        self.cliente = httpx.Client(base_url=url.rstrip("/"), headers={"Authorization": f"Bearer {master_key}"}, timeout=60)

    def get(self, rota: str, **params) -> object:
        resposta = self.cliente.get(rota, params=params)
        resposta.raise_for_status()
        return resposta.json()

    def post(self, rota: str, corpo: dict) -> object:
        resposta = self.cliente.post(rota, json=corpo)
        if resposta.status_code >= 400:
            # Só o status e o começo do corpo: a mensagem de erro do gateway não ecoa a chave enviada.
            raise ErroDeBootstrap(f"{rota} respondeu {resposta.status_code}: {_sem_chave(resposta.text[:300])}")
        return resposta.json()


def _valor_da_chave(chave: dict) -> str:
    origem = chave["valor"]
    caminho = (RAIZ / origem["env"]).resolve()
    if not caminho.exists():
        raise ErroDeBootstrap(f"{chave['alias']}: o .env {caminho} não existe")
    valor = dotenv_values(caminho).get(origem["variavel"])
    if not valor or not valor.startswith("sk-"):
        raise ErroDeBootstrap(f"{chave['alias']}: {origem['variavel']} ausente ou fora do formato sk- em {caminho}")
    return valor


def _ids_por_nome(gateway: Gateway) -> tuple[dict[str, str], dict[str, str]]:
    servidores = {s["server_name"]: s["server_id"] for s in gateway.get("/v1/mcp/server")}
    agentes = {a["agent_name"]: a["agent_id"] for a in gateway.get("/v1/agents")}
    return servidores, agentes


def _permissao_desejada(chave: dict, servidores: dict[str, str], agentes: dict[str, str]) -> dict:
    faltando = [s for s in chave.get("mcp", {}) if s not in servidores] + [a for a in chave.get("agentes", []) if a not in agentes]
    if faltando:
        raise ErroDeBootstrap(f"{chave['alias']}: não achei no gateway {', '.join(faltando)} (o config.yaml carregou o servidores.yaml?)")
    return {
        "mcp_servers": sorted(servidores[s] for s in chave.get("mcp", {})),
        "mcp_tool_permissions": {servidores[s]: sorted(t) for s, t in chave.get("mcp", {}).items()},
        "agents": sorted(agentes[a] for a in chave.get("agentes", [])),
    }


def _permissao_atual(item: dict) -> dict:
    op = item.get("object_permission") or {}
    return {
        "mcp_servers": sorted(op.get("mcp_servers") or []),
        "mcp_tool_permissions": {s: sorted(t) for s, t in (op.get("mcp_tool_permissions") or {}).items()},
        "agents": sorted(op.get("agents") or []),
    }


def garantir_times(gateway: Gateway, times: list[dict], simular: bool) -> dict[str, str]:
    existentes = {t.get("team_alias"): t for t in gateway.get("/team/list")}
    ids = {}
    for time in times:
        alias = time["alias"]
        permissao = {"mcp_servers": sorted(time.get("mcp_servers", []))}
        atual = existentes.get(alias)
        if atual is None:
            print(f"time {alias}: {'criaria' if simular else 'criado'}")
            if not simular:
                corpo = {"team_alias": alias, "models": time["modelos"], "object_permission": permissao}
                ids[alias] = gateway.post("/team/new", corpo)["team_id"]
            continue
        ids[alias] = atual["team_id"]
        info = gateway.get("/team/info", team_id=atual["team_id"])
        op = (info.get("team_info", info).get("object_permission")) or {}
        if sorted(op.get("mcp_servers") or []) == permissao["mcp_servers"]:
            print(f"time {alias}: igual")
            continue
        print(f"time {alias}: {'atualizaria' if simular else 'atualizado'} (object_permission)")
        if not simular:
            gateway.post("/team/update", {"team_id": atual["team_id"], "object_permission": permissao})
    return ids


def garantir_chaves(gateway: Gateway, chaves: list[dict], times: dict[str, str], simular: bool) -> None:
    servidores, agentes = _ids_por_nome(gateway)
    listadas = gateway.get("/key/list", return_full_object="true", size=100).get("keys", [])
    por_alias = {k.get("key_alias"): k for k in listadas if isinstance(k, dict)}
    for chave in chaves:
        alias = chave["alias"]
        valor = _valor_da_chave(chave)
        desejado = {
            "key_alias": alias,
            "team_id": times.get(chave["time"]),
            "models": sorted(chave["modelos"]),
            "max_budget": chave.get("orcamento_usd"),
            "object_permission": _permissao_desejada(chave, servidores, agentes),
            "guardrails": sorted(chave.get("guardrails", [])),
        }
        atual = por_alias.get(alias)
        if atual is None:
            print(f"chave {alias}: {'criaria' if simular else 'criada'} com o valor do .env do projeto")
            if not simular:
                gateway.post("/key/generate", {"key": valor, **desejado})
            continue
        # A chave com esse alias pode ter outro valor; sem conferir, o .env do projeto apontaria para uma chave que não existe.
        # Pelo corpo, e não pela URL, para a chave não aparecer em mensagem de erro de rede.
        if not gateway.post("/v2/key/info", {"keys": [valor]}).get("info"):
            raise ErroDeBootstrap(f"chave {alias}: existe no gateway com outro valor que o do .env; nada foi mudado")
        diferencas = [
            campo
            for campo, valor_atual in (
                ("team_id", atual.get("team_id")),
                ("models", sorted(atual.get("models") or [])),
                ("max_budget", atual.get("max_budget")),
                ("object_permission", _permissao_atual(atual)),
                # A chave guarda a lista de guardrails nos metadados.
                ("guardrails", sorted((atual.get("metadata") or {}).get("guardrails") or [])),
            )
            if valor_atual != desejado[campo]
        ]
        if not diferencas:
            print(f"chave {alias}: igual")
            continue
        print(f"chave {alias}: {'atualizaria' if simular else 'atualizada'} ({', '.join(diferencas)})")
        if not simular:
            gateway.post("/key/update", {"key": valor, **{c: desejado[c] for c in diferencas}})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:4000")
    parser.add_argument("--env", default=str(RAIZ / ".env"), help=".env com a LITELLM_MASTER_KEY")
    parser.add_argument("--descricao", default=str(RAIZ / "bootstrap" / "gateway.yaml"))
    parser.add_argument("--simular", action="store_true")
    args = parser.parse_args()

    master_key = dotenv_values(args.env).get("LITELLM_MASTER_KEY")
    if not master_key:
        print(f"LITELLM_MASTER_KEY não encontrada em {args.env}", file=sys.stderr)
        return 2
    descricao = yaml.safe_load(Path(args.descricao).read_text(encoding="utf-8"))
    gateway = Gateway(args.url, master_key)
    try:
        times = garantir_times(gateway, descricao.get("times", []), args.simular)
        garantir_chaves(gateway, descricao.get("chaves", []), times, args.simular)
    except (ErroDeBootstrap, httpx.HTTPError) as erro:
        print(f"bootstrap parou: {_sem_chave(str(erro))}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
