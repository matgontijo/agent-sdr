"""CRM/agenda persistente em SQLite (mesmo banco de conversa.py).

Horários fictícios vêm de MOCK_HORARIOS (separados por vírgula) ou do
padrão abaixo. Trocar pela integração real sem mexer no resto do agente.
"""
import os
import sqlite3

from app import conversa

HORARIOS_PADRAO = ["seg 09:00", "seg 14:30", "ter 10:00", "qua 16:00"]


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(conversa.caminho_db())
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS leads (
            telefone TEXT PRIMARY KEY,
            nome TEXT,
            objetivo TEXT,
            ja_fez_avaliacao TEXT,
            preferencia_horario TEXT,
            status TEXT NOT NULL DEFAULT 'novo',
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS agendamentos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telefone TEXT NOT NULL,
            horario TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL DEFAULT 'agendado',
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    return conn


def _horarios_base() -> list[str]:
    bruto = os.getenv("MOCK_HORARIOS", "").strip()
    if bruto:
        return [h.strip() for h in bruto.split(",") if h.strip()]
    return list(HORARIOS_PADRAO)


def consultar_horarios() -> list[str]:
    """Só horários livres: base menos os já agendados."""
    with _conn() as conn:
        ocupados = {
            l["horario"]
            for l in conn.execute("SELECT horario FROM agendamentos").fetchall()
        }
    return [h for h in _horarios_base() if h not in ocupados]


def registrar_lead(
    telefone: str,
    nome: str | None = None,
    objetivo: str | None = None,
    ja_fez_avaliacao: str | None = None,
    preferencia_horario: str | None = None,
) -> dict:
    """Upsert por telefone: cria ou atualiza só os campos que vierem."""
    campos = {
        "nome": nome,
        "objetivo": objetivo,
        "ja_fez_avaliacao": ja_fez_avaliacao,
        "preferencia_horario": preferencia_horario,
    }
    with _conn() as conn:
        conn.execute("INSERT OR IGNORE INTO leads (telefone) VALUES (?)", (telefone,))
        for campo, valor in campos.items():
            if valor:
                conn.execute(
                    f"UPDATE leads SET {campo} = ?, "
                    "atualizado_em = CURRENT_TIMESTAMP WHERE telefone = ?",
                    (valor, telefone),
                )
        row = conn.execute(
            "SELECT * FROM leads WHERE telefone = ?", (telefone,)
        ).fetchone()
    return dict(row)


def agendamento_do_telefone(telefone: str) -> dict | None:
    """Agendamento já confirmado deste telefone, se existir."""
    if not telefone:
        return None
    with _conn() as conn:
        row = conn.execute(
            "SELECT telefone, horario, status FROM agendamentos "
            "WHERE telefone = ? ORDER BY id DESC LIMIT 1",
            (telefone,),
        ).fetchone()
    return dict(row) if row else None


def agendar(telefone: str, horario: str) -> dict:
    """Recusa horário que não esteja livre; marca como ocupado ao agendar.

    Resultado sempre estruturado e inequívoco: "sucesso" true somente
    quando o agendamento foi gravado; false traz "motivo" e a lista
    atual de "horarios_livres". Nunca confirmar ao paciente sem
    sucesso=true.
    """
    if horario not in consultar_horarios():
        return {
            "sucesso": False,
            "telefone": telefone,
            "horario": horario,
            "status": "recusado",
            "motivo": "horário não está livre",
            "horarios_livres": consultar_horarios(),
        }
    try:
        with _conn() as conn:
            conn.execute(
                "INSERT INTO agendamentos (telefone, horario) VALUES (?, ?)",
                (telefone, horario),
            )
    except sqlite3.IntegrityError:
        return {
            "sucesso": False,
            "telefone": telefone,
            "horario": horario,
            "status": "recusado",
            "motivo": "horário já ocupado",
            "horarios_livres": consultar_horarios(),
        }
    registrar_lead(telefone)
    return {
        "sucesso": True,
        "telefone": telefone,
        "horario": horario,
        "status": "agendado",
        "motivo": "agendamento confirmado no sistema",
        "horarios_livres": consultar_horarios(),
    }


def transferir_humano(telefone: str, motivo: str = "") -> dict:
    conversa.definir_modo(telefone, "humano")
    return {"telefone": telefone, "modo": "humano", "motivo": motivo}
