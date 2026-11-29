import time
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QSpinBox, QComboBox, QTableWidget, QTableWidgetItem, QGroupBox, QFormLayout, QHeaderView,
    QAbstractItemView, QMessageBox)
import addressing as A
from plc_driver import PlcReadError
from poller import Poller
from theme import C
from tagstore import STORE
from addressing import db_addr, probe_max

PERIODS = [("100 ms (dikkat: PLC yükü)", 100), ("250 ms", 250), ("500 ms", 500),
           ("1 saniye (önerilen)", 1000), ("2 saniye", 2000), ("5 saniye", 5000), ("10 saniye", 10000)]

def title(text, hint=""):
    w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(0, 0, 0, 6)
    t = QLabel(text); t.setObjectName("title"); l.addWidget(t)
    if hint:
        h = QLabel(hint); h.setObjectName("hint"); h.setWordWrap(True); l.addWidget(h)
    return w

def make_table(headers):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers)
    t.setAlternatingRowColors(True); t.setSortingEnabled(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    if headers and headers[0] == "Seç":
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed); t.setColumnWidth(0, 54)
    return t

def check_item():
    it = QTableWidgetItem(); it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
    it.setCheckState(Qt.Unchecked); it.setTextAlignment(Qt.AlignCenter); return it

def ensure_checks(tbl):
    for r in range(tbl.rowCount()):
        if tbl.item(r, 0) is None:
            tbl.setItem(r, 0, check_item())

def pair(label, widget):
    """Etiket + alan yan yana, aralarında dar boşluk."""
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
    h.addWidget(QLabel(label)); h.addWidget(widget); return w

class ConnectionPage(QWidget):
    connected = Signal(); disconnected = Signal()
    def __init__(self, drv, log):
        super().__init__(); self.setObjectName("page"); self.drv, self.log = drv, log
        lay = QVBoxLayout(self); lay.setContentsMargins(20, 16, 20, 16)
        lay.addWidget(title("PLC Bağlantıları",
            "S7 Ethernet (ISO-on-TCP, port 102). PROFINET bir ağ altyapısıdır, S7 protokolü ile aynı şey değildir. "
            "PROFIBUS Ethernet üzerinden okunamaz; uyumlu arayüz/gateway donanımı gerekir."))
        box = QGroupBox("Bağlantı Profili"); f = QFormLayout(box); f.setSpacing(10)
        self.ip = QLineEdit("192.168.1.10"); self.ip.setPlaceholderText("örnek: 192.168.1.10")
        self.port = QSpinBox(); self.port.setRange(1, 65535); self.port.setValue(102)
        self.rack = QSpinBox(); self.rack.setRange(0, 7); self.rack.setValue(0)
        self.slot = QSpinBox(); self.slot.setRange(0, 31); self.slot.setValue(1)
        self.model = QComboBox(); self.model.addItems(["S7-1200", "S7-1500", "S7-300", "S7-400"])
        self.model.currentTextChanged.connect(self._model_defaults)
        self.note = QLabel(); self.note.setObjectName("hint"); self.note.setWordWrap(True)
        f.addRow("PLC IP adresi", self.ip); f.addRow("TCP portu", self.port)
        f.addRow("PLC ailesi", self.model); f.addRow("Rack", self.rack); f.addRow("Slot", self.slot)
        f.addRow("", self.note); lay.addWidget(box)
        row = QHBoxLayout()
        self.btn_conn = QPushButton("Bağlan"); self.btn_conn.setObjectName("primary")
        self.btn_disc = QPushButton("Bağlantıyı Kes"); self.btn_disc.setEnabled(False)
        self.btn_test = QPushButton("Bağlantıyı Test Et")
        for b in (self.btn_conn, self.btn_disc, self.btn_test): row.addWidget(b)
        row.addStretch(); lay.addLayout(row)
        self.info = QGroupBox("PLC Kimliği ve Durum"); self.info_l = QFormLayout(self.info); lay.addWidget(self.info)
        lay.addStretch()
        self.btn_conn.clicked.connect(self.do_connect); self.btn_disc.clicked.connect(self.do_disconnect)
        self.btn_test.clicked.connect(self.do_test); self._model_defaults("S7-1200")

    def _model_defaults(self, m):
        if m in ("S7-1200", "S7-1500"):
            self.rack.setValue(0); self.slot.setValue(1)
            self.note.setText("S7-1200/1500: Rack 0 / Slot 1. TIA Portal'da 'PUT/GET erişimine izin ver' açık olmalı ve "
                              "okunacak DB'lerde 'Optimize block access' KAPALI olmalıdır.")
        else:
            self.slot.setValue(2)
            self.note.setText("S7-300: Rack 0 / Slot 2. S7-400: slot CPU'nun takılı olduğu yuva numarasıdır.")

    def _set_info(self, d):
        while self.info_l.rowCount(): self.info_l.removeRow(0)
        for k, v in d.items(): self.info_l.addRow(k, QLabel(str(v)))

    def do_test(self):
        try:
            self.drv.connect(self.ip.text().strip(), self.port.value(), self.rack.value(), self.slot.value())
            ms = self.drv.last_latency_ms; self.drv.disconnect()
            self.log("OK", f"Test başarılı: {self.ip.text()} ({ms:.0f} ms)")
            QMessageBox.information(self, "Test", f"Bağlantı başarılı ({ms:.0f} ms).")
        except Exception as e:
            self.log("ERR", str(e)); QMessageBox.warning(self, "Test başarısız", str(e))

    def do_connect(self):
        try:
            self.drv.connect(self.ip.text().strip(), self.port.value(), self.rack.value(), self.slot.value())
        except Exception as e:
            self.log("ERR", str(e)); QMessageBox.warning(self, "Bağlantı hatası", str(e)); return
        info = self.drv.cpu_info()
        info["Gecikme"] = f"{self.drv.last_latency_ms:.0f} ms"; self._set_info(info)
        self.btn_conn.setEnabled(False); self.btn_disc.setEnabled(True)
        self.log("OK", f"Bağlandı: {self.ip.text()}:{self.port.value()} R{self.rack.value()}/S{self.slot.value()}")
        self.connected.emit()

    def do_disconnect(self):
        self.drv.disconnect(); self.btn_conn.setEnabled(True); self.btn_disc.setEnabled(False)
        self.log("WARN", "Bağlantı kesildi"); self.disconnected.emit()

