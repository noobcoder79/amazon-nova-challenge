"""Start the API: `python backend/main.py`. It listens on this computer only unless HOST says otherwise.

HOST and PORT come from the shell. They are not read from .env.
"""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.api:create_app",
        factory=True,
        host=os.getenv("HOST") or "127.0.0.1",
        port=int(os.getenv("PORT") or "8000"),
    )
