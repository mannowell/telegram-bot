# Bot pessoal do casal — @mannoray_assistente_bot

Bot de Telegram do Manno e da Rayana, reconstruído em dezembro de 2026 a
partir de um protótipo antigo de OpenClaw/AutoGPT. Corre por polling onde
houver Python (VM Oracle, Mac ou qualquer servidor) e liga-se ao n8n por
webhook quando configurado.

## Comandos

| Comando | O que faz |
| --- | --- |
| `/start` | Lista os comandos |
| `/captura texto ou link` | Guarda uma captura (n8n ou ficheiro local) |
| `/ideia texto` | Guarda uma ideia |
| `/lembrete AAAA-MM-DD HH:MM texto` | Regista um lembrete (aceita também `DD/MM HH:MM` e `amanhã HH:MM`) |
| `/tarefas` | Mostra lembretes e capturas recentes guardados localmente |
| `/vm` | Estado dos serviços configurados em `HEALTH_URLS` |
| `/espanhol` | Frase de espanhol do dia, com tradução |

## Segurança

- O token vem **só** da variável de ambiente `TELEGRAM_BOT_TOKEN`.
  Sem token, o bot recusa arrancar. Nunca coloques o token no código,
  no Git ou em mensagens.
- Comandos sensíveis (`/captura`, `/ideia`, `/lembrete`, `/tarefas`, `/vm`)
  só respondem a IDs em `TELEGRAM_ALLOWED_USER_IDS`. Sem essa variável,
  são recusados a toda a gente. Para descobrires o teu ID numérico, fala
  com um bot de ID no Telegram (por exemplo @userinfobot) — ou vê o campo
  `de` nas capturas guardadas depois do primeiro teste autorizado.
- O token antigo que estava hardcoded na versão anterior deste repo já
  não é válido (foi substituído no BotFather), mas continua no histórico
  do Git. Se um dia este repo ficar público, purgar o histórico primeiro.

## Configuração

Copia `.env.example` para `.env` e preenche:

```bash
TELEGRAM_BOT_TOKEN=        # token do @mannoray_assistente_bot
TELEGRAM_ALLOWED_USER_IDS= # IDs do Manno e da Rayana, separados por vírgula
N8N_WEBHOOK_URL=           # opcional; sem isto guarda em data/capturas.jsonl
HEALTH_URLS=n8n=https://mannotec.duckdns.org,postiz=https://mannopostiz.duckdns.org
```

Sem `N8N_WEBHOOK_URL`, capturas/ideias/lembretes ficam em
`data/capturas.jsonl` (ou `BOT_DATA_FILE`) e o bot diz isso na resposta.
Com webhook, cada entrada é enviada como JSON para o n8n; se o n8n não
responder, cai para o ficheiro local e avisa.

## Correr

```bash
pip install -r requirements.txt
export TELEGRAM_BOT_TOKEN=...
export TELEGRAM_ALLOWED_USER_IDS=...
python bot_telegram.py
```

Ou com Docker:

```bash
docker build -t mannoray-bot .
docker run --env-file .env -v "$PWD/data:/app/data" mannoray-bot
```

## Testes

```bash
python -m unittest discover -s tests -v
```

Os testes cobrem a lógica pura (autorização, interpretação de lembretes,
frase do dia, guardar local/webhook com fallback, estado de serviços).
A conversa real com o Telegram não é testada automaticamente — precisa do
token real e de uma conversa com o bot.

## Limites honestos

- Lembretes são **registados**, mas o bot ainda não envia aviso à hora
  marcada; isso fica para o fluxo do n8n ou para uma próxima versão.
- `/tarefas` lê apenas o ficheiro local; o que foi só para o n8n não aparece.
- Polling simples: uma instância de cada vez com o mesmo token.

## Licença

MIT — ver `LICENSE`.