class ReadPage(QWidget):
    """Ortak okuma sayfası şablonu. YALNIZCA OKUMA — yazma kontrolü yok."""
    def __init__(self, drv, log, name, hint):
        super().__init__(); self.setObjectName("page"); self.drv, self.log, self.name = drv, log, name
        self.poller = None
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(20, 16, 20, 16)
        head = QHBoxLayout(); head.addWidget(title(name, hint), 1)
        b = QLabel("● SALT OKUMA"); b.setObjectName("badge_ro"); head.addWidget(b, 0, Qt.AlignTop); self.lay.addLayout(head)
        self.ctrl = QHBoxLayout(); self.lay.addLayout(self.ctrl)
        self.period = QComboBox()
        for t, v in PERIODS: self.period.addItem(t, v)
        self.period.setCurrentIndex(3); self.period.currentIndexChanged.connect(self._warn)
        self.btn = QPushButton("▶  Okumayı Başlat"); self.btn.setObjectName("primary"); self.btn.clicked.connect(self.toggle)
        self.save_btn = QPushButton("☑  Seçilenleri Kaydet"); self.save_btn.clicked.connect(self.save_selected)
        self.all_btn = QPushButton("Tümünü Seç / Kaldır"); self.all_btn.clicked.connect(self.toggle_all)
        self.stats = QLabel("—"); self.stats.setObjectName("hint")
        self.ok = self.fail = 0

    def _warn(self):
        if self.period.currentData() <= 100:
            QMessageBox.warning(self, "Hızlı okuma", "100 ms gibi kısa periyotlar PLC haberleşme yükünü ve ağ trafiğini "
                                "artırır. Bilinçli seçtiğinizden emin olun.")

    # --- tag seçimi ---
    def tag_type(self, r):
        return "BOOL"

    def toggle_all(self):
        rows = [r for r in range(self.tbl.rowCount()) if not self.tbl.isRowHidden(r) and self.tbl.item(r, 0)]
        if not rows: return
        new = Qt.Unchecked if all(self.tbl.item(r, 0).checkState() == Qt.Checked for r in rows) else Qt.Checked
        for r in rows: self.tbl.item(r, 0).setCheckState(new)

    def selected_tags(self):
        out = []
        for r in range(self.tbl.rowCount()):
            it = self.tbl.item(r, 0)
            if it is not None and it.checkState() == Qt.Checked and self.tbl.item(r, 1):
                out.append({"address": self.tbl.item(r, 1).text(), "type": self.tag_type(r), "source": self.name})
        return out

    def save_selected(self):
        tags = self.selected_tags()
        if not tags:
            QMessageBox.information(self, "Seçim yok", "Önce tablodaki 'Seç' kutularından adres işaretleyin."); return
        added, dup = STORE.add(tags)
        self.log("OK", f"{added} adres 'Tag Seçimi' listesine eklendi" + (f" ({dup} tanesi zaten listedeydi)" if dup else ""))
        QMessageBox.information(self, "Kaydedildi", f"{added} adres Tag Seçimi sayfasına eklendi." + (f"\n{dup} adres zaten vardı." if dup else ""))

    def toggle(self):
        if self.poller:
            self.stop(); return
        if not self.drv.connected:
            QMessageBox.information(self, "Bağlantı yok", "Önce 'PLC Bağlantıları' sayfasından bağlanın."); return
        try: fn = self.make_reader()
        except Exception as e:
            QMessageBox.warning(self, "Geçersiz giriş", str(e)); return
        self.poller = Poller(fn, self.period.currentData())
        self.poller.result.connect(self._res); self.poller.error.connect(self._err); self.poller.start()
        self.btn.setText("■  Durdur"); self.btn.setObjectName("danger"); self.btn.setStyleSheet("")
        self.btn.style().unpolish(self.btn); self.btn.style().polish(self.btn)

    def stop(self):
        if self.poller: self.poller.stop(); self.poller = None
        self.btn.setText("▶  Okumayı Başlat"); self.btn.setObjectName("primary")
        self.btn.style().unpolish(self.btn); self.btn.style().polish(self.btn)

    def _res(self, data, ms):
        self.ok += 1; self.fill(data, time.strftime("%H:%M:%S"))
        self.stats.setText(f"Başarılı: {self.ok}   Hata: {self.fail}   Gecikme: {ms:.0f} ms")

    def _err(self, msg):
        self.fail += 1; self.log("ERR", msg)
        self.stats.setText(f"Başarılı: {self.ok}   Hata: {self.fail}")

