"""ILDE Processing Service entry point."""

import os
import uvicorn

from .app import app

if __name__ == "__main__":
    uvicorn.run(
        "services.processing.app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8005")),
        reload=True,
    )
