#!/usr/bin/env python3
import justpy as jp
import json
from .base import OokPage


@jp.SetRoute('/api')
def api(request):
    wp = OokPage(dark=True, title="Ook API")
    name = request.query_params.get('name', 'world')
    wp.html = json.dumps({"value": f"hello {name}"})
    return wp
