FROM python:3.12-slim
WORKDIR /fuzz
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY run_fuzz.py .
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "run_fuzz.py"]