def _cell(text, color=None, align=Qt.AlignCenter):
    it = QTableWidgetItem(str(text)); it.setTextAlignment(align)
    if color: it.setForeground(QColor(color))
    return it

class BitPage(ReadPage):
    def __init__(self, drv, log, area):
        self.area = area
        name = "Dijital Girişler (I)" if area == "I" else "Dijital Çıkışlar (Q)"
        super().__init__(drv, log, name, f"Bit aralığı girin. Örnek: {area}0.0 → {area}120.7. "
                         "Bu ekrandan PLC'ye yazılamaz.")
        self.a = QLineEdit(f"{area}0.0"); self.b = QLineEdit(f"{area}7.7"); self.filt = QLineEdit()
        self.filt.setPlaceholderText("Filtre: AKTİF / PASİF / adres…"); self.filt.textChanged.connect(self.refilter)
        for lbl, w in (("Başlangıç", self.a), ("Bitiş", self.b)):
            self.ctrl.addWidget(QLabel(lbl)); self.ctrl.addWidget(w)
        self.ctrl.addWidget(QLabel("Periyot")); self.ctrl.addWidget(self.period)
        self.ctrl.addWidget(self.filt, 1); self.ctrl.addWidget(self.btn)
        r2 = QHBoxLayout(); r2.addStretch(); r2.addWidget(self.all_btn); r2.addWidget(self.save_btn); self.lay.addLayout(r2)
        self.lay.addWidget(self.stats)
        self.tbl = make_table(["Seç", "Adres", "Değer", "Durum", "Son güncelleme", "Okuma"]); self.lay.addWidget(self.tbl, 1)

    def make_reader(self):
        a1, b1, bit1 = A.parse_bit(self.a.text()); a2, b2, bit2 = A.parse_bit(self.b.text())
        if a1 != self.area or a2 != self.area: raise A.AddressError(f"Adresler {self.area} ile başlamalı")
        if (b2, bit2) < (b1, bit1): raise A.AddressError("Bitiş, başlangıçtan küçük olamaz")
        self.b1, self.bit1, self.b2, self.bit2 = b1, bit1, b2, bit2
        self.addrs = [(by, bi) for by in range(b1, b2 + 1) for bi in range(8)
                      if (by, bi) >= (b1, bit1) and (by, bi) <= (b2, bit2)]
        self.tbl.setRowCount(0); self.tbl.setRowCount(len(self.addrs)); ensure_checks(self.tbl)
        return lambda: self.drv.read_area(self.area, b1, b2 - b1 + 1)

    def fill(self, data, ts):
        for r, (by, bi) in enumerate(self.addrs):
            v = (data[by - self.b1] >> bi) & 1
            for c, it in enumerate((_cell(f"{self.area}{by}.{bi}"), _cell(v, C['ok'] if v else C['dim']),
                    _cell("AKTİF" if v else "PASİF", C['ok'] if v else C['dim']), _cell(ts), _cell("OK", C['ok']))):
                self.tbl.setItem(r, c + 1, it)
        self.refilter()

    def refilter(self):
        q = self.filt.text().lower()
        for r in range(self.tbl.rowCount()):
            txt = " ".join(self.tbl.item(r, c).text().lower() for c in (1, 3) if self.tbl.item(r, c))
            self.tbl.setRowHidden(r, bool(q) and q not in txt)

