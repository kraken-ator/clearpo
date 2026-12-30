FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libtesseract-dev libleptonica-dev pkg-config g++ && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./
COPY web/ ./
COPY data/*.json data/schema.sql ./
ADD data/resources.tar.gz /app/
RUN chmod -R a+rX /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RENDER=true
USER 10001
CMD ["python","hosted.py"]
