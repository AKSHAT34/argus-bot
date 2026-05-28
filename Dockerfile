# Use official Python 3.12 image as base (required for pandas_ta>=0.3.14)
FROM python:3.12-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1
ENV PYTHONPATH /app

# Set work directory
WORKDIR /app

# Install system dependencies (SQLite, build-essential for some pip packages)
RUN apt-get update && apt-get install -y --no-install-recommends \
    sqlite3 \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies first to cache the layer
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the project
COPY . /app/

# Create data directories if they don't exist
RUN mkdir -p data/logs data/models data/exports

# Expose API port
EXPOSE 8000

# Start the main trading bot
CMD ["python", "main.py"]
