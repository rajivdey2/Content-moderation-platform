FROM python:3.10-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Copy and install
COPY requirements-hf.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy code
COPY . .

# Expose port
EXPOSE 8000

# Run
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]