"""ILDE Discovery Service entry point."""

import os
import uvicorn

from .app import app

if __name__ == "__main__":
    uvicorn.run(
        "services.discovery.app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8001")),
        reload=True,
    )
