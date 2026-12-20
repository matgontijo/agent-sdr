"""Chamada ao modelo de linguagem, com tool calling.

Sem MODEL_API_KEY, roda em MOCK: sem rede e sem custo. Com a chave,
chama a Model API da Meta (OpenAI-compatível: base
https://api.meta.ai/v1, modelo em MODEL_ID) enviando as ferramentas
da agenda/CRM e executando o laço de tool calls (máx. 5 voltas).

O agente nunca oferece horário que não veio de consultar_horarios:
a persona manda isso e, em mock, a lista vem direto da ferramenta.
"""
import json
import os
import re
from pathlib import Path

from app import crm

PERSONA_PATH = Path(__file__).resolve().parent.parent / "prompts" / "lumya.md"

RESPOSTA_MOCK = (
    "Oi! Sou a Júlia, da Clínica Lumya. "
    "(modo de teste, sem IA conectada) "
    "Me conta: qual é o seu objetivo principal hoje?"
)

FERRAMENTAS = [
    {
        "type": "function",
        "function": {
            "name": "consultar_horarios",
            "description": "Lista os horários livres para avaliação. "
            "Use antes de oferecer qualquer horário.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "agendar",
            "description": "Agenda um horário EXATO da lista atual de "
            "consultar_horarios. Retorna sucesso=true somente se gravou; "
            "sucesso=false significa NÃO agendado: nunca confirme ao "
            "paciente, ofereça os horarios_livres retornados.",
            "parameters": {
                "type": "object",
                "properties": {
                    "horario": {
                        "type": "string",
                        "description": "Horário exato da lista de livres",
                    }
                },
                "required": ["horario"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_lead",
            "description": "Registra/atualiza o lead a cada avanço da qualificação.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string"},
                    "objetivo": {"type": "string"},
                    "ja_fez_avaliacao": {"type": "string"},
                    "preferencia_horario": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "transferir_humano",
            "description": "Transfere o atendimento para a equipe humana.",
            "parameters": {
                "type": "object",
                "properties": {"motivo": {"type": "string"}},
                "required": ["motivo"],
            },
        },
    },
]


REGRAS_AGENDAMENTO = """

## Regras rígidas de agendamento (obrigatórias)
- Só confirme agendamento ao paciente se a ferramenta `agendar`
  retornou sucesso=true NESTA conversa. Sem isso, nada está agendado,
  mesmo que a pessoa tenha dito "quero" ou escolhido um horário.
- Nunca diga "agendado", "reservado", "confirmado" ou "marcado" sem
  sucesso=true de `agendar`.
- Se `agendar` retornar sucesso=false, NÃO diga que agendou: avise que
  aquele horário não está livre e ofereça os `horarios_livres` que a
  ferramenta retornou, pedindo para a pessoa escolher um deles.
- Só chame `agendar` com um horário que esteja na lista livre atual de
  `consultar_horarios`, copiado exatamente como veio. Se o horário
  pedido não estiver na lista, não chame `agendar` nem confirme:
  ofereça os horários livres.
"""


def _persona() -> str:
    return PERSONA_PATH.read_text(encoding="utf-8") + REGRAS_AGENDAMENTO


# Afirmações de agendamento já feito (não perguntas/ofertas).
_AFIRMA_AGENDAMENTO = re.compile(
    r"\b(agendei|reservei|confirmei|marquei)\b"
    r"|(está|esta|ficou|foi|deixei|pronto)[^.?!]{0,60}"
    r"\b(agendad[oa]|reservad[oa]|confirmad[oa]|marcad[oa])\b",
    re.IGNORECASE,
)


def _afirma_agendamento(texto: str) -> bool:
    return bool(_AFIRMA_AGENDAMENTO.search(texto or ""))


def _resposta_sem_confirmacao(horarios_livres: list[str], falhou: bool) -> str:
    """Fallback seguro: nunca confirma sem sucesso de agendar."""
    if falhou:
        inicio = "Esse horário não está livre, então não ficou agendado."
    else:
        inicio = "Ainda não confirmei nenhum horário para você."
    if not horarios_livres:
        return (
            f"{inicio} No momento não tenho horários livres; "
            "a equipe confirma novas opções para você."
        )
    lista = "\n".join(f"- {h}" for h in horarios_livres)
    return (
        f"{inicio} Os horários livres são:\n{lista}\n"
        "Qual desses funciona melhor para você?"
    )


def _executar_ferramenta(nome: str, args: dict, telefone: str):
    if nome == "consultar_horarios":
        return {"horarios_livres": crm.consultar_horarios()}
    if nome == "agendar":
        return crm.agendar(telefone, args.get("horario", ""))
    if nome == "registrar_lead":
        return crm.registrar_lead(
            telefone,
            nome=args.get("nome"),
            objetivo=args.get("objetivo"),
            ja_fez_avaliacao=args.get("ja_fez_avaliacao"),
            preferencia_horario=args.get("preferencia_horario"),
        )
    if nome == "transferir_humano":
        return crm.transferir_humano(telefone, args.get("motivo", ""))
    return {"erro": f"ferramenta desconhecida: {nome}"}


def _responder_mock(historico: list[dict], nome: str = "") -> str:
    ultimo = ""
    for m in reversed(historico):
        if m["papel"] == "usuario":
            ultimo = m["texto"].lower()
            break
    if "horário" in ultimo or "horario" in ultimo or "agendar" in ultimo:
        horarios = crm.consultar_horarios()
        if not horarios:
            return (
                "No momento não tenho horários livres. "
                "A equipe confirma novas opções para você."
            )
        lista = "\n".join(f"- {h}" for h in horarios)
        return (
            f"Tenho estes horários livres para avaliação:\n{lista}\n"
            "Qual funciona melhor para você?"
        )
    primeiro_nome = (nome or "").strip().split(" ")[0]
    if primeiro_nome:
        return (
            f"Oi, {primeiro_nome}! Sou a Júlia, da Clínica Lumya. "
            "(modo de teste, sem IA conectada) "
            "Me conta: qual é o seu objetivo principal hoje?"
        )
    return RESPOSTA_MOCK


async def responder(historico: list[dict], telefone: str = "",
                    nome: str = "") -> str:
    """Recebe o histórico [{papel, texto}] e devolve a resposta do agente."""
    chave = os.getenv("MODEL_API_KEY", "").strip()
    if not chave:
        return _responder_mock(historico, nome)

    # --- Caminho real (só executa com chave configurada) ---
    import httpx

    sistema = _persona()
    if nome.strip():
        sistema += (
            f"\n\n## Pessoa atendida\nO nome dela no WhatsApp é "
            f"{nome.strip()}. Chame pelo primeiro nome de vez em quando, "
            "de forma natural, sem repetir em toda mensagem."
        )
    mensagens = [{"role": "system", "content": sistema}]
    for m in historico:
        role = "user" if m["papel"] == "usuario" else "assistant"
        mensagens.append({"role": role, "content": m["texto"]})

    agendar_sucesso = False
    agendar_falhou = False
    horarios_livres: list[str] = []

    async with httpx.AsyncClient(timeout=60) as client:
        for _ in range(5):  # no máximo 5 voltas de tool calls
            resp = await client.post(
                "https://api.meta.ai/v1/chat/completions",
                headers={"Authorization": f"Bearer {chave}"},
                json={
                    "model": os.getenv("MODEL_ID", "muse-spark-1.3"),
                    "messages": mensagens,
                    "tools": FERRAMENTAS,
                },
            )
            resp.raise_for_status()
            mensagem = resp.json()["choices"][0]["message"]
            chamadas = mensagem.get("tool_calls") or []
            if not chamadas:
                conteudo = mensagem.get("content") or ""
                # Trava: confirmação só com sucesso de agendar neste
                # turno ou agendamento já gravado para este telefone.
                if _afirma_agendamento(conteudo) and not agendar_sucesso:
                    if not crm.agendamento_do_telefone(telefone):
                        return _resposta_sem_confirmacao(
                            crm.consultar_horarios(), agendar_falhou
                        )
                return conteudo
            mensagens.append(mensagem)
            for chamada in chamadas:
                funcao = chamada.get("function", {})
                nome = funcao.get("name", "")
                try:
                    args = json.loads(funcao.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                if nome == "agendar":
                    horario = args.get("horario", "")
                    livres_agora = crm.consultar_horarios()
                    if horario not in livres_agora:
                        # Não chama agendar nem confirma: horário fora
                        # da lista livre atual.
                        agendar_falhou = True
                        horarios_livres = livres_agora
                        resultado = {
                            "sucesso": False,
                            "horario": horario,
                            "status": "recusado",
                            "motivo": "horário não está na lista livre atual",
                            "horarios_livres": livres_agora,
                            "instrucao": "NÃO confirme agendamento. "
                            "Ofereça os horarios_livres ao paciente.",
                        }
                    else:
                        resultado = _executar_ferramenta(nome, args, telefone)
                else:
                    resultado = _executar_ferramenta(nome, args, telefone)
                if isinstance(resultado, dict):
                    if isinstance(resultado.get("horarios_livres"), list):
                        horarios_livres = resultado["horarios_livres"]
                    if nome == "agendar":
                        if resultado.get("sucesso") is True:
                            agendar_sucesso = True
                            agendar_falhou = False
                        else:
                            agendar_falhou = True
                mensagens.append(
                    {
                        "role": "tool",
                        "tool_call_id": chamada.get("id", ""),
                        "content": json.dumps(
                            resultado, ensure_ascii=False, default=str
                        ),
                    }
                )
    return "Vou confirmar isso com a equipe e já te retorno."
