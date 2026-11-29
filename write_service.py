"""
Manuel, TEK SEFERLİK yazma servisi. Okuma sürücüsünden AYRIDIR (ayrı bağlantı).
- Otomatik tekrar yok, döngü yok. Her write_once çağrısı EN FAZLA bir db_write isteği üretir.
- Zaman aşımında sonuç 'BELİRSİZ' olarak bildirilir, yeniden denenmez.
"""
import csv, os, struct, threading, time
import addressing as A

LOG_DIR = os.path.join(os.path.expanduser("~"), "PLCScope")
LOG_FILE = os.path.join(LOG_DIR, "yazma_log.csv")
WRITABLE = ["BOOL", "BYTE", "SINT", "USINT", "WORD", "INT", "UINT", "DWORD", "DINT", "UDINT", "REAL", "LREAL"]
_FMT = {"BYTE": ">B", "SINT": ">b", "USINT": ">B", "WORD": ">H", "INT": ">h", "UINT": ">H",
        "DWORD": ">I", "DINT": ">i", "UDINT": ">I", "REAL": ">f", "LREAL": ">d"}
_KIND_SIZE = {"B": (1,), "W": (2,), "D": (4, 8)}

def encode(t: str, text: str) -> bytes:
    t = t.upper(); text = text.strip()
    try:
        if t == "BOOL":
            if text.lower() in ("true", "1"): return b"\x01"
            if text.lower() in ("false", "0"): return b"\x00"
            raise A.AddressError("BOOL için TRUE/FALSE veya 1/0 girin")
        if t in ("REAL", "LREAL"):
            return struct.pack(_FMT[t], float(text.replace(",", ".")))
        return struct.pack(_FMT[t], int(text, 0))
    except (struct.error, ValueError, KeyError, OverflowError):
        raise A.AddressError(f"'{text}' değeri {t} tipine uymuyor veya aralık dışı")

def validate(addr: str, t: str, value: str):
    db, kind, by, bit = A.parse_db(addr)
    if t not in WRITABLE:
        raise A.AddressError(f"{t} tipi yazma için desteklenmiyor")
    if kind == "X" and t != "BOOL":
        raise A.AddressError("DBX adresi yalnızca BOOL ile kullanılır")
    if kind != "X" and (t == "BOOL" or A.type_size(t) not in _KIND_SIZE[kind]):
        raise A.AddressError(f"DB{kind} adresi ile {t} tipi uyumsuz")
    return db, kind, by, bit, encode(t, value)

class S7WriteService:
    def __init__(self):
        self._busy = threading.Lock()

    def _log(self, row):
        os.makedirs(LOG_DIR, exist_ok=True)
        new = not os.path.exists(LOG_FILE)
        with open(LOG_FILE, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            if new: w.writerow(["Zaman", "Kullanıcı", "PLC", "Adres", "Tip", "Önceki", "Gönderilen", "Sonuç"])
            w.writerow(row)

    def write_once(self, conn, addr, t, value, user=""):
        """conn=(ip,port,rack,slot). Dönüş: (durum, mesaj)."""
        if not self._busy.acquire(blocking=False):
            return "REDDEDİLDİ", "Başka bir yazma işlemi sürüyor."
        import snap7
        c = snap7.client.Client(); prev = "okunamadı"; status = "BAŞARISIZ"
        try:
            db, kind, by, bit, payload = validate(addr, t, value)
            ip, port, rack, slot = conn
            c.connect(ip, rack, slot, port)
            try:
                size = len(payload)
                old = bytes(c.db_read(db, by, size))
                prev = A.decode(t, old, bit or 0) if t != "BOOL" else A.decode("BOOL", old, bit)
            except Exception:
                old = None
            if t == "BOOL":
                if old is None: raise RuntimeError("BOOL yazmak için bayt okunamadı")
                b = old[0] | (1 << bit) if payload[0] else old[0] & ~(1 << bit) & 0xFF
                payload = bytes([b])
            c.db_write(db, by, bytearray(payload))     # TEK istek
            status = "BAŞARILI"; msg = f"{addr} = {value} yazıldı."
        except A.AddressError as e:
            status, msg = "GEÇERSİZ", str(e)
        except Exception as e:
            status = "BELİRSİZ"
            msg = f"Yazma hatası/zaman aşımı: {e}. Değerin PLC'ye ulaşmış olması mümkündür; OTOMATİK TEKRAR YAPILMADI. Geri okuyarak kontrol edin."
        finally:
            try: c.disconnect()
            except Exception: pass
            self._busy.release()
        if status != "GEÇERSİZ":
            self._log([time.strftime("%Y-%m-%d %H:%M:%S"), user or os.environ.get("USERNAME", ""), f"{conn[0]}:{conn[1]}",
                       addr, t, prev, value, status])
        return status, msg

    def read_back(self, conn, addr, t):
        """Kullanıcı onaylı TEK seferlik geri okuma."""
        import snap7
        db, kind, by, bit = A.parse_db(addr)
        c = snap7.client.Client()
        try:
            c.connect(conn[0], conn[2], conn[3], conn[1])
            raw = bytes(c.db_read(db, by, A.type_size(t)))
            return A.decode(t, raw, bit or 0)
        finally:
            try: c.disconnect()
            except Exception: pass
