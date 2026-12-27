import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from application import create_app
from scripts.verify_release import production_app
from startup import logger

load_dotenv(Path.cwd() / ".env")
app = production_app() if os.getenv("WAREHOUSE_ENV") == "production" else create_app()


def run() -> None:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    logger.info(f"Starting on {host}:{port}")
    uvicorn.run(app, host=host, port=port, proxy_headers=False, access_log=False)


if __name__ == "__main__":
    run()