class DbPage(ReadPage):
    def __init__(self, drv, log):
        super().__init__(drv, log, "DB İzleme", "Örnekler: DB10.DBX0.0 (BOOL) · DB10.DBB1 (BYTE) · DB10.DBW2 (WORD/INT) · "
                         "DB10.DBD4 (DWORD/DINT/REAL). Adet DB'yi aşarsa veya okuma hatası verirse adet, okunabilen "
                         "değere otomatik düşürülür.")
        self.db = QSpinBox(); self.db.setRange(1, 65535); self.db.setValue(10)
        self.start = QSpinBox(); self.start.setRange(0, 65535)
        self.type = QComboBox(); self.type.addItems(list(A.TYPES)); self.type.setCurrentText("REAL")
        self.count = QSpinBox(); self.count.setRange(1, 200); self.count.setValue(10)
        self.ctrl.setSpacing(18); self.ctrl.addStretch(1)               # kontroller sağa dayalı
        for lbl, w in (("DB", self.db), ("Başl. byte", self.start), ("Tip", self.type), ("Adet", self.count),
                       ("Periyot", self.period)):
            self.ctrl.addWidget(pair(lbl, w))
        self.ctrl.addWidget(self.btn)
        r2 = QHBoxLayout(); r2.addStretch(); r2.addWidget(self.all_btn); r2.addWidget(self.save_btn); self.lay.addLayout(r2)
        self.lay.addWidget(self.stats)
        self.tbl = make_table(["Seç", "Adres", "Tip", "Ham (HEX)", "Değer", "Son güncelleme"]); self.lay.addWidget(self.tbl, 1)

    def tag_type(self, r):
        return self.t

    def _build_items(self, n):
        sz, s0 = A.type_size(self.t), self.start.value()
        return [(s0 + i // 8, i % 8) if self.t == "BOOL" else (s0 + i * sz, 0) for i in range(n)]

    def make_reader(self):
        t = self.type.currentText(); sz = A.type_size(t); n = self.count.value()
        self.t, self.sz, self.first, self.dbn = t, sz, self.start.value(), self.db.value()
        self.items = self._build_items(n)
        self.tbl.setRowCount(0); self.tbl.setRowCount(n); ensure_checks(self.tbl)
        nb = (lambda k: (k + 7) // 8) if t == "BOOL" else (lambda k: k * sz)
        st = {"n": n}; drv, db, first = self.drv, self.dbn, self.first

        def rd():
            want = st["n"]
            try:
                return drv.read_db(db, first, nb(want)), want
            except PlcReadError as e:
                ok = probe_max(lambda size: drv.read_db(db, first, size), nb(want) - 1)   # okunabilen en büyük bayt
                new_n = ok * 8 if t == "BOOL" else ok // sz
                new_n = min(new_n, want - 1)
                if new_n < 1:
                    raise e               # DB yok / bağlantı kopuk: adet düşürülmez
                st["n"] = new_n
                return drv.read_db(db, first, nb(new_n)), new_n
        return rd

    def fill(self, res, ts):
        data, cnt = res
        if cnt != len(self.items):
            old = len(self.items); self.items = self.items[:cnt]; self.tbl.setRowCount(cnt)
            self.count.setValue(cnt)
            self.log("WARN", f"DB{self.dbn}: adet {old} → {cnt} olarak düşürüldü (PLC bu aralığın ötesini okutmuyor).")
        t, db, sz = self.t, self.dbn, self.sz
        for r, (by, bit) in enumerate(self.items):
            raw = data[by - self.first: by - self.first + sz]
            val = A.decode(t, raw, bit)
            if t == "REAL": val = f"{val:.4g}"
            for c, it in enumerate((_cell(db_addr(db, t, by, bit)), _cell(t), _cell(raw.hex(" ").upper()),
                                    _cell(val, C['accent']), _cell(ts))):
                self.tbl.setItem(r, c + 1, it)

class PlaceholderPage(QWidget):
    def __init__(self, name, stage):
        super().__init__(); self.setObjectName("page"); l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        l.addWidget(title(name, f"Bu modül geliştirme planında {stage}. aşamada eklenecek; henüz uygulanmadı."))
        l.addStretch()
