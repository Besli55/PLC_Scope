import csv, json, os, re, time
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QSpinBox,
    QComboBox, QGroupBox, QFormLayout, QCheckBox, QMessageBox, QSplitter, QPlainTextEdit, QFileDialog,
    QTableWidget, QTableWidgetItem)
import addressing as A
import write_service as W
from s7parser import hexdump
from pages import ReadPage, make_table, title, _cell, ensure_checks
from theme import C

def _row(parent_layout):
    r = QHBoxLayout(); parent_layout.addLayout(r); return r

class AnalogPage(ReadPage):
    def __init__(self, drv, log, kind):
        self.kind, self.pre, self.area = kind, ("PIW" if kind == "AI" else "PQW"), ("I" if kind == "AI" else "Q")
        super().__init__(drv, log, "Analog Girişler (AI/PIW)" if kind == "AI" else "Analog Çıkışlar (AQ/PQW)",
            f"Örnek: {self.pre}256, {self.pre}258. Değerler SÜREÇ GÖRÜNTÜSÜ alanından okunur (modül adresi süreç görüntüsünde "
            "olmalı). Ölçek kullanıcı tarafından tanımlanmadıkça uygulanmaz. Bu ekrandan yazılamaz.")
        self.start = QLineEdit(f"{self.pre}256"); self.count = QSpinBox(); self.count.setRange(1, 64); self.count.setValue(4)
        self.type = QComboBox(); self.type.addItems(["INT", "UINT", "WORD", "DINT", "REAL"])
        for l, w in (("Adres", self.start), ("Adet", self.count), ("Tip", self.type), ("Periyot", self.period)):
            self.ctrl.addWidget(QLabel(l)); self.ctrl.addWidget(w)
        self.ctrl.addWidget(self.btn)
        r2 = QHBoxLayout(); self.lay.addLayout(r2)
        self.chk = QCheckBox("Ölçek uygula"); self.f = [QLineEdit() for _ in range(4)]; self.unit = QLineEdit()
        for ph, w in zip(("ham min", "ham max", "müh. min", "müh. max"), self.f): w.setPlaceholderText(ph); w.setMaximumWidth(90)
        self.unit.setPlaceholderText("birim (bar, °C…)"); self.unit.setMaximumWidth(120)
        r2.addWidget(self.chk); [r2.addWidget(w) for w in self.f]; r2.addWidget(self.unit)
        r2.addWidget(QLabel("örn: 0…27648 = 0…10 bar")); r2.addStretch(); r2.addWidget(self.all_btn); r2.addWidget(self.save_btn)
        self.lay.addWidget(self.stats)
        self.tbl = make_table(["Seç", "Adres", "Tip", "Ham (HEX)", "Ham değer", "Ölçekli değer", "Birim", "Son güncelleme"])
        self.lay.addWidget(self.tbl, 1)

    def tag_type(self, r):
        return self.t

    def make_reader(self):
        m = re.match(rf"^{self.pre}(\d+)$", self.start.text().strip(), re.I)
        if not m: raise A.AddressError(f"Geçersiz adres (örnek: {self.pre}256)")
        self.first, self.t = int(m.group(1)), self.type.currentText()
        self.sz = A.type_size(self.t); n = self.count.value(); self.tbl.setRowCount(0); self.tbl.setRowCount(n); ensure_checks(self.tbl)
        self.sc = None
        if self.chk.isChecked():
            try: self.sc = [float(x.text().replace(",", ".")) for x in self.f]
            except ValueError: raise A.AddressError("Ölçek alanlarını sayısal doldurun")
            A.scale(0, *self.sc)
        first, total = self.first, n * self.sz
        return lambda: self.drv.read_area(self.area, first, total)

    def fill(self, data, ts):
        for i in range(self.count.value()):
            raw = data[i * self.sz:(i + 1) * self.sz]; v = A.decode(self.t, raw)
            eng = f"{A.scale(v, *self.sc):.3f}" if self.sc else "—"
            vals = (f"{self.pre}{self.first + i * self.sz}", self.t, raw.hex(" ").upper(),
                    f"{v:.4g}" if isinstance(v, float) else v, eng, self.unit.text() if self.sc else "—", ts)
            for c, x in enumerate(vals): self.tbl.setItem(i, c + 1, _cell(x, C["accent"] if c == 4 else None))

