"""Make activation codes for Jadwal.

Run it here, copy the lines into the codes secret file on the host, and hand the codes to
Mo so he can send one to a customer after the transfer lands. One code per line as
CODE,PAGES — a page is one invoice.

    python scripts/make_codes.py 20 10

prints 20 codes worth 10 pages each.
"""

import secrets
import sys

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I to keep it readable on a phone


def make() -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"JDW-{body[:4]}-{body[4:]}"


def main() -> None:
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    pages = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    for _ in range(count):
        print(f"{make()},{pages}")


if __name__ == "__main__":
    main()
