-- Roda à mão, com o volume já existente (o init não roda de novo sem apagar chaves e gastos):
--   docker compose exec -T postgres psql -U litellm -d postgres -v senha="$CARTEIRA_MEMORIA_PASSWORD" < postgres/migracoes/02-carteira-memoria.sql
-- Pode rodar de novo: cada passo confere antes de criar.
\set ON_ERROR_STOP on
SELECT 'CREATE ROLE carteira_memoria LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'carteira_memoria') \gexec
ALTER ROLE carteira_memoria WITH LOGIN PASSWORD :'senha';
REVOKE CONNECT ON DATABASE litellm FROM PUBLIC;
REVOKE CONNECT ON DATABASE postgres FROM PUBLIC;
GRANT CONNECT ON DATABASE agentes TO carteira_memoria;
\connect agentes
CREATE SCHEMA IF NOT EXISTS carteira AUTHORIZATION carteira_memoria;
-- As tabelas do PostgresStore nascem no search_path; o tipo vector mora em public.
ALTER ROLE carteira_memoria IN DATABASE agentes SET search_path = carteira, public;
