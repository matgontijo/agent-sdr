# Agente SDR WhatsApp — Clínica Lumya

Agente que atende no WhatsApp da clínica: recebe a mensagem,
qualifica, oferece horários e agenda.
**Nenhuma API externa está conectada ainda** — sem chave, sem custo.
Sem as chaves no ambiente, tudo roda em modo mock.

## Estrutura

```
agente-sdr/
├── app/
│   ├── main.py         # FastAPI: webhook, /teste, contatos; carrega .env
│   ├── conversa.py     # histórico, contatos (bot/humano), dedupe (SQLite)
│   ├── crm.py          # leads (upsert), horários, agendamento, transferência
│   ├── llm.py          # Model API da Meta + tool calling (mock sem chave)
│   ├── voz.py          # ElevenLabs (mock sem chave), só p/ áudio recebido
│   ├── whatsapp.py     # envio via Graph API (mock sem token)
│   └── transcricao.py  # transcrição de áudio (mock; real é TODO)
├── prompts/
│   ├── lumya.md              # persona e regras do SDR (editável)
│   └── aviso_privacidade.md  # aviso LGPD da primeira mensagem (editável)
├── tests/              # pytest + TestClient, tudo em modo mock
├── .env.example        # variáveis esperadas, sem valores reais
├── .gitignore          # .env, *.db, .venv, __pycache__
└── requirements.txt
```

## Rodar local

Windows: dois cliques em `iniciar.bat`, depois
**http://localhost:8000/docs** e teste pelo `POST /teste`.

Manual (PowerShell ou Linux/Mac):

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

## Testar

```bash
pip install pytest
python -m pytest tests/ -v
```

Cobertura: verificação do webhook, assinatura válida/inválida,
mensagem duplicada, payload de status, lead sem duplicar,
agendamento ocupado recusado, modo humano sem resposta, áudio sem
texto vazio, horários do mock e aviso de privacidade.

Com curl:

```bash
curl http://localhost:8000/
curl -X POST http://localhost:8000/teste \
  -H "Content-Type: application/json" \
  -d '{"telefone":"5561999999999","texto":"Quais horários vocês têm?"}'
curl "http://localhost:8000/webhook?hub.mode=subscribe&hub.verify_token=token-de-teste&hub.challenge=1234"
curl "http://localhost:8000/contatos?modo=humano"
curl -X POST http://localhost:8000/contatos/5561999999999/reativar
```

## Variáveis de ambiente (.env)

Copie `.env.example` para `.env`. Sem valores = modo mock.

| Variável | Para quê |
|---|---|
| `MODEL_API_KEY` | chave da Model API da Meta (dev.meta.ai) |
| `MODEL_ID` | modelo, ex.: `muse-spark-1.3` ou `muse-wonder-1.0` |
| `ELEVENLABS_API_KEY` / `ELEVENLABS_VOICE_ID` | voz da resposta em áudio |
| `WHATSAPP_VERIFY_TOKEN` | token de verificação do webhook |
| `WHATSAPP_TOKEN` / `WHATSAPP_PHONE_NUMBER_ID` | envio da resposta via Graph API; sem eles, modo mock (só loga) |
| `WHATSAPP_APP_SECRET` | valida `X-Hub-Signature-256`; vazio = pula com aviso no log |
| `MOCK_HORARIOS` | horários fictícios, separados por vírgula |

## Como funciona

- `POST /webhook` valida a assinatura, responde 200 na hora e
  processa em background: todas as mensagens do payload, ignorando
  status de entrega/leitura e ids repetidos.
- A IA usa ferramentas (`consultar_horarios`, `agendar`,
  `registrar_lead`, `transferir_humano`) e nunca oferece horário
  fora da lista retornada. Em mock, "horário"/"agendar" lista os livres.
- Leads e agendamentos ficam no SQLite; lead é upsert por telefone
  e horário ocupado é recusado.
- Contato em modo `humano` tem a mensagem gravada, mas o bot não
  responde. `GET /contatos?modo=humano` lista a fila e
  `POST /contatos/{telefone}/reativar` devolve para o bot.
- Áudio recebido é transcrito (mock) e só então gera resposta em voz.
- Primeira mensagem do contato recebe o aviso de privacidade (LGPD).
- Humanização: persona Júlia (recepcionista), chama pelo nome do
  perfil do WhatsApp, mostra "digitando..." com espera proporcional
  ao tamanho da resposta e quebra texto longo em até 3 mensagens
  curtas. Ajuste pelas variáveis `HUMANIZAR_*` do `.env`
  (`HUMANIZAR_ESPERA=0` desliga a espera).

## TODO (conectar depois, nesta ordem)

1. **Model API da Meta** — chave em dev.meta.ai, billing com limite
   baixo, `MODEL_API_KEY` no `.env`.
2. **WhatsApp oficial** — app no Meta for Developers, webhook com URL
   pública; preencher `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`
   e `WHATSAPP_APP_SECRET` no `.env` (envio já implementado).
3. **Transcrição real** — baixar a mídia e usar
   `muse-voice-transcribe` em `app/transcricao.py`.
4. **ElevenLabs** — chave + voz para responder em áudio.
5. **CRM/agenda real** — trocar os horários fictícios de `app/crm.py`
   pela integração com o sistema da clínica; em produção, migrar o
   SQLite para PostgreSQL.

## Regras que já estão no desenho

- Persona com trava de publicidade médica: educativo, sem promessa de
  resultado, sem diagnóstico, sem inventar horário/preço/endereço;
  dado `[PREENCHER]` = "a equipe confirma".
- Chaves só em variável de ambiente, nunca no código nem no chat.
