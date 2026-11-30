FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --system --uid 10001 demo
COPY payments_consulting ./payments_consulting
COPY data ./data
USER demo
EXPOSE 8080
CMD ["python", "-m", "payments_consulting.dashboard", "--host", "0.0.0.0", "--port", "8080"]
