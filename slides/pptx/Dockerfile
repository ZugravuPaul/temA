FROM python:3.12-slim

# LibreOffice + poppler doar pentru previzualizare (PDF / PNG); fonturi compatibile metric
# cu Calibri (Carlito) și Courier New (Liberation Mono), ca randarea să corespundă cu PowerPoint.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-impress poppler-utils \
       fonts-crosextra-carlito fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir python-pptx==1.0.2

WORKDIR /work
COPY build_pptx.py render.sh ./
CMD ["sh", "render.sh"]
