from pathlib import Path
from fastapi.templating import Jinja2Templates
from ..core import ook

WEBDIR = Path(__file__).parent

# Single templates instance shared by all routers so filters and globals apply everywhere
templates = Jinja2Templates(directory=WEBDIR/"templates")
templates.env.filters['humansize'] = ook.humanSize
