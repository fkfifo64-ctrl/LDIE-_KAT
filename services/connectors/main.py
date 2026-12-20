"""ILDE Connectors Service entry point."""

import os
import uvicorn

from .app import app

if __name__ == "__main__":
    uvicorn.run(
        "services.connectors.app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8003")),
        reload=True,
    )
