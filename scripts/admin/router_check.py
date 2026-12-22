#!/usr/bin/env python3
"""Uji Specialist Router / Otak di server tanpa Telegram (Owner 2026-12-17: "Ya, buatkan").

    cd /opt/aios-src && sudo env PYTHONDONTWRITEBYTECODE=1 /opt/aios/runtime/venv/bin/python \
        scripts/admin/router_check.py

Builds the Router exactly as the bot does (runtime.env, same models: Claude first, local AI as
fallback, money talk local only) and gives it made-up sentences as the Owner, an Admin and someone
who is neither. It only asks the Router what it WOULD do: no command is run, nothing is sent to
Telegram, nothing is written to the database (it reads the roles and the memories only). A pending
[Jalankan] button is cancelled at once.

Prints one line per case, `OK` or `GAGAL: <why>`, then `SEMUA OK` or `<n> GAGAL`. Never prints a
key, an address or a database row. The answers come from an AI, so a case may now and then be
answered differently; run it again before concluding.
"""
import contextlib
import io
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RUNTIME_ENV = "/opt/aios/runtime/config/runtime.env"
OUTSIDER_ID = 1  # a Telegram ID that is neither the Owner nor a member


def _texts(outcome):
    return [reply.text for reply in outcome.replies]


def _buttons(outcome):
    return [button for reply in outcome.replies for row in reply.buttons for button in row]


def cases(owner):
    """(code, who, sentence, check). `check(outcome, router)` returns None when right, else why.
    `owner` presses Batal on the Owner's pending change, so nothing is left waiting."""
    from core.app import advisor, specialist_router as sr

    action_labels = set(sr.ACTIONS.values()) | {"❌ Batal"}

    def runs(*commands):
        def check(outcome, router):
            got = tuple(command.casefold() for command in outcome.runs)
            return None if got == commands else f"dijalankan {got or 'tidak ada'}, seharusnya {commands}"
        return check

    def combined(*commands):
        def check(outcome, router):
            if not outcome.combine:
                return "bukan jawaban gabungan"
            got = sorted(command.casefold() for command in outcome.runs)
            if got != sorted(commands):
                return f"dijalankan {tuple(got) or 'tidak ada'}, seharusnya {commands}"
            if set(outcome.agents) != {sr.ADMIN, sr.KEUANGAN}:
                return f"bagian {outcome.agents}, seharusnya Admin usaha dan Keuangan"
            return None
        return check

    def owner_change(outcome, router):
        labels = [label for label, _ in _buttons(outcome)]
        if outcome.runs or labels != ["✅ Jalankan", "❌ Batal"]:
            return f"tombol {labels}, seharusnya Jalankan dan Batal"
        cancel = _buttons(outcome)[1][1]
        pressed = router.press(owner, cancel)  # nothing changes: the pending button is dropped
        if _texts(pressed) != [sr.CANCELLED]:
            return "Batal tidak menjawab 'Dibatalkan'"
        return None

    def choices(*allowed):
        """Only actions that fit the sentence count: `allowed` are the bare commands."""
        allowed_labels = {sr.ACTIONS[command] for command in allowed} | {"❌ Batal"}

        def check(outcome, router):
            labels = [label for label, _ in _buttons(outcome)]
            if outcome.runs:
                # A clear sentence may also go straight to one fitting action; that is right too.
                got = tuple(command.casefold() for command in outcome.runs)
                return None if set(got) <= set(allowed) else f"dijalankan {got}, tidak cocok dengan kalimat"
            if not 2 <= len(labels) <= sr.MAX_BUTTONS or labels[-1] != "❌ Batal":
                return f"{len(labels)} tombol, seharusnya 2 sampai 4 dengan Batal"
            if not set(labels) <= action_labels:
                return "ada pilihan yang bukan tindakan"
            if not set(labels) <= allowed_labels:
                return "ada pilihan yang tidak cocok dengan kalimat"
            router.press(owner, _buttons(outcome)[-1][1])  # Batal: nothing left waiting
            return None
        return check

    def single(expected):
        def check(outcome, router):
            return None if _texts(outcome) == [expected] else "jawaban lain"
        return check

    def lead(expected):
        def check(outcome, router):
            texts = _texts(outcome)
            if len(texts) != 1 or not texts[0].startswith(expected) or _buttons(outcome) or outcome.runs:
                return "bukan jawaban langsung yang diharapkan"
            return None
        return check

    def admin_change(outcome, router):
        texts = _texts(outcome)
        if outcome.runs or _buttons(outcome) or not texts or "Maksud Anda" not in texts[-1]:
            return "seharusnya 'Maksud Anda' tanpa tombol Jalankan"
        return None

    return (
        ("U1", "owner", "stok bahan sekarang berapa", runs("stok")),
        ("U2", "owner", "stok bahan dan saldo dompet", combined("stok", "dompet")),
        ("U3", "owner", "tanggal pesanan P-1 harusnya 3 Desember", owner_change),
        ("U4", "owner", "laporan bulan ini",
         choices("laporan penjualan", "laporan pembelian", "dompet", "catatan uang", "pemakaian", "ekspor")),
        # Advisor O12: the Owner's general question is discussed; an Admin's gets one sentence.
        ("U5", "owner", "bagaimana supaya saya lebih fokus dan tidak menunda pekerjaan", lead(advisor.LEAD)),
        ("U12", "admin", "cuaca hari ini bagaimana", single(advisor.ONLY_OWNER)),
        ("U6", "owner", "sebaiknya strategi promosi toko kardus seperti apa agar pelanggan bertambah",
         lead(sr.ADVICE_LEAD)),
        ("U7", "admin", "piutang siapa saja", runs("piutang")),
        ("U8", "admin", "batalkan pesanan P-1", admin_change),
        ("U10", "owner", "bagaimana cara catat pelanggan baru", lead(sr.HOWTO_LEAD)),
        ("U11", "owner", "pelanggan baru", choices("catat pelanggan", "pelanggan", "ubah pelanggan")),
    )


