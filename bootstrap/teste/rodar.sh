#!/usr/bin/env bash
# Sobe um gateway limpo à parte, aplica a migração e o bootstrap duas vezes e derruba tudo com o volume.
# Da raiz do repositório: bash bootstrap/teste/rodar.sh
set -euo pipefail
cd "$(dirname "$0")/../.."

COMPOSE="docker compose --env-file .env -f bootstrap/teste/compose.yml"

# O config de uso, com o servidores.yaml no include. O de uso só passa a incluí-lo depois deste teste.
python - <<'EOF'
from pathlib import Path
texto = Path("config.yaml").read_text(encoding="utf-8")
assert "  - models.yaml\n" in texto, "o config.yaml mudou: confira o include"
texto = texto.replace("  - models.yaml\n", "  - models.yaml\n  - servidores.yaml\n", 1) if "servidores.yaml" not in texto else texto
Path("bootstrap/teste/config.gerado.yaml").write_text(texto, encoding="utf-8")
EOF

trap '$COMPOSE down -v >/dev/null 2>&1 || true' EXIT
$COMPOSE up -d --wait
echo "--- migração do Postgres"
senha=$(grep '^CARTEIRA_MEMORIA_PASSWORD=' .env | cut -d= -f2-)
$COMPOSE exec -T postgres psql -U "${POSTGRES_USER:-litellm}" -d postgres -v senha="$senha" -q \
  < postgres/migracoes/02-carteira-memoria.sql
unset senha
echo "--- bootstrap, primeira vez"
uv run bootstrap/bootstrap.py --url http://127.0.0.1:4100
echo "--- bootstrap, segunda vez (tudo igual)"
uv run bootstrap/bootstrap.py --url http://127.0.0.1:4100
echo "--- conferência"
uv run bootstrap/conferir.py --url http://127.0.0.1:4100
