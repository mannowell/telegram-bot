FROM python:3.9-slim

WORKDIR /app

# Instala dependências
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copia o código do bot
COPY bot_telegram.py .

# Comando para iniciar o bot
CMD ["python", "bot_telegram.py"]