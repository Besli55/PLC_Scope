"""Siemens adres çözümleme ve veri tipi decode (Big-endian). Yazma kodu içermez."""
import re, struct
from datetime import datetime, timedelta

TYPES = {
    "BOOL": (1, None), "BYTE": (1, ">B"), "CHAR": (1, None), "SINT": (1, ">b"),
    "USINT": (1, ">B"), "WORD": (2, ">H"), "UINT": (2, ">H"), "INT": (2, ">h"),
    "DWORD": (4, ">I"), "UDINT": (4, ">I"), "DINT": (4, ">i"), "REAL": (4, ">f"),
    "LREAL": (8, ">d"), "TIME": (4, ">i"), "DATE": (2, ">H"), "TOD": (4, ">I"),
    "DATE_AND_TIME": (8, None),
}

class AddressError(ValueError):
    pass

_BIT = re.compile(r"^([IQ])(\d+)\.([0-7])$", re.I)
_DB = re.compile(r"^DB(\d+)\.DB([XBWD])(\d+)(?:\.([0-7]))?$", re.I)

def parse_bit(addr: str):
    """'I0.0' -> ('I', byte, bit)"""
    m = _BIT.match(addr.strip())
    if not m:
        raise AddressError(f"Geçersiz bit adresi: '{addr}' (örnek: I0.0, Q12.7)")
    return m.group(1).upper(), int(m.group(2)), int(m.group(3))

def parse_db(addr: str):
    """'DB10.DBD4' -> (10, 'D', 4, None)"""
    m = _DB.match(addr.strip())
    if not m:
        raise AddressError(f"Geçersiz DB adresi: '{addr}' (örnek: DB10.DBX0.0, DB10.DBW2, DB10.DBD4)")
    kind = m.group(2).upper()
    if kind == "X" and m.group(4) is None:
        raise AddressError("DBX adresi bit numarası ister (örnek: DB10.DBX0.0)")
    return int(m.group(1)), kind, int(m.group(3)), (int(m.group(4)) if m.group(4) else None)

def type_size(t: str) -> int:
    t = t.upper()
    if t not in TYPES:
        raise AddressError(f"Desteklenmeyen veri tipi: {t}")
    return TYPES[t][0]

def _bcd(b): return (b >> 4) * 10 + (b & 0x0F)

def decode(t: str, raw: bytes, bit: int = 0):
    t = t.upper()
    size = type_size(t)
    if len(raw) < size:
        raise AddressError(f"{t} için {size} bayt gerekli, {len(raw)} geldi")
    raw = bytes(raw[:size])
    if t == "BOOL":
        return bool((raw[0] >> bit) & 1)
    if t == "CHAR":
        return chr(raw[0])
    if t == "DATE":
        return (datetime(1990, 1, 1) + timedelta(days=struct.unpack(">H", raw)[0])).strftime("%Y-%m-%d")
    if t == "TOD":
        return str(timedelta(milliseconds=struct.unpack(">I", raw)[0]))
    if t == "TIME":
        return f"{struct.unpack('>i', raw)[0]} ms"
    if t == "DATE_AND_TIME":
        y = _bcd(raw[0]); y += 2000 if y < 90 else 1900
        ms = _bcd(raw[6]) * 10 + (raw[7] >> 4)
        return f"{y:04d}-{_bcd(raw[1]):02d}-{_bcd(raw[2]):02d} {_bcd(raw[3]):02d}:{_bcd(raw[4]):02d}:{_bcd(raw[5]):02d}.{ms:03d}"
    return struct.unpack(TYPES[t][1], raw)[0]

def scale(raw_val, raw_min, raw_max, eng_min, eng_max):
    """Kullanıcı tanımlı doğrusal ölçekleme (varsayılan ölçek UYDURULMAZ)."""
    if raw_max == raw_min:
        raise AddressError("Ölçek aralığı sıfır olamaz")
    return eng_min + (raw_val - raw_min) * (eng_max - eng_min) / (raw_max - raw_min)

def check_overlap(defs, db_size=None):
    """defs: [(start_byte, type, count)] -> uyarı listesi"""
    warns, spans = [], []
    for i, (start, t, cnt) in enumerate(defs):
        end = start + type_size(t) * cnt - 1
        if db_size is not None and end >= db_size:
            warns.append(f"Tanım #{i+1} DB sınırını aşıyor ({end} >= {db_size})")
        for j, (s2, e2) in enumerate(spans):
            if start <= e2 and end >= s2:
                warns.append(f"Tanım #{i+1} ile #{j+1} çakışıyor")
        spans.append((start, end))
    return warns

def db_addr(db: int, t: str, byte: int, bit: int = 0) -> str:
    """Tip ve ofsetten DB adres metni üretir (örn. DB10.DBD4)."""
    t = t.upper()
    if t == "BOOL":
        return f"DB{db}.DBX{byte}.{bit}"
    return f"DB{db}.DB{ {1: 'B', 2: 'W', 4: 'D', 8: 'D'}[type_size(t)] }{byte}"

def probe_max(read_fn, hi: int) -> int:
    """read_fn(size) başarısızsa hata fırlatır. [1..hi] içinde okunabilen EN BÜYÜK bayt sayısını bulur.
    Başlangıç baytı bile okunamıyorsa 0 döner (DB yok / bağlantı kopuk -> adet düşürülmez)."""
    if hi < 1:
        return 0
    try:
        read_fn(1)
    except Exception:
        return 0
    lo = 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        try:
            read_fn(mid); lo = mid
        except Exception:
            hi = mid - 1
    return lo
