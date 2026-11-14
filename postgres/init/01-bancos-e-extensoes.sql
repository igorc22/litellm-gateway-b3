-- Roda uma vez, quando o volume do Postgres está vazio. O banco `litellm` já nasce pelo POSTGRES_DB.
-- O banco `agentes` é do resto do ecossistema (RAG da CVM, memória de longo prazo, checkpointer do
-- LangGraph). As coleções cvm_docs e investor_memory ficam em tabelas separadas dentro dele.
CREATE DATABASE agentes;
\connect agentes
CREATE EXTENSION IF NOT EXISTS vector;
