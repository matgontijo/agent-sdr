"""Histórico, contatos e deduplicação em SQLite local (mesmo banco do CRM)."""
import os
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "conversas.db"


def caminho_db() -> str:
    return os.getenv("AGENTE_SDR_DB", str(DB_PATH))


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(caminho_db())
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS mensagens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telefone TEXT NOT NULL,
            papel TEXT NOT NULL,
            texto TEXT NOT NULL,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS contatos (
            telefone TEXT PRIMARY KEY,
            nome TEXT NOT NULL DEFAULT '',
            modo TEXT NOT NULL DEFAULT 'bot',
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS mensagens_processadas (
            mensagem_id TEXT PRIMARY KEY,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    # Migração: bancos antigos não têm a coluna nome.
    colunas = [l[1] for l in conn.execute("PRAGMA table_info(contatos)")]
    if "nome" not in colunas:
        conn.execute(
            "ALTER TABLE contatos ADD COLUMN nome TEXT NOT NULL DEFAULT ''")
    return conn


def registrar(telefone: str, papel: str, texto: str) -> None:
    if not texto or not texto.strip():
        return  # nunca grava texto vazio no histórico
    with _conn() as conn:
        conn.execute(
            "INSERT INTO mensagens (telefone, papel, texto) VALUES (?, ?, ?)",
            (telefone, papel, texto),
        )


def historico(telefone: str, limite: int = 20) -> list[dict]:
    with _conn() as conn:
        linhas = conn.execute(
            "SELECT papel, texto FROM mensagens WHERE telefone = ? "
            "ORDER BY id DESC LIMIT ?",
            (telefone, limite),
        ).fetchall()
    return [{"papel": l["papel"], "texto": l["texto"]} for l in reversed(linhas)]


def ja_conversou(telefone: str) -> bool:
    with _conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM mensagens WHERE telefone = ? LIMIT 1", (telefone,)
        ).fetchone()
    return row is not None


def garantir_contato(telefone: str) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO contatos (telefone) VALUES (?)", (telefone,)
        )


def modo_contato(telefone: str) -> str:
    garantir_contato(telefone)
    with _conn() as conn:
        row = conn.execute(
            "SELECT modo FROM contatos WHERE telefone = ?", (telefone,)
        ).fetchone()
    return row["modo"] if row else "bot"


def definir_modo(telefone: str, modo: str) -> None:
    garantir_contato(telefone)
    with _conn() as conn:
        conn.execute(
            "UPDATE contatos SET modo = ?, atualizado_em = CURRENT_TIMESTAMP "
            "WHERE telefone = ?",
            (modo, telefone),
        )


def guardar_nome(telefone: str, nome: str) -> None:
    """Guarda o nome do perfil do WhatsApp, sem apagar um já salvo."""
    nome = (nome or "").strip()
    if not nome:
        return
    garantir_contato(telefone)
    with _conn() as conn:
        conn.execute(
            "UPDATE contatos SET nome = ?, "
            "atualizado_em = CURRENT_TIMESTAMP WHERE telefone = ?",
            (nome, telefone),
        )


def nome_contato(telefone: str) -> str:
    garantir_contato(telefone)
    with _conn() as conn:
        row = conn.execute(
            "SELECT nome FROM contatos WHERE telefone = ?", (telefone,)
        ).fetchone()
    return row["nome"] if row else ""


def listar_contatos(modo: str | None = None) -> list[dict]:
    with _conn() as conn:
        if modo:
            linhas = conn.execute(
                "SELECT telefone, nome, modo FROM contatos "
                "WHERE modo = ? ORDER BY telefone",
                (modo,),
            ).fetchall()
        else:
            linhas = conn.execute(
                "SELECT telefone, nome, modo FROM contatos ORDER BY telefone"
            ).fetchall()
    return [dict(l) for l in linhas]


def marcar_processada(mensagem_id: str) -> bool:
    """True se é nova (e marca); False se já foi processada (duplicada)."""
    if not mensagem_id:
        return True
    with _conn() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO mensagens_processadas (mensagem_id) VALUES (?)",
            (mensagem_id,),
        )
        return cur.rowcount == 1