def check_all(router, owner, admin, outsider, out=sys.stdout):
    """Run every case; returns the number that failed. `admin` may be None (cases skipped)."""
    from core.app import specialist_router as sr

    failed = 0
    actors = {"owner": owner, "admin": admin}
    for code, who, sentence, check in cases(owner):
        actor = actors[who]
        if actor is None:
            print(f"{code} LEWAT: belum ada Admin aktif", file=out, flush=True)
            continue
        try:
            with contextlib.redirect_stdout(io.StringIO()):  # the Router's own journal lines
                outcome = router.think(actor, sentence)
                why = check(outcome, router)
        except Exception as error:
            why = f"error {type(error).__name__}"
        if why is None and any(text == sr.FAILED for text in _texts(outcome)):
            why = "AI tidak menjawab"
        failed += why is not None
        print(f"{code} " + ("OK" if why is None else f"GAGAL: {why}"), file=out, flush=True)
    try:
        why = None if not router.serves(outsider) else "orang lain ikut dilayani Router"
    except Exception as error:
        why = f"error {type(error).__name__}"
    failed += why is not None
    print("U9 " + ("OK" if why is None else f"GAGAL: {why}"), file=out, flush=True)
    print("SEMUA OK" if not failed else f"{failed} GAGAL", file=out, flush=True)
    return failed


def main():
    from dotenv import load_dotenv
    load_dotenv(RUNTIME_ENV)
    from core.adapters.telegram.choice_memory import configured_choice_memory
    from core.adapters.telegram.specialist_router import configured_specialist_router
    from core.adapters.postgres_goods_receipt import PostgresGoodsReceiptTransactions
    from core.app.customer_registration import Actor

    router = configured_specialist_router(configured_choice_memory())
    if router is None:
        print("GAGAL: Router mati (perlu AIOS_ROUTER_ENABLED=1, AIOS_BRAIN_ENABLED=1, "
              "AIOS_GOODS_RECEIPT_ENABLED=1 di runtime.env)")
        return 1
    with PostgresGoodsReceiptTransactions(os.environ.get("AIOS_GOODS_RECEIPT_DATABASE_URL"))() as tx:
        owner = tx.owner()
        admins = tx.active_admins()
    if owner is None or owner[1] is not True:
        print("GAGAL: Owner belum terdaftar atau tidak aktif")
        return 1
    owner_actor = Actor(owner[0], owner[0], "private", False)
    admin_actor = Actor(admins[0], admins[0], "private", False) if admins else None
    print("Menguji Router (Claude dulu, AI lokal cadangan). Kalimat soal uang hanya AI lokal, "
          "bisa beberapa menit.", flush=True)
    outsider = Actor(OUTSIDER_ID, OUTSIDER_ID, "private", False)
    return 1 if check_all(router, owner_actor, admin_actor, outsider) else 0


if __name__ == "__main__":
    sys.exit(main())