class WritePage(QWidget):
    def __init__(self, conn_page, log):
        super().__init__(); self.setObjectName("page"); self.cp, self.log, self.svc = conn_page, log, W.S7WriteService()
        l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        hl = QHBoxLayout(); hl.addWidget(title("Manuel Yazma (Tek Seferlik)",
            "Okuma ekranlarından tamamen ayrıdır. Her 'Gönder' EN FAZLA bir yazma isteği üretir; otomatik tekrar, döngü ve "
            "arka plan yeniden deneme YOKTUR."), 1)
        b = QLabel("▲ YAZMA MODU"); b.setStyleSheet(f"background:rgba(240,80,110,.15);color:{C['err']};border:1px solid {C['err']};"
                                                   "border-radius:10px;padding:3px 12px;font-weight:700;"); hl.addWidget(b, 0, Qt.AlignTop); l.addLayout(hl)
        self.enable = QCheckBox("Yazma iznini etkinleştir (her işlemden sonra otomatik kapanır)")
        self.enable.setStyleSheet(f"color:{C['warn']}; font-weight:600;"); l.addWidget(self.enable)
        box = QGroupBox("Yazılacak Değer"); f = QFormLayout(box)
        self.addr = QLineEdit("DB10.DBX0.0"); self.type = QComboBox(); self.type.addItems(W.WRITABLE); self.val = QLineEdit("TRUE")
        ex = QLabel("Örnekler:  DB10.DBX0.0 / BOOL / TRUE      DB10.DBD4 / REAL / 25.50      DB10.DBW2 / INT / -120"); ex.setObjectName("hint")
        f.addRow("Adres", self.addr); f.addRow("Veri tipi", self.type); f.addRow("Değer", self.val); f.addRow("", ex); l.addWidget(box)
        r = QHBoxLayout(); self.send = QPushButton("Gönder"); self.send.setObjectName("danger"); self.rb = QPushButton("Tek seferlik geri oku")
        r.addWidget(self.send); r.addWidget(self.rb); r.addStretch(); l.addLayout(r)
        self.res = QLabel("—"); self.res.setWordWrap(True); l.addWidget(self.res); l.addStretch()
        self.send.clicked.connect(self.do_send); self.rb.clicked.connect(self.do_rb)

    def _conn(self):
        c = self.cp; return (c.ip.text().strip(), c.port.value(), c.rack.value(), c.slot.value())

    def do_send(self):
        if not self.enable.isChecked():
            QMessageBox.information(self, "Kapalı", "Yazma izni kapalı. Önce kutuyu işaretleyin."); return
        t, a, v = self.type.currentText(), self.addr.text().strip(), self.val.text().strip()
        try: W.validate(a, t, v)
        except Exception as e: QMessageBox.warning(self, "Doğrulama hatası", str(e)); return
        c = self._conn()
        if QMessageBox.warning(self, "YAZMA ONAYI", f"PLC: {c[0]}:{c[1]} (R{c[2]}/S{c[3]})\nAdres: {a}\nTip: {t}\nDeğer: {v}\n\n"
                "Kritik çıkış veya proses değişkenine yazmak makine/personel için tehlikeli olabilir.\n"
                "Yalnızca BİR yazma isteği gönderilecek. Onaylıyor musunuz?",
                QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Yes: return
        self.send.setEnabled(False)
        st, msg = self.svc.write_once(c, a, t, v); self.send.setEnabled(True); self.enable.setChecked(False)
        self.res.setText(f"{st}: {msg}"); self.res.setStyleSheet(f"color:{C['ok'] if st == 'BAŞARILI' else C['err']};")
        self.log("OK" if st == "BAŞARILI" else "ERR", f"YAZMA {a}={v} → {st}")

    def do_rb(self):
        a, t = self.addr.text().strip(), self.type.currentText()
        if QMessageBox.question(self, "Geri okuma", f"{a} adresi bir kez okunacak. Onaylıyor musunuz?") != QMessageBox.Yes: return
        try: self.res.setText(f"Geri okunan değer: {self.svc.read_back(self._conn(), a, t)}")
        except Exception as e: self.res.setText(f"Geri okuma hatası: {e}")

class PacketPage(QWidget):
    def __init__(self, log):
        super().__init__(); self.setObjectName("page"); self.log = log; self.th = None
        self.pending, self.seen, self.pk = {}, {}, []
        l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        l.addWidget(title("Paket Analizi (Pasif)", "Yalnızca dinler; paket göndermez. Switch'li ağda PLC-HMI trafiğini görmek için "
            "yönetilebilir switch'te SPAN/port mirroring veya fiziksel TAP gerekir. Npcap kurulu olmalı ve program yönetici olarak "
            "çalışmalıdır. S7comm+ şifreliyse içerik çözülmez. PROFIBUS Ethernet'ten izlenemez."))
        r = QHBoxLayout(); self.iface = QComboBox(); self.iface.setMinimumWidth(320)
        self.rf = QPushButton("Arayüzleri Yenile"); self.go = QPushButton("▶  Dinlemeyi Başlat"); self.go.setObjectName("primary")
        self.flt = QLineEdit(); self.flt.setPlaceholderText("Filtre: IP, port, protokol, DB5, 'Çözümlenemedi'…")
        for w in (self.iface, self.rf, self.go): r.addWidget(w)
        r.addWidget(self.flt, 1); l.addLayout(r)
        sp = QSplitter(Qt.Vertical); l.addWidget(sp, 1)
        self.tbl = make_table(["No", "Zaman", "Kaynak", "Hedef", "Protokol", "Uzunluk", "İşlem", "Durum", "Bilgi"])
        self.tbl.setSelectionBehavior(QTableWidget.SelectRows); sp.addWidget(self.tbl)
        bot = QSplitter(Qt.Horizontal); sp.addWidget(bot)
        self.det = QPlainTextEdit(); self.det.setReadOnly(True); bot.addWidget(self.det)
        dw = QWidget(); dl = QVBoxLayout(dw); dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(QLabel("Tespit edilen DB okumaları (PLC ← HMI)"))
        self.dt = make_table(["PLC", "HMI", "DB", "Başl.", "Uzun.", "Adet", "Son görülme"]); dl.addWidget(self.dt)
        self.interp = QLabel("Satır seçin"); self.interp.setObjectName("hint"); self.interp.setWordWrap(True); dl.addWidget(self.interp)
        bot.addWidget(dw); sp.setSizes([380, 260])
        self.rf.clicked.connect(self.refresh); self.go.clicked.connect(self.toggle); self.flt.textChanged.connect(self.refilter)
        self.tbl.itemSelectionChanged.connect(self.show_detail); self.dt.itemSelectionChanged.connect(self.show_interp)
        self.refresh()

    def refresh(self):
        self.iface.clear()
        try:
            from capture import list_interfaces
            for n, v in list_interfaces(): self.iface.addItem(n, v)
        except Exception as e:
            self.log("ERR", f"Arayüz listesi alınamadı (Npcap kurulu mu?): {e}")

    def toggle(self):
        if self.th:
            self.th.stop(); self.th = None; self.go.setText("▶  Dinlemeyi Başlat"); self.log("INFO", "Yakalama durdu"); return
        if self.iface.count() == 0:
            QMessageBox.warning(self, "Arayüz yok", "Ağ arayüzü bulunamadı. Npcap kurulu mu?"); return
        from capture import CaptureThread
        self.th = CaptureThread(self.iface.currentData()); self.th.packet.connect(self.on_packet)
        self.th.failed.connect(lambda m: (self.log("ERR", m), self.toggle() if self.th else None)); self.th.start()
        self.go.setText("■  Durdur"); self.log("OK", f"Pasif yakalama başladı: {self.iface.currentText()}")

    def stop(self):
        if self.th: self.th.stop(); self.th = None

    def on_packet(self, d):
        if len(self.pk) > 20000: return
        self.pk.append(d); r = self.tbl.rowCount(); self.tbl.insertRow(r)
        col = {"S7comm": C["accent"], "S7comm-plus": C["warn"], "PROFINET DCP": C["ok"]}.get(d["proto"])
        vals = (d["no"], time.strftime("%H:%M:%S", time.localtime(d["ts"])) + f".{int(d['ts'] % 1 * 1000):03d}", d["src"], d["dst"],
                d["proto"], d["len"], d["func"], d["status"], d["info"])
        for c, x in enumerate(vals): self.tbl.setItem(r, c, _cell(x, col, Qt.AlignLeft | Qt.AlignVCenter))
        self.tbl.setRowHidden(r, not self._match(r)); pr = d.get("parse")
        if pr and pr.get("rosctr") == 1 and pr.get("func_code") == 4 and pr["items"]:
            self.pending[(d["src"], d["dst"], pr["pdu_ref"])] = pr["items"]
        elif pr and pr.get("rosctr") == 3 and pr.get("func_code") == 4:
            items = self.pending.pop((d["dst"], d["src"], pr["pdu_ref"]), None)
            if items:
                for it, (rc, raw) in zip(items, pr["values"]):
                    if it["area"] != "DB": continue
                    k = (d["src"].split(":")[0], d["dst"].split(":")[0], it["db"], it["start"], it["len"])
                    e = self.seen.setdefault(k, {"n": 0}); e.update(n=e["n"] + 1, t=d["ts"], raw=raw, rc=rc)
                self.draw_seen()

    def _match(self, r):
        q = self.flt.text().lower().strip()
        return not q or q in " ".join(self.tbl.item(r, c).text().lower() for c in range(self.tbl.columnCount()) if self.tbl.item(r, c))

    def refilter(self):
        for r in range(self.tbl.rowCount()): self.tbl.setRowHidden(r, not self._match(r))

    def draw_seen(self):
        self.keys = list(self.seen); self.dt.setRowCount(len(self.keys))
        for i, k in enumerate(self.keys):
            e = self.seen[k]
            for c, x in enumerate((k[0], k[1], f"DB{k[2]}", k[3], k[4], e["n"], time.strftime("%H:%M:%S", time.localtime(e["t"])))):
                self.dt.setItem(i, c, _cell(x))

    def show_detail(self):
        rows = self.tbl.selectionModel().selectedRows()
        if not rows: return
        d = self.pk[rows[0].row()]; pr = d.get("parse") or {}
        txt = f"Paket #{d['no']}  {d['src']} → {d['dst']}  ({d['len']} bayt)\nKatmanlar: Ethernet / IP / TCP / {d['proto']}\n"
        txt += f"Durum: {d['status']}\nBilgi: {d['info']}\n\nAyrıştırılmış alanlar:\n"
        for k, v in pr.get("fields", {}).items(): txt += f"  {k}: {v}\n"
        for it in pr.get("items", []): txt += f"  Öğe: {it}\n"
        for rc, v in pr.get("values", []): txt += f"  Yanıt (rc={rc}): {v.hex(' ').upper()}\n"
        self.det.setPlainText(txt + "\nHam veri (HEX / ASCII):\n" + hexdump(d["raw"]))

    def show_interp(self):
        rows = self.dt.selectionModel().selectedRows()
        if not rows: return
        e = self.seen[self.keys[rows[0].row()]]; age = time.time() - e["t"]; raw = e["raw"]; out = []
        for t in ("BOOL", "INT", "WORD", "DINT", "REAL"):
            try: out.append(f"{t}={A.decode(t, raw)}")
            except Exception: pass
        st = "GEÇERLİ" if age < 10 else f"ESKİ (son görülme {age:.0f} sn önce)"
        self.interp.setText(f"Veri durumu: {st}\nİlk elemanın TAHMİNİ yorumları: " + "; ".join(out) +
                            "\nVeri tipi paketten kesin belirlenemez; seçiminiz manuel tanımdır.")

class LogsPage(QWidget):
    def __init__(self, log_view, log):
        super().__init__(); self.setObjectName("page"); self.lv, self.log = log_view, log
        l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        l.addWidget(title("Kayıtlar", "Olay kaydı metin olarak aktarılabilir. Yazma işlemleri ayrıca "
            f"{W.LOG_FILE} dosyasına tarih/saat, PLC, adres, önceki/gönderilen değer ve sonuçla kaydedilir."))
        r = QHBoxLayout(); a = QPushButton("Olay kaydını dışa aktar"); b = QPushButton("Yazma log klasörünü aç")
        r.addWidget(a); r.addWidget(b); r.addStretch(); l.addLayout(r); l.addStretch()
        a.clicked.connect(self.exp); b.clicked.connect(lambda: (os.makedirs(W.LOG_DIR, exist_ok=True), os.startfile(W.LOG_DIR)) if os.name == "nt" else None)

    def exp(self):
        p, _ = QFileDialog.getSaveFileName(self, "Kaydet", "olay_kaydi.txt")
        if p: open(p, "w", encoding="utf-8").write(self.lv.toPlainText())

class SettingsPage(QWidget):
    def __init__(self, conn, di, dq, db, log):
        super().__init__(); self.setObjectName("page"); self.c, self.di, self.dq, self.db, self.log = conn, di, dq, db, log
        l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        l.addWidget(title("Proje Ayarları", "Bağlantı profili, adres aralıkları ve DB tanımları .json proje dosyasına kaydedilir. "
            "Parola/kimlik bilgisi saklanmaz."))
        r = QHBoxLayout(); s = QPushButton("Projeyi Kaydet"); s.setObjectName("primary"); o = QPushButton("Projeyi Aç")
        r.addWidget(s); r.addWidget(o); r.addStretch(); l.addLayout(r); l.addStretch()
        s.clicked.connect(self.save); o.clicked.connect(self.load)

    def save(self):
        p, _ = QFileDialog.getSaveFileName(self, "Proje kaydet", "proje.plcscope.json", "JSON (*.json)")
        if not p: return
        c = self.c
        st = {"conn": {"ip": c.ip.text(), "port": c.port.value(), "rack": c.rack.value(), "slot": c.slot.value(), "model": c.model.currentText()},
              "di": [self.di.a.text(), self.di.b.text()], "dq": [self.dq.a.text(), self.dq.b.text()],
              "db": {"db": self.db.db.value(), "start": self.db.start.value(), "type": self.db.type.currentText(), "count": self.db.count.value()}}
        json.dump(st, open(p, "w", encoding="utf-8"), indent=2, ensure_ascii=False); self.log("OK", f"Proje kaydedildi: {p}")

    def load(self):
        p, _ = QFileDialog.getOpenFileName(self, "Proje aç", "", "JSON (*.json)")
        if not p: return
        try:
            st = json.load(open(p, encoding="utf-8")); c = self.c; k = st["conn"]
            c.model.setCurrentText(k["model"]); c.ip.setText(k["ip"]); c.port.setValue(k["port"]); c.rack.setValue(k["rack"]); c.slot.setValue(k["slot"])
            self.di.a.setText(st["di"][0]); self.di.b.setText(st["di"][1]); self.dq.a.setText(st["dq"][0]); self.dq.b.setText(st["dq"][1])
            d = st["db"]; self.db.db.setValue(d["db"]); self.db.start.setValue(d["start"]); self.db.type.setCurrentText(d["type"]); self.db.count.setValue(d["count"])
            self.log("OK", f"Proje açıldı: {p}")
        except Exception as e:
            QMessageBox.warning(self, "Hata", f"Proje dosyası okunamadı: {e}")
