"""Bot pessoal do casal no Telegram (@mannoray_assistente_bot).

Captura ideias/links, regista lembretes, mostra o estado dos serviços da VM
e traz uma frase de espanhol por dia. Liga-se ao n8n por webhook quando
``N8N_WEBHOOK_URL`` está definido; sem webhook, guarda localmente em JSONL
e diz isso honestamente.

Segurança:
- O token vem só da variável de ambiente ``TELEGRAM_BOT_TOKEN``.
  Sem token, o programa recusa arrancar com erro claro.
- Comandos sensíveis exigem o utilizador em ``TELEGRAM_ALLOWED_USER_IDS``
  (IDs numéricos separados por vírgula). Sem essa variável, esses comandos
  são recusados — nunca abertos a toda a gente por omissão.
"""

from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path

import requests

try:  # A lógica pura é testável sem a biblioteca do Telegram instalada.
    from telegram import Update
    from telegram.ext import Application, CommandHandler, ContextTypes
except ImportError:  # pragma: no cover
    Update = None  # type: ignore[assignment]
    Application = CommandHandler = ContextTypes = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Configuração por ambiente
# ---------------------------------------------------------------------------

def ids_autorizados(valor: str | None) -> set[int]:
    """Converte '123,456' num conjunto de IDs; ignora entradas inválidas."""
    ids: set[int] = set()
    for parte in (valor or "").split(","):
        parte = parte.strip()
        if parte.isdigit():
            ids.add(int(parte))
    return ids


def esta_autorizado(user_id: int | None, autorizados: set[int]) -> bool:
    return user_id is not None and user_id in autorizados


def urls_de_saude(valor: str | None) -> dict[str, str]:
    """Converte 'n8n=https://...,postiz=https://...' num dicionário."""
    urls: dict[str, str] = {}
    for parte in (valor or "").split(","):
        if "=" in parte:
            nome, url = parte.split("=", 1)
            nome, url = nome.strip(), url.strip()
            if nome and url:
                urls[nome] = url
    return urls


def ficheiro_de_dados() -> Path:
    return Path(os.environ.get("BOT_DATA_FILE", "data/capturas.jsonl"))


# ---------------------------------------------------------------------------
# Capturas e lembretes (JSONL local e/ou webhook n8n)
# ---------------------------------------------------------------------------

