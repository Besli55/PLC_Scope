"""
SALT-OKUMA PLC sürücüsü (Snap7 / S7 ISO-on-TCP).
Bu modül bilerek yazma API'si (write_area, db_write, ...) İÇERMEZ ve çağırmaz.
Yazma ileride ayrı 'write_service' modülünde, ayrı bağlantı nesnesiyle yapılacaktır.
"""
import threading, time
import snap7

try:
    from snap7.type import Areas          # python-snap7 2.x
except Exception:
    from snap7.types import Areas         # python-snap7 1.x

AREAS = {"I": Areas.PE, "Q": Areas.PA, "M": Areas.MK}
CHUNK = 160

class PlcReadError(Exception):
    pass

class S7ReadOnlyDriver:
    def __init__(self):
        self._c = snap7.client.Client()
        self._lock = threading.Lock()   # aynı bağlantıda paralel sorgu YOK
        self.ip = self.rack = self.slot = self.port = None
        self.bytes_read = 0
        self.last_ok = None
        self.last_latency_ms = None

    @property
    def connected(self) -> bool:
        try:
            return bool(self._c.get_connected())
        except Exception:
            return False

    def connect(self, ip, port=102, rack=0, slot=1):
        with self._lock:
            try:
                if self.connected:
                    self._c.disconnect()
                t0 = time.perf_counter()
                self._c.connect(ip, rack, slot, port)
                self.last_latency_ms = (time.perf_counter() - t0) * 1000
                self.ip, self.port, self.rack, self.slot = ip, port, rack, slot
            except Exception as e:
                raise PlcReadError(f"Bağlantı kurulamadı ({ip}:{port} R{rack}/S{slot}): {e}")

    def disconnect(self):
        with self._lock:
            try:
                self._c.disconnect()
            except Exception:
                pass

    def cpu_info(self) -> dict:
        with self._lock:
            try:
                i = self._c.get_cpu_info()
                dec = lambda b: bytes(b).split(b"\x00")[0].decode("ascii", "ignore")
                return {"Model": dec(i.ModuleTypeName), "Seri No": dec(i.SerialNumber),
                        "Modül": dec(i.ModuleName), "Üretici": dec(i.Copyright),
                        "AS Adı": dec(i.ASName)}
            except Exception as e:
                return {"Hata": f"CPU kimliği okunamadı: {e}"}

    def _timed(self, fn, *a):
        t0 = time.perf_counter()
        try:
            data = fn(*a)
        except Exception as e:
            raise PlcReadError(str(e))
        self.last_latency_ms = (time.perf_counter() - t0) * 1000
        self.last_ok = time.time()
        self.bytes_read += len(data)
        return bytes(data)

    def read_area(self, area: str, start: int, size: int) -> bytes:
        out = b""
        with self._lock:
            for off in range(0, size, CHUNK):
                n = min(CHUNK, size - off)
                out += self._timed(self._c.read_area, AREAS[area], 0, start + off, n)
        return out

    def read_db(self, db: int, start: int, size: int) -> bytes:
        out = b""
        with self._lock:
            for off in range(0, size, CHUNK):
                n = min(CHUNK, size - off)
                try:
                    out += self._timed(self._c.db_read, db, start + off, n)
                except PlcReadError as e:
                    raise PlcReadError(
                        f"DB{db} okunamadı: {e}. Optimize edilmiş DB veya kapalı 'PUT/GET' "
                        f"izni olabilir; koruma aşılmaya çalışılmaz.")
        return out
