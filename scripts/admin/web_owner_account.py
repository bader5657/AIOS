"""Akun web Owner langsung di server, tanpa tautan Telegram (rencana W2, docs/business/web.md).

Also the way back in after a forgotten password. Standard library only; asks on the terminal and
prints one SQL statement, so the password never reaches the screen, a file or the shell history:

    python3 /opt/aios-src/scripts/admin/web_owner_account.py | \
        docker exec -i aios-postgres psql -U aios -d aios -v ON_ERROR_STOP=1 --single-transaction
"""
import getpass
import hashlib
import os
import re
import secrets
import sys


def ask_username():
    tty = os.open("/dev/tty", os.O_RDWR)
    os.write(tty, b"Nama pengguna: ")
    found = b""
    while not found.endswith(b"\n"):
        byte = os.read(tty, 1)  # One byte at a time: getpass below must find nothing read ahead.
        if not byte:
            break
        found += byte
    os.close(tty)
    return found.decode().strip().lower()


def main():
    username = ask_username()
    if not re.fullmatch(r"[a-z0-9._-]{3,32}", username):
        sys.exit("Nama pengguna 3-32 huruf kecil, angka, titik, minus atau garis bawah.")
    password = getpass.getpass("Kata sandi baru: ")
    if password != getpass.getpass("Ulangi kata sandi: "):
        sys.exit("Kata sandi tidak sama.")
    if len(password) < 8 or password.isdigit() or len(set(password)) < 4:
        sys.exit("Kata sandi terlalu mudah: paling sedikit 8, campuran huruf dan angka.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1, dklen=32)
    stored = f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"  # The format of core.app.web_login.
    print("INSERT INTO web_accounts (user_id, username, password_hash, must_change, updated_by_actor_reference) "
          f"SELECT telegram_user_id, '{username}', '{stored}', FALSE, 'server:owner' FROM business_owner "
          "WHERE singleton ON CONFLICT (user_id) DO UPDATE SET username = EXCLUDED.username, "
          "password_hash = EXCLUDED.password_hash, must_change = FALSE, failed_count = 0, locked_until = NULL, "
          "updated_at = clock_timestamp(), updated_by_actor_reference = EXCLUDED.updated_by_actor_reference;")


if __name__ == "__main__":
    main()
