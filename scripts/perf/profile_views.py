"""Time the main views and count their SQL queries, for an anonymous visitor, a signed-in
member and a staff user. Run it on a database filled by ``manage.py seed_perf``:

    cd app
    DJANGO_SETTINGS_MODULE=quillkeep.settings.dev DATA_DIR=/path/to/data \
        python ../scripts/perf/profile_views.py [--runs 30] [--markdown]

It goes through Django's test client: no network, no web server, so the figures are the cost of
the application itself (middleware, views, queries, templates).
"""

import argparse
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app" / "apps"))

import django  # noqa: E402

django.setup()

from django.contrib.auth import get_user_model  # noqa: E402
from django.contrib.auth.models import AnonymousUser  # noqa: E402
from django.db import connection, models  # noqa: E402
from django.test import Client  # noqa: E402
from django.urls import reverse  # noqa: E402

from campaigns.models import Campaign  # noqa: E402
from pages.models import Page  # noqa: E402


def pick_urls():
    anonymous = AnonymousUser()
    published = Page.objects.filter(is_published=True)
    deep = next(
        p
        for p in published.exclude(content_md="").order_by("-level")[:3000]
        if p.has_access(anonymous)
    )
    folder = next(
        p
        for p in published.filter(content_md="", rght__gt=models.F("lft") + 1)
        if p.has_access(anonymous)
    )
    campaign = next(
        c for c in Campaign.objects.order_by("id") if c.has_access(anonymous)
    )
    return {
        "home": reverse("home"),
        "page (deep)": deep.get_absolute_url(),
        "folder": folder.get_absolute_url(),
        "preview (JSON)": reverse("page-preview", args=[deep.pk]),
        "search": reverse("search") + "?q=dragon",
        "campaigns": reverse("campaign-list"),
        "campaign": reverse("campaign-detail", args=[campaign.slug]),
        "calendar": reverse("calendar"),
    }


def measure(client, url, runs):
    count = 0

    def counting(execute, sql, params, many, context):
        nonlocal count
        count += 1
        return execute(sql, params, many, context)

    # Not CaptureQueriesContext: it keeps only the last 9000 queries, and some views make more.
    with connection.execute_wrapper(counting):
        response = client.get(url, HTTP_HOST="localhost")
    status = response.status_code
    size = len(response.content)
    client.get(url, HTTP_HOST="localhost")  # warm up
    times = []
    for _ in range(runs):
        started = time.perf_counter()
        client.get(url, HTTP_HOST="localhost")
        times.append((time.perf_counter() - started) * 1000)
    times.sort()
    return {
        "status": status,
        "queries": count,
        "p50": statistics.median(times),
        "p95": times[max(0, int(len(times) * 0.95) - 1)],
        "kb": size / 1024,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--only", nargs="*", help="names of the views to measure")
    args = parser.parse_args()

    user_model = get_user_model()
    personas = {"anonymous": None}
    personas["member"] = user_model.objects.get(username="perf-user-1")
    personas["staff"] = user_model.objects.get(username="perf-admin")
    urls = pick_urls()
    if args.only:
        urls = {n: u for n, u in urls.items() if n in args.only}

    rows = []
    for persona, user in personas.items():
        client = Client()
        if user:
            client.force_login(user)
        for name, url in urls.items():
            result = measure(client, url, args.runs)
            rows.append((persona, name, url, result))
            print(
                f"  .. {persona} {name}: {result['p50']:.0f} ms",
                file=sys.stderr,
                flush=True,
            )

    print(f"pages: {Page.objects.count()}, runs per view: {args.runs}\n")
    if args.markdown:
        print("| visitor | view | status | SQL queries | p50 ms | p95 ms | HTML KB |")
        print("|---|---|---|---|---|---|---|")
    for persona, name, _url, r in rows:
        if args.markdown:
            print(
                f"| {persona} | {name} | {r['status']} | {r['queries']} | "
                f"{r['p50']:.0f} | {r['p95']:.0f} | {r['kb']:.0f} |"
            )
        else:
            print(
                f"{persona:10} {name:16} {r['status']}  {r['queries']:4} queries  "
                f"p50 {r['p50']:7.1f} ms  p95 {r['p95']:7.1f} ms  {r['kb']:6.0f} KB"
            )


if __name__ == "__main__":
    main()
