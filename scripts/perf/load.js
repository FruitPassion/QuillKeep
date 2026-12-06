// Load test with k6 (https://k6.io): readers of the wiki arriving at a steady rate.
//
//   docker run --rm -i --network host -e BASE_URL=http://localhost:8080 -e RATE=1000 \
//     -v "$PWD/scripts/perf:/perf" grafana/k6 run /perf/load.js
//
// What matters to a server is requests per second, not "users": a reader asks for a page every
// 20 to 60 seconds, so 10 000 people reading at the same time are about 200 to 500 requests per
// second. Set RATE to what you want to survive (the default, 1000, is two to five times that).
//
// Environment: BASE_URL; RATE (requests/s, default 1000); DURATION (seconds at that rate, default
// 60); LANGUAGE (default: none; "fr" for a multilingual instance, whose addresses start with it); PAGES (comma-separated paths to ask for; default: the links found
// on the home page); MEMBER_SESSION (the value of a "sessionid" cookie: with it, MEMBER_SHARE of
// the requests, default 0.1, are made as that signed-in member, which the gateway never serves
// from its cache).
import http from "k6/http";
import { check } from "k6";

const BASE = __ENV.BASE_URL || "http://localhost:8080";
const RATE = parseInt(__ENV.RATE || "1000");
const DURATION = parseInt(__ENV.DURATION || "60");
const LANGUAGE = __ENV.LANGUAGE || "";
const PREFIX = LANGUAGE ? `/${LANGUAGE}` : "";
const MEMBER_SHARE = parseFloat(__ENV.MEMBER_SHARE || "0.1");
const PAGES = (__ENV.PAGES || "").split(",").filter(Boolean);

export const options = {
  scenarios: {
    readers: {
      executor: "ramping-arrival-rate",
      startRate: Math.max(1, Math.floor(RATE / 10)),
      timeUnit: "1s",
      preAllocatedVUs: Math.min(2000, Math.max(50, Math.floor(RATE / 4))),
      maxVUs: 4000,
      stages: [
        { target: RATE, duration: "10s" },
        { target: RATE, duration: `${DURATION}s` },
      ],
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: ["p(95)<200"],
  },
  summaryTrendStats: ["avg", "med", "p(90)", "p(95)", "p(99)", "max"],
};

export function setup() {
  if (PAGES.length) return { pages: PAGES };
  const html = http.get(`${BASE}${PREFIX}/`).body;
  const links = new RegExp(`href="(${PREFIX}/[a-z0-9\\-/]+/)"`, "g");
  const found = [...html.matchAll(links)].map((m) => m[1]);
  return { pages: found.length ? found : [`${PREFIX}/`] };
}

export default function (data) {
  const params = { headers: { "Accept-Language": LANGUAGE || "en" } };
  if (__ENV.MEMBER_SESSION && Math.random() < MEMBER_SHARE) {
    params.cookies = { sessionid: __ENV.MEMBER_SESSION };
  }
  const path = data.pages[Math.floor(Math.random() * data.pages.length)];
  const res = http.get(`${BASE}${path}`, params);
  check(res, { "status is 200": (r) => r.status === 200 });
}
