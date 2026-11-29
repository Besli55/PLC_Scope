import time
from PySide6.QtCore import QThread, Signal

class Poller(QThread):
    """Tek iş parçacığında sıralı okuma (kuyruk mantığı). Yalnızca OKUMA fonksiyonu alır."""
    result = Signal(object, float)   # veri, gecikme ms
    error = Signal(str)

    def __init__(self, read_fn, period_ms):
        super().__init__()
        self.read_fn, self.period, self._run = read_fn, period_ms, True

    def run(self):
        while self._run:
            t0 = time.perf_counter()
            try:
                data = self.read_fn()
                self.result.emit(data, (time.perf_counter() - t0) * 1000)
            except Exception as e:
                self.error.emit(str(e))
            left = self.period - (time.perf_counter() - t0) * 1000
            while self._run and left > 0:
                self.msleep(int(min(50, left))); left -= 50

    def stop(self):
        self._run = False
        self.wait(3000)

class OneShot(QThread):
    """Bir fonksiyonu arka planda TEK SEFER çalıştırır."""
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__(); self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as e:
            self.failed.emit(str(e))
