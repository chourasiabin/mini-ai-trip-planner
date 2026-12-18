FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY evals ./evals
COPY scripts ./scripts
COPY tests ./tests
COPY pyproject.toml README.md ./

# Default: mock supplier API. docker-compose overrides for the MCP server.
EXPOSE 8000 8001
CMD ["uvicorn", "app.suppliers.mock_api:app", "--host", "0.0.0.0", "--port", "8000"]
