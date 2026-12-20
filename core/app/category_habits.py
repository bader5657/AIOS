"""Ingatan M3c: kategori biasa untuk keterangan mutasi (docs/business/ingatan.md, Owner 2026-12-20).

The usual category of a money record is read from the records the Owner already categorized: entries whose
description has the same words (bank wording and numbers left out) and the same direction (masuk / keluar).
A category counts as usual when it was used at least twice and more often than any other. Nothing is stored
and nothing is changed: it is only shown as "biasanya ..." with the command to type.
"""
import re

USUAL_TIMES = 2
MIN_LETTERS = 3
# Bank wording that says how money moved, not who or what it was for.
BANK_WORDS = frozenset("""
TRSF TRF TRANSFER BANKING EBANKING MBANKING KBCA KLIKBCA BCA BIF BIFAST FAST SWITCHING SETORAN TUNAI TARIKAN
ATM DEBIT KREDIT KARTU QRIS FTSCY FTFVA FTCHG CHG DARI UNTUK KEPADA YTH BERSAMA ANTAR REK REKENING NOREK BANK
MANDIRI BRI BNI CIMB PERMATA DANAMON BSI BTN OCBC PANIN MEGA SINARMAS JAGO SEABANK BLU DANA OVO GOPAY SHOPEEPAY
PEMBAYARAN BAYAR VIA ONLINE TRANSAKSI WSID MCM TELLER CABANG KCU KCP DOMESTIK
""".split())
_WORD = re.compile(r"[A-Za-z]+")


def key(note):
    """The words that name who or what a record was for; empty when there are none."""
    if type(note) is not str:
        return frozenset()
    return frozenset(word for word in (found.upper() for found in _WORD.findall(note))
                     if len(word) >= MIN_LETTERS and word not in BANK_WORDS)


class Habits:
    """habits: (kind, note, category name) of categorized records, any order."""

    def __init__(self, habits):
        counts = {}
        for kind, note, category in habits:
            words = key(note)
            if words:
                bucket = counts.setdefault((kind, words), {})
                bucket[category] = bucket.get(category, 0) + 1
        self._usual = {}
        for found, bucket in counts.items():
            ranked = sorted(bucket.items(), key=lambda item: (-item[1], item[0]))
            if ranked[0][1] >= USUAL_TIMES and (len(ranked) == 1 or ranked[0][1] > ranked[1][1]):
                self._usual[found] = ranked[0][0]

    def usual(self, kind, note):
        """The usual category for a record of this kind and description, or None."""
        words = key(note)
        return self._usual.get((kind, words)) if words else None
