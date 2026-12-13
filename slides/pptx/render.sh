#!/bin/sh
# Generează .pptx în /out și, cu RENDER=1, și un PDF + imagini PNG pentru verificare.
set -e
OUT=/out/${PPTX_NAME:-Securitatea-testarii-API-urilor-web}.pptx
python build_pptx.py "$OUT"
if [ "${RENDER:-1}" = "1" ]; then
  mkdir -p /out/render
  rm -f /out/render/*
  soffice --headless --convert-to pdf --outdir /out/render "$OUT" >/dev/null 2>&1
  pdftoppm -png -r 60 /out/render/*.pdf /out/render/slide
  echo "Previzualizare: slides/render/ (PDF + PNG)"
fi
