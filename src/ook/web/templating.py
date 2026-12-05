from pathlib import Path
from fastapi.templating import Jinja2Templates

WEBDIR = Path(__file__).parent

# Single templates instance shared by all routers so filters and globals apply everywhere
templates = Jinja2Templates(directory=WEBDIR/"templates")
