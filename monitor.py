import argparse
from collections import Counter
import math
import sys
import time
from urllib.parse import urlsplit


TARGET_DOMAIN = "subtrack-teal-theta.vercel.app"
# Reference IPs; HTTPS requests use the domain for certificate verification.
TARGET_IPS = [
    "64.29.17.131",
    "216.198.79.131",
]
TARGET_PORT = 443
PROTOCOL = "HTTPS"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Monitor HTTP(S) status and response-header latency.")
    parser.add_argument(
        "--url", default=f"{PROTOCOL.lower()}://{TARGET_DOMAIN}:{TARGET_PORT}/",
        help="HTTP(S) URL to monitor (default: %(default)s)",
    )
    parser.add_argument("-n", "--count", type=int, default=1, help="request count (0: unlimited, default: 1)")
    parser.add_argument("--timeout", type=float, default=5, help="connect/read timeout in seconds (0–60, default: 5)")
    args = parser.parse_args(argv)

    if args.count < 0:
        parser.error("count must be 0 (unlimited) or a positive integer")
    if not math.isfinite(args.timeout) or not 0 < args.timeout <= 60:
        parser.error("timeout must be a finite number greater than 0 and at most 60")
    try:
        target = urlsplit(args.url)
        if target.scheme not in ("http", "https") or not target.hostname:
            raise ValueError("URL must include http:// or https:// and a hostname")
        if target.port is not None and not 1 <= target.port <= 65535:
            raise ValueError("URL port must be between 1 and 65535")
        if target.username is not None or target.password is not None:
            raise ValueError("URL must not contain credentials")
        if any(ord(character) <= 32 or ord(character) == 127 for character in args.url):
            raise ValueError("URL must not contain whitespace or control characters")
    except ValueError as error:
        parser.error(str(error))

    try:
        import requests
    except ImportError as error:
        print(f"Dependency error: {error}. Run: python -m pip install -r requirements.txt", file=sys.stderr)
        return 1

    class HeaderSession(requests.Session):
        # Requests otherwise reads redirect bodies even with allow_redirects=False.
        def get_redirect_target(self, response):
            return None

    results = Counter()
    success = 0
    responses = 0
    total_latency = 0
    minimum_latency = math.inf
    maximum_latency = 0
    interrupted = False
    current = 0
    planned_requests = args.count or "unlimited"

    print("HTTP(S) PERFORMANCE MONITOR")
    print(f"Target: {args.url}")
    print(f"Planned Requests: {planned_requests} | Timeout: {args.timeout}s | Interval: 1s")
    start_time = time.perf_counter()
    try:
        while args.count == 0 or current < args.count:
            if current:
                time.sleep(1)
            try:
                request_start = time.perf_counter()
                with HeaderSession() as session, session.get(
                    args.url, timeout=args.timeout, allow_redirects=False, stream=True,
                ) as response:
                    status = response.status_code
                    latency = (time.perf_counter() - request_start) * 1000
                responses += 1
                total_latency += latency
                minimum_latency = min(minimum_latency, latency)
                maximum_latency = max(maximum_latency, latency)
                if 200 <= status < 300:
                    success += 1
            except requests.RequestException as error:
                status = "FAILED"
                print(f"Request failed: {error}", file=sys.stderr)

            results[status] += 1
            current = sum(results.values())
            elapsed = time.perf_counter() - start_time
            average = total_latency / responses if responses else 0
            rps = current / elapsed if elapsed > 0 else 0
            print(
                f"Request: {current}/{planned_requests} | Status: {status} | "
                f"Success: {success} | Failed: {current - success} | "
                f"Avg: {average:.2f} ms | RPS: {rps:.2f}",
                flush=True,
            )
    except KeyboardInterrupt:
        interrupted = True
        print("\nPengujian dihentikan pengguna.")

    total_time = time.perf_counter() - start_time
    completed = sum(results.values())
    failed = completed - success
    print("\nFINAL REPORT")
    print(f"Target              : {args.url}")
    print(f"Total Requests      : {completed}")
    print(f"Successful Requests : {success}")
    print(f"Failed Requests     : {failed}")
    print(f"Average Latency     : {total_latency / responses:.2f} ms" if responses else "Average Latency     : N/A")
    print(f"Minimum Latency     : {minimum_latency:.2f} ms" if responses else "Minimum Latency     : N/A")
    print(f"Maximum Latency     : {maximum_latency:.2f} ms" if responses else "Maximum Latency     : N/A")
    print(f"Total Duration      : {total_time:.2f} seconds")
    print(f"Average RPS         : {completed / total_time:.2f}" if total_time > 0 else "Average RPS         : N/A")
    print("\nHTTP STATUS DISTRIBUTION")
    for status, count in sorted(results.items(), key=lambda item: str(item[0])):
        print(f"  {status}: {count}")
    print("TEST INTERRUPTED" if interrupted else "TEST COMPLETED")
    return 130 if interrupted else int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