def guardar_local(entrada: dict, caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def guardar_entrada(
    entrada: dict,
    caminho: Path,
    webhook_url: str | None = None,
    poster=None,
) -> str:
    """Guarda a entrada; devolve descrição honesta de onde ficou."""
    if webhook_url:
        poster = poster or requests.post
        try:
            resposta = poster(webhook_url, json=entrada, timeout=10)
            if 200 <= resposta.status_code < 300:
                return "enviado para o n8n"
            detalhe = f"n8n respondeu HTTP {resposta.status_code}"
        except requests.RequestException as exc:
            detalhe = f"falha a contactar o n8n ({exc.__class__.__name__})"
        guardar_local(entrada, caminho)
        return f"guardado localmente ({detalhe})"
    guardar_local(entrada, caminho)
    return "guardado localmente (sem webhook n8n configurado)"


def ler_entradas(caminho: Path, limite: int = 20) -> list[dict]:
    if not caminho.exists():
        return []
    entradas: list[dict] = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha:
            continue
        try:
            entradas.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return entradas[-limite:]


_PADRAO_LEMBRETE = re.compile(
    r"^(?P<data>\d{4}-\d{2}-\d{2}|\d{2}/\d{2}(?:/\d{4})?|amanh[ãa]|hoje)\s+"
    r"(?P<hora>\d{1,2}:\d{2})\s+(?P<texto>.+)$",
    re.IGNORECASE,
)


def interpretar_lembrete(texto: str, hoje: date | None = None) -> tuple[datetime, str]:
    """Interpreta '2026-12-20 15:00 culto' / '20/12 15:00 culto' / 'amanhã 09:00 x'.

    Levanta ValueError com mensagem em português se o formato não servir.
    """
    hoje = hoje or date.today()
    m = _PADRAO_LEMBRETE.match(texto.strip())
    if not m:
        raise ValueError(
            "Formato: /lembrete AAAA-MM-DD HH:MM texto "
            "(ou DD/MM HH:MM texto, ou amanhã HH:MM texto)."
        )
    bruto = m.group("data").lower()
    if bruto == "hoje":
        dia = hoje
    elif bruto.startswith("amanh"):
        dia = hoje + timedelta(days=1)
    elif "-" in bruto:
        try:
            dia = date.fromisoformat(bruto)
        except ValueError:
            raise ValueError(f"Data inválida: {bruto}") from None
    else:
        partes = bruto.split("/")
        ano = int(partes[2]) if len(partes) == 3 else hoje.year
        try:
            dia = date(ano, int(partes[1]), int(partes[0]))
        except ValueError:
            raise ValueError(f"Data inválida: {bruto}") from None
        if len(partes) == 2 and dia < hoje:
            dia = date(ano + 1, dia.month, dia.day)
    hora_txt, minuto_txt = m.group("hora").split(":")
    try:
        hora = time(int(hora_txt), int(minuto_txt))
    except ValueError:
        raise ValueError(f"Hora inválida: {m.group('hora')}") from None
    return datetime.combine(dia, hora), m.group("texto").strip()


# ---------------------------------------------------------------------------
# Espanhol do dia (lista local, frases reais de uso diário)
# ---------------------------------------------------------------------------

FRASES_ESPANHOL: list[tuple[str, str]] = [
    ("Buenos días, ¿cómo estás?", "Bom dia, como estás?"),
    ("Muchas gracias por tu ayuda.", "Muito obrigado pela tua ajuda."),
    ("¿Dónde está la estación de tren?", "Onde fica a estação de comboios?"),
    ("Busco trabajo en una granja.", "Procuro trabalho numa quinta/granja."),
    ("Tengo experiencia con cerdos y ganado.", "Tenho experiência com suínos e gado."),
    ("¿Cuánto cuesta el alquiler al mes?", "Quanto custa a renda por mês?"),
    ("Necesito empadronarme en este pueblo.", "Preciso de me registar (empadronar) nesta terra."),
    ("¿Me puede repetir más despacio, por favor?", "Pode repetir mais devagar, por favor?"),
    ("Estoy aprendiendo español poco a poco.", "Estou a aprender espanhol pouco a pouco."),
    ("¿A qué hora empieza la jornada?", "A que horas começa a jornada de trabalho?"),
    ("El contrato es indefinido, ¿verdad?", "O contrato é sem termo, certo?"),
    ("¿La vivienda está incluida en el trabajo?", "A habitação está incluída no trabalho?"),
    ("Mi esposa también busca trabajo.", "A minha esposa também procura trabalho."),
    ("¿Dónde puedo comprar pan fresco?", "Onde posso comprar pão fresco?"),
    ("Hace mucho frío hoy en el campo.", "Está muito frio hoje no campo."),
    ("Necesito un fontanero, hay una fuga.", "Preciso de um canalizador, há uma fuga."),
    ("¿Tiene cita disponible esta semana?", "Tem consulta disponível esta semana?"),
    ("Quiero abrir una cuenta bancaria.", "Quero abrir uma conta bancária."),
    ("El coche necesita una revisión.", "O carro precisa de uma revisão."),
    ("¿Cuánto falta para llegar a la ciudad?", "Quanto falta para chegar à cidade?"),
    ("Me gusta vivir en un pueblo tranquilo.", "Gosto de viver numa terra tranquila."),
    ("¿Podemos hablar mañana por la mañana?", "Podemos falar amanhã de manhã?"),
    ("Estoy de acuerdo con el precio.", "Concordo com o preço."),
    ("¿Dónde se tiran los residuos orgánicos?", "Onde se deita o lixo orgânico?"),
    ("La cosecha empieza en septiembre.", "A colheita começa em setembro."),
    ("Necesito guantes y botas de trabajo.", "Preciso de luvas e botas de trabalho."),
    ("¿El pueblo tiene centro de salud?", "A terra tem centro de saúde?"),
    ("Feliz Navidad y próspero Año Nuevo.", "Feliz Natal e próspero Ano Novo."),
    ("¿Me ayudas a cargar estas cajas?", "Ajudas-me a carregar estas caixas?"),
    ("Todo va a salir bien, paso a paso.", "Tudo vai correr bem, passo a passo."),
]


def frase_do_dia(dia: date | None = None) -> tuple[str, str]:
    dia = dia or date.today()
    return FRASES_ESPANHOL[dia.toordinal() % len(FRASES_ESPANHOL)]


# ---------------------------------------------------------------------------
# Estado dos serviços da VM
# ---------------------------------------------------------------------------

def verificar_saude(urls: dict[str, str], getter=None) -> list[tuple[str, bool, str]]:
    getter = getter or requests.get
    resultados: list[tuple[str, bool, str]] = []
    for nome, url in urls.items():
        try:
            resposta = getter(url, timeout=5)
            ok = resposta.status_code < 400
            resultados.append((nome, ok, f"HTTP {resposta.status_code}"))
        except requests.RequestException as exc:
            resultados.append((nome, False, exc.__class__.__name__))
    return resultados


# ---------------------------------------------------------------------------
# Handlers do Telegram
# ---------------------------------------------------------------------------

MENSAGEM_SEM_AUTORIZACAO = (
    "Este comando é só para utilizadores autorizados. "
    "Se és o Manno ou a Rayana, o teu ID numérico tem de estar em "
    "TELEGRAM_ALLOWED_USER_IDS na configuração do bot."
)


def _autorizado(update) -> bool:
    autorizados = ids_autorizados(os.environ.get("TELEGRAM_ALLOWED_USER_IDS"))
    user = update.effective_user
    return esta_autorizado(user.id if user else None, autorizados)


async def cmd_start(update, context) -> None:
    await update.message.reply_text(
        "Olá! Sou o assistente do Manno e da Rayana.\n\n"
        "/captura texto ou link — guarda uma captura\n"
        "/ideia texto — guarda uma ideia\n"
        "/lembrete AAAA-MM-DD HH:MM texto — regista um lembrete\n"
        "/tarefas — lembretes e capturas recentes\n"
        "/vm — estado dos serviços da VM\n"
        "/espanhol — frase de espanhol do dia"
    )


async def _capturar(update, context, tipo: str) -> None:
    if not _autorizado(update):
        await update.message.reply_text(MENSAGEM_SEM_AUTORIZACAO)
        return
    texto = " ".join(context.args or []).strip()
    if not texto:
        await update.message.reply_text(f"Uso: /{tipo} o teu texto ou link")
        return
    entrada = {
        "tipo": tipo,
        "texto": texto,
        "de": update.effective_user.id if update.effective_user else None,
        "quando": datetime.now().isoformat(timespec="seconds"),
    }
    destino = guardar_entrada(
        entrada, ficheiro_de_dados(), os.environ.get("N8N_WEBHOOK_URL") or None
    )
    await update.message.reply_text(f"Guardado: {destino}.")


async def cmd_captura(update, context) -> None:
    await _capturar(update, context, "captura")


async def cmd_ideia(update, context) -> None:
    await _capturar(update, context, "ideia")


async def cmd_lembrete(update, context) -> None:
    if not _autorizado(update):
        await update.message.reply_text(MENSAGEM_SEM_AUTORIZACAO)
        return
    texto = " ".join(context.args or []).strip()
    try:
        quando, assunto = interpretar_lembrete(texto)
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return
    entrada = {
        "tipo": "lembrete",
        "texto": assunto,
        "para": quando.isoformat(timespec="minutes"),
        "de": update.effective_user.id if update.effective_user else None,
        "quando": datetime.now().isoformat(timespec="seconds"),
    }
    destino = guardar_entrada(
        entrada, ficheiro_de_dados(), os.environ.get("N8N_WEBHOOK_URL") or None
    )
    await update.message.reply_text(
        f"Lembrete registado para {quando:%d/%m/%Y %H:%M}: {assunto} ({destino})."
    )


async def cmd_tarefas(update, context) -> None:
    if not _autorizado(update):
        await update.message.reply_text(MENSAGEM_SEM_AUTORIZACAO)
        return
    entradas = ler_entradas(ficheiro_de_dados())
    if not entradas:
        await update.message.reply_text("Ainda não há capturas nem lembretes guardados.")
        return
    linhas = []
    for e in entradas[-10:]:
        if e.get("tipo") == "lembrete":
            linhas.append(f"⏰ {e.get('para', '?')} — {e.get('texto', '')}")
        else:
            linhas.append(f"• [{e.get('tipo', 'captura')}] {e.get('texto', '')}")
    await update.message.reply_text("Recentes:\n" + "\n".join(linhas))


async def cmd_vm(update, context) -> None:
    if not _autorizado(update):
        await update.message.reply_text(MENSAGEM_SEM_AUTORIZACAO)
        return
    urls = urls_de_saude(os.environ.get("HEALTH_URLS"))
    if not urls:
        await update.message.reply_text(
            "Sem serviços configurados. Define HEALTH_URLS, por exemplo: "
            "n8n=https://mannotec.duckdns.org,postiz=https://mannopostiz.duckdns.org"
        )
        return
    linhas = [
        f"{'✅' if ok else '❌'} {nome}: {detalhe}"
        for nome, ok, detalhe in verificar_saude(urls)
    ]
    await update.message.reply_text("Estado dos serviços:\n" + "\n".join(linhas))


async def cmd_espanhol(update, context) -> None:
    frase, traducao = frase_do_dia()
    await update.message.reply_text(f"🇪🇸 {frase}\n🇵🇹 {traducao}")


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit(
            "Erro: TELEGRAM_BOT_TOKEN não definido. "
            "Define o token do @mannoray_assistente_bot na variável de ambiente "
            "(nunca no código nem no Git)."
        )
    if Application is None:
        raise SystemExit(
            "Erro: biblioteca python-telegram-bot não instalada. "
            "Corre: pip install -r requirements.txt"
        )
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("captura", cmd_captura))
    app.add_handler(CommandHandler("ideia", cmd_ideia))
    app.add_handler(CommandHandler("lembrete", cmd_lembrete))
    app.add_handler(CommandHandler("tarefas", cmd_tarefas))
    app.add_handler(CommandHandler("vm", cmd_vm))
    app.add_handler(CommandHandler("espanhol", cmd_espanhol))
    app.run_polling()


if __name__ == "__main__":
    main()
