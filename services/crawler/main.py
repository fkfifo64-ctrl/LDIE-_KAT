"""ILDE Crawler Service entry point."""

import os
import uvicorn

from .app import app

if __name__ == "__main__":
    uvicorn.run(
        "services.crawler.app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8006")),
        reload=True,
    )
