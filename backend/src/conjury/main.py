"""Entry point: `uvicorn conjury.main:app --reload`"""

from .api import create_app

app = create_app()
