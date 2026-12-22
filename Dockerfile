FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY hexgen.py .
COPY data ./data

ENTRYPOINT ["python", "hexgen.py"]
CMD ["--help"]
