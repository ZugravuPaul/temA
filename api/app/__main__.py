import os

import uvicorn

if __name__ == "__main__":
    secure = os.getenv("SECURE_MODE", "0") == "1"
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        # [VULN API8] header-ul "server: uvicorn" dezvăluie tehnologia; [FIX] dezactivat
        server_header=not secure,
        proxy_headers=False,
        workers=1,
    )
