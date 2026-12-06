"""Container health check: the app answers on /healthz (and so does its database).

It talks to gunicorn directly, so it sends the instance's own host name: the request would
otherwise be refused by ALLOWED_HOSTS.
"""

import os
import sys
import urllib.request
from urllib.parse import urlparse

site_url = os.environ.get("SITE_URL", "http://localhost:8080")
request = urllib.request.Request(
    "http://127.0.0.1:8000/healthz", headers={"Host": urlparse(site_url).netloc}
)
try:
    with urllib.request.urlopen(request, timeout=4) as response:
        sys.exit(0 if response.status == 200 else 1)
except Exception:
    sys.exit(1)
