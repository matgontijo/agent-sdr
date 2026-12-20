# Agente SDR — Clínica Lumya

Agente SDR de WhatsApp em FastAPI: recebe a mensagem, qualifica o lead,
oferece horários reais da ferramenta e agenda. Já funcionou em teste real
com o número de teste da Meta via ngrok (19/12/2026).

Leia o `README.md` antes de qualquer alteração — ele tem estrutura,
como rodar, variáveis de ambiente e os TODOs na ordem.

## Regras (não quebrar)

- Nomes de arquivos, funções e variáveis em português.
- Modo mock sempre funcionando: sem chaves no `.env`, roda sem rede e
  sem custo. Toda funcionalidade nova precisa funcionar em mock.
- Nenhuma chave no código nem no repositório. Tudo via `.env`
  (o `.gitignore` já cobre `.env`, `*.db`, `.venv`).
- O agente nunca oferece horário que não veio de `consultar_horarios`
  e nunca confirma agendamento sem `sucesso=true` da ferramenta
  `agendar` — há trava no código em `app/llm.py`, não remover.
- Persona em `prompts/lumya.md`: nunca inventar horário, preço ou
  endereço; dado `[PREENCHER]` = "a equipe confirma". Trava de
  publicidade médica: educativo, sem promessa de resultado, sem
  diagnóstico.
- Contato em modo `humano` não recebe resposta do bot, só grava a
  mensagem. Reativar só pelo endpoint `/contatos/{telefone}/reativar`.
- Primeira mensagem do contato inclui o aviso de privacidade (LGPD)
  de `prompts/aviso_privacidade.md`.

## Antes de mudar qualquer coisa

```bash
pip install -r requirements.txt
python -m pytest tests/ -v   # deve estar 100% verde (29 testes)
```

Depois da mudança, rode os testes de novo e mostre o resultado.
Mudança que quebra teste não entra.

## Rodar local

Windows: dois cliques em `iniciar.bat` → http://localhost:8000/docs
Manual: `uvicorn app.main:app --reload --port 8000`

Teste rápido sem WhatsApp: `POST /teste` com
`{"telefone":"5561999999999","texto":"Quais horários vocês têm?"}`

## Estado e próximos passos (nesta ordem)

1. Transcrição real de áudio em `app/transcricao.py` (hoje é mock).
2. ElevenLabs: responder em voz quando a mensagem recebida for áudio
   (módulo `app/voz.py` já preparado, mock sem chave).
3. CRM/agenda real da clínica no lugar dos horários fictícios de
   `app/crm.py`; em produção, migrar SQLite para PostgreSQL.
4. Número oficial de WhatsApp da clínica (hoje é o número de teste
   da Meta, que só fala com até 5 destinatários cadastrados).
