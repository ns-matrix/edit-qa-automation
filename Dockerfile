FROM python:3.12-slim
WORKDIR /service
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps chromium
COPY app ./app
COPY examples ./examples
ENV QA_HOST=0.0.0.0 QA_PORT=8000 QA_DATA_DIR=/service/data
EXPOSE 8000
VOLUME ["/service/data"]
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
