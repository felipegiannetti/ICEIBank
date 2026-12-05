FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY transacoes.py ./

ENV DATA_DIR=/dados
VOLUME /dados

CMD ["python", "-m", "app.main"]
