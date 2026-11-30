"""Create a private, single-host Compose configuration without overwriting credentials."""

import argparse
import os
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit


def hostname(value):
    pattern = r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if not re.fullmatch(pattern, value, flags=re.ASCII):
        raise argparse.ArgumentTypeError("Supply a DNS hostname without a scheme or path.")
    return value


def origin(value):
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or value != f"https://{parsed.hostname}":
        raise argparse.ArgumentTypeError("Supply the HTTPS website origin without a path.")
    return f"https://{hostname(parsed.hostname)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-domain", required=True, type=hostname)
    parser.add_argument("--media-domain", required=True, type=hostname)
    parser.add_argument("--web-origin", required=True, type=origin)
    args = parser.parse_args()
    if args.api_domain == args.media_domain:
        parser.error("Use separate API and media hostnames.")
    path = Path(".env.selfhost")
    values = {
        "API_DOMAIN": args.api_domain, "MEDIA_DOMAIN": args.media_domain, "WEB_ORIGIN": args.web_origin,
    }
    for name in ("DATABASE_PASSWORD", "POSTGRES_ADMIN_PASSWORD", "VALKEY_PASSWORD", "S3_SECRET_KEY",
                 "ADMIN_API_KEY", "REVIEWER_API_KEY", "SERVICE_API_KEY", "METRICS_API_KEY"):
        values[name] = secrets.token_hex(32)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        parser.error(f"{path} already exists. Reuse it when redeploying.")
    with os.fdopen(fd, "w") as output:
        for name, value in values.items():
            output.write(f"{name}={value}\n")
    print(f"Created {path} for {args.api_domain}.")


if __name__ == "__main__":
    main()
