from telegram import Update, Bot
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters, CallbackContext
import requests

# Configurações
TELEGRAM_TOKEN = "8419575752:AAFVO8D4LQrgc3UQwunhLIdqyqor7YlCIF0"
OPENCLAW_URL = "http://<IP_TAILSCALE_OPENCLAW>:10000/scrape"
AUTO_GPT_URL = "http://<IP_TAILSCALE_GCP>:8000/task"

# Funções dos comandos
async def scrape(update: Update, context: CallbackContext) -> None:
    url = context.args[0] if context.args else None
    if not url:
        await update.message.reply_text("Por favor, forneça uma URL para scraping.")
        return

    try:
        response = requests.post(OPENCLAW_URL, json={"url": url})
        response.raise_for_status()
        await update.message.reply_text(f"Conteúdo extraído:\n{response.json()}")
    except Exception as e:
        await update.message.reply_text(f"Erro ao fazer scraping: {e}")

def task(update: Update, context: CallbackContext) -> None:
    description = " ".join(context.args) if context.args else None
    if not description:
        update.message.reply_text("Por favor, forneça uma descrição para a tarefa.")
        return

    try:
        response = requests.post(AUTO_GPT_URL, json={"description": description})
        response.raise_for_status()
        update.message.reply_text(f"Tarefa enviada com sucesso:\n{response.json()}")
    except Exception as e:
        update.message.reply_text(f"Erro ao enviar tarefa: {e}")

# Configuração do bot
def main() -> None:
    updater = Updater(TELEGRAM_TOKEN)
    dp = updater.dispatcher

    dp.add_handler(CommandHandler("scrape", scrape))
    dp.add_handler(CommandHandler("task", task))

    updater.start_polling()
    updater.idle()

if __name__ == "__main__":
    main()