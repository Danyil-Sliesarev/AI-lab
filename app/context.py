from pathlib import Path
import re
from .models import ProviderInput

DATA = Path(__file__).parent / "data"
TEMPLATE_VERSION = "v1"
SCHEMA_VERSION = "1"
PRIVATE = re.compile(r"[\w.+-]+@[\w.-]+\.[\w-]+|(?<!\w)\+?\d[\d ()-]{7,}\d")

def context(text):
    return ProviderInput(text=PRIVATE.sub("[контакт]", text)[:800], template=TEMPLATE_VERSION)

def render(request):
    template = (DATA / f"context.{TEMPLATE_VERSION}.txt").read_text(encoding="utf-8").strip()
    return template.format(ticket=request.text)
