import time
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QSpinBox,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QMessageBox, QFileDialog)
import addressing as A
import opcprobe
from poller import OneShot
from pages import title, make_table, _cell, pair
from tagstore import STORE
from theme import C

class DbScanPage(QWidget):
    """Belirtilen DB aralığını TEK SEFER okur, DB'leri yan yana tablo olarak gösterir."""
    def __init__(self, drv, log):
        super().__init__(); self.setObjectName("page"); self.drv, self.log, self.worker = drv, log, None
        self.t_used = "REAL"
        l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        hl = QHBoxLayout(); hl.addWidget(title("DB Tarama",
            "DB aralığını, tipi ve adedi seçin; yalnızca 'Oku' düğmesine bastığınızda her DB'den BİR KEZ okunur, sonra okuma yapılmaz. "
            "DB yoksa 'YOK / erişilemez', DB daha kısaysa 'KISMİ' yazılır. Optimize DB'ler veya kapalı PUT/GET de 'erişilemez' görünür."), 1)
        b = QLabel("● SALT OKUMA"); b.setObjectName("badge_ro"); hl.addWidget(b, 0, Qt.AlignTop); l.addLayout(hl)
        self.f = QSpinBox(); self.f.setRange(1, 65535); self.f.setValue(1)
        self.t = QSpinBox(); self.t.setRange(1, 65535); self.t.setValue(10)
        self.s = QSpinBox(); self.s.setRange(0, 65535)
        self.ty = QComboBox(); self.ty.addItems(list(A.TYPES)); self.ty.setCurrentText("REAL")
        self.n = QSpinBox(); self.n.setRange(1, 200); self.n.setValue(10)
        r = QHBoxLayout(); r.setSpacing(18); r.addStretch(1)
        for lbl, w in (("DB başlangıç", self.f), ("DB bitiş", self.t), ("Başl. byte", self.s), ("Tip", self.ty), ("Adet", self.n)):
            r.addWidget(pair(lbl, w))
        self.go = QPushButton("▶  Oku (tek sefer)"); self.go.setObjectName("primary"); self.go.clicked.connect(self.start)
        r.addWidget(self.go); l.addLayout(r)
        r2 = QHBoxLayout(); self.sum = QLabel("—"); self.sum.setObjectName("hint"); r2.addWidget(self.sum, 1)
        self.all = QPushButton("Tümünü Seç / Kaldır"); self.save = QPushButton("☑  Seçilenleri Kaydet")
        self.all.clicked.connect(self.toggle_all); self.save.clicked.connect(self.save_selected)
        r2.addWidget(self.all); r2.addWidget(self.save); l.addLayout(r2)
        self.tbl = QTableWidget(0, 0); self.tbl.setAlternatingRowColors(True)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.horizontalHeader().setDefaultSectionSize(118); l.addWidget(self.tbl, 1)

    def start(self):
        if not self.drv.connected:
            QMessageBox.information(self, "Bağlantı yok", "Önce 'PLC Bağlantıları' sayfasından bağlanın."); return
        a, b = self.f.value(), self.t.value()
        if b < a: QMessageBox.warning(self, "Geçersiz aralık", "DB bitiş, başlangıçtan küçük olamaz."); return
        if b - a + 1 > 500: QMessageBox.warning(self, "Çok geniş aralık", "En fazla 500 DB taranabilir."); return
        p = (a, b, self.s.value(), self.ty.currentText(), self.n.value()); self.t_used = p[3]
        self.go.setEnabled(False); self.sum.setText("Okunuyor…")
        self.worker = OneShot(lambda: self._scan(*p)); self.worker.done.connect(lambda r: self._show(r, p))
        self.worker.failed.connect(self._fail); self.worker.start()

    def _fail(self, m):
        self.go.setEnabled(True); self.sum.setText("Hata"); self.log("ERR", m)

    def _scan(self, a, b, start, t, n):
        sz = A.type_size(t); nb = (lambda k: (k + 7) // 8) if t == "BOOL" else (lambda k: k * sz); out = []
        for db in range(a, b + 1):
            rd = lambda size, db=db: self.drv.read_db(db, start, size)
            try:
                data, got, err = rd(nb(n)), n, ""
            except Exception as e:
                err = str(e); ok = A.probe_max(rd, nb(n) - 1)
                got = min(ok * 8 if t == "BOOL" else ok // sz, n - 1)
                if got < 1:
                    out.append({"db": db, "got": 0, "status": "YOK / erişilemez", "err": err, "data": b""}); continue
                data = rd(nb(got))
            out.append({"db": db, "got": got, "status": "OK" if got == n else f"KISMİ {got}/{n}", "err": err, "data": data})
        return out

    def _show(self, res, p):
        a, b, start, t, n = p; sz = A.type_size(t); self.go.setEnabled(True)
        self.tbl.clear(); self.tbl.setColumnCount(len(res)); self.tbl.setRowCount(n + 1)
        self.tbl.setHorizontalHeaderLabels([f"DB{r['db']}" for r in res])
        self.tbl.setVerticalHeaderLabels(["Durum"] + [f"B{start + i // 8}.{i % 8}" if t == "BOOL" else f"Byte {start + i * sz}" for i in range(n)])
        for c, r in enumerate(res):
            col = C["ok"] if r["status"] == "OK" else (C["warn"] if r["status"].startswith("KISMİ") else C["err"])
            it = _cell(r["status"], col); it.setToolTip(r["err"]); self.tbl.setItem(0, c, it)
            for i in range(n):
                if i >= r["got"]:
                    self.tbl.setItem(i + 1, c, _cell("—", C["dim"])); continue
                by, bit = (start + i // 8, i % 8) if t == "BOOL" else (start + i * sz, 0)
                raw = r["data"][by - start: by - start + sz]; v = A.decode(t, raw, bit)
                it = _cell(f"{v:.4g}" if t == "REAL" else v, C["accent"])
                it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled); it.setCheckState(Qt.Unchecked)
                it.setData(Qt.UserRole, A.db_addr(r["db"], t, by, bit)); it.setToolTip(A.db_addr(r["db"], t, by, bit))
                self.tbl.setItem(i + 1, c, it)
        okc = [r["db"] for r in res if r["got"] > 0]; bad = [r["db"] for r in res if r["got"] == 0]
        self.sum.setText(f"Okunan DB: {len(okc)}/{len(res)}   Okunamayan: " + (", ".join(f"DB{x}" for x in bad[:30]) + (" …" if len(bad) > 30 else "") if bad else "yok"))
        self.log("OK", f"DB tarama bitti: DB{a}–DB{b}, {len(okc)} DB okundu, {len(bad)} okunamadı")

    def _cells(self):
        for r in range(1, self.tbl.rowCount()):
            for c in range(self.tbl.columnCount()):
                it = self.tbl.item(r, c)
                if it is not None and it.data(Qt.UserRole): yield it

    def toggle_all(self):
        cells = list(self._cells())
        if not cells: return
        new = Qt.Unchecked if all(i.checkState() == Qt.Checked for i in cells) else Qt.Checked
        for i in cells: i.setCheckState(new)

    def save_selected(self):
        tags = [{"address": i.data(Qt.UserRole), "type": self.t_used, "source": "DB Tarama"} for i in self._cells() if i.checkState() == Qt.Checked]
        if not tags: QMessageBox.information(self, "Seçim yok", "Önce tablodaki değerlerin kutularını işaretleyin."); return
        added, dup = STORE.add(tags)
        self.log("OK", f"{added} adres 'Tag Seçimi' listesine eklendi" + (f" ({dup} zaten vardı)" if dup else ""))
        QMessageBox.information(self, "Kaydedildi", f"{added} adres Tag Seçimi sayfasına eklendi." + (f"\n{dup} adres zaten vardı." if dup else ""))

class OpcPage(QWidget):
    def __init__(self, conn_page, log):
        super().__init__(); self.setObjectName("page"); self.cp, self.log, self.w1, self.w2 = conn_page, log, None, None
        l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        l.addWidget(title("OPC UA / OPC DA Durumu",
            "Hedef cihazda OPC UA (TCP 4840 vb.) ve OPC DA için gerekli DCOM/RPC (TCP 135) erişimini kontrol eder; yalnızca bağlantı dener, veri okumaz/yazmaz. "
            "OPC UA 'Hello' yanıtıyla doğrulanır. OPC DA, PLC'nin içinde değil Windows PC'deki bir sunucuda (SIMATIC NET, Kepware vb.) çalışır; "
            "bu yüzden port 135 açık olması OPC DA'nın var olduğunu KANITLAMAZ."))
        r = QHBoxLayout(); self.host = QLineEdit(); self.host.setPlaceholderText("Hedef IP (örn. 192.168.1.10)"); self.host.setMaximumWidth(220)
        use = QPushButton("Bağlantı sayfasındaki IP'yi kullan"); use.clicked.connect(lambda: self.host.setText(self.cp.ip.text().strip()))
        self.go = QPushButton("Tara"); self.go.setObjectName("primary"); self.go.clicked.connect(self.scan)
        r.addWidget(QLabel("Hedef")); r.addWidget(self.host); r.addWidget(use); r.addWidget(self.go); r.addStretch(); l.addLayout(r)
        self.t1 = make_table(["Hizmet", "Port", "Durum", "Ayrıntı"]); l.addWidget(self.t1, 1)
        r2 = QHBoxLayout(); l2 = QLabel("Bu bilgisayarda kayıtlı OPC DA sunucuları"); l2.setObjectName("hint"); r2.addWidget(l2, 1)
        b2 = QPushButton("Yerel OPC DA sunucularını listele"); b2.clicked.connect(self.local); r2.addWidget(b2); l.addLayout(r2)
        self.t2 = make_table(["Ad", "ProgID", "CLSID"]); l.addWidget(self.t2, 1)
        self.host.setText(self.cp.ip.text().strip())

    def scan(self):
        h = self.host.text().strip()
        if not h: QMessageBox.information(self, "Hedef yok", "Hedef IP girin."); return
        self.go.setEnabled(False); self.log("INFO", f"OPC taraması: {h}")
        self.w1 = OneShot(lambda: self._probe(h)); self.w1.done.connect(self._shown); self.w1.failed.connect(lambda m: (self.go.setEnabled(True), self.log("ERR", m)))
        self.w1.start()

    def _probe(self, h):
        ports = [102] + opcprobe.UA_PORTS + [135]
        with ThreadPoolExecutor(8) as ex: opened = dict(zip(ports, ex.map(lambda p: opcprobe.tcp_open(h, p), ports)))
        rows = []
        for p in ports:
            if p == 102:
                rows.append(("S7 (ISO-on-TCP)", p, "AÇIK" if opened[p] else "Kapalı", "S7 haberleşmesi için kullanılan port", C["ok"] if opened[p] else C["dim"]))
            elif p == 135:
                rows.append(("OPC DA (DCOM/RPC)", p, "AÇIK" if opened[p] else "Kapalı",
                             "RPC/DCOM erişilebilir; OPC DA olabilir ama doğrulanamaz" if opened[p] else "OPC DA için gerekli RPC portu kapalı/erişilemiyor",
                             C["warn"] if opened[p] else C["dim"]))
            elif not opened[p]:
                rows.append(("OPC UA", p, "Kapalı", "", C["dim"]))
            else:
                res = opcprobe.opcua_hello(h, p)
                rows.append(("OPC UA", p, "OPC UA SUNUCUSU VAR" if res["ok"] else "Port açık, OPC UA değil", res["detail"], C["ok"] if res["ok"] else C["warn"]))
        return rows

    def _shown(self, rows):
        self.go.setEnabled(True); self.t1.setRowCount(len(rows))
        for r, (a, b, c, d, col) in enumerate(rows):
            for i, x in enumerate((a, b, c, d)): self.t1.setItem(r, i, _cell(x, col if i == 2 else None))
        ua = [x for x in rows if x[0] == "OPC UA" and x[2] == "OPC UA SUNUCUSU VAR"]
        self.log("OK" if ua else "WARN", "OPC UA sunucusu algılandı" if ua else "OPC UA sunucusu algılanmadı")

    def local(self):
        self.w2 = OneShot(opcprobe.local_opc_da_servers); self.w2.done.connect(self._local_shown)
        self.w2.failed.connect(lambda m: self.log("ERR", m)); self.w2.start()

    def _local_shown(self, res):
        if res is None: QMessageBox.information(self, "Desteklenmiyor", "Bu özellik yalnızca Windows'ta çalışır."); return
        self.t2.setRowCount(len(res))
        for r, row in enumerate(res):
            for i, x in enumerate(row): self.t2.setItem(r, i, _cell(x))
        if not res: self.log("WARN", "Bu bilgisayarda kayıtlı OPC DA sunucusu bulunamadı")

class TagPage(QWidget):
    def __init__(self, log):
        super().__init__(); self.setObjectName("page"); self.log = log
        l = QVBoxLayout(self); l.setContentsMargins(20, 16, 20, 16)
        l.addWidget(title("Tag Seçimi", "Okuma sayfalarında işaretleyip 'Seçilenleri Kaydet' ile eklediğiniz adresler burada toplanır. "
            "'Açıklama' sütununa çift tıklayıp yazabilirsiniz. Liste otomatik saklanır ve Excel'e aktarılabilir."))
        r = QHBoxLayout(); self.cnt = QLabel(""); self.cnt.setObjectName("hint"); r.addWidget(self.cnt, 1)
        d = QPushButton("Seçili Satırları Sil"); c = QPushButton("Listeyi Temizle"); x = QPushButton("Excel'e Aktar"); x.setObjectName("primary")
        for b in (d, c, x): r.addWidget(b)
        l.addLayout(r)
        self.tbl = make_table(["Sıra", "DB / Adres", "Veri Tipi", "Açıklama", "Kaynak"]); self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed); l.addWidget(self.tbl, 1)
        d.clicked.connect(self.delete); c.clicked.connect(self.clear); x.clicked.connect(self.export)
        self.tbl.itemChanged.connect(self.edited); STORE.listeners.append(self.rebuild); self.rebuild()

    def rebuild(self):
        self.tbl.blockSignals(True); self.tbl.setRowCount(len(STORE.tags))
        for r, t in enumerate(STORE.tags):
            for c, x in enumerate((r + 1, t["address"], t["type"], t["desc"], t["source"])):
                it = _cell(x, None, Qt.AlignLeft | Qt.AlignVCenter if c in (3, 4) else Qt.AlignCenter)
                if c != 3: it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.tbl.setItem(r, c, it)
        self.tbl.blockSignals(False); self.cnt.setText(f"Toplam {len(STORE.tags)} adres")

    def edited(self, it):
        if it.column() == 3: STORE.set_desc(it.row(), it.text())

    def delete(self):
        rows = [i.row() for i in self.tbl.selectionModel().selectedRows()]
        if rows: STORE.remove(rows)

    def clear(self):
        if STORE.tags and QMessageBox.question(self, "Temizle", "Tüm liste silinsin mi?") == QMessageBox.Yes: STORE.clear()

    def export(self):
        if not STORE.tags: QMessageBox.information(self, "Boş", "Aktarılacak adres yok."); return
        p, _ = QFileDialog.getSaveFileName(self, "Excel'e aktar", f"tag_listesi_{time.strftime('%Y%m%d_%H%M')}.xlsx", "Excel (*.xlsx)")
        if not p: return
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font
        except ImportError:
            QMessageBox.warning(self, "openpyxl yok", "Excel aktarımı için openpyxl gerekir."); return
        wb = Workbook(); ws = wb.active; ws.title = "Tag Listesi"; ws.append(["DB / Adres", "Veri Tipi", "Açıklama"])
        for c in ws[1]: c.font = Font(bold=True)
        for t in STORE.tags: ws.append([t["address"], t["type"], t["desc"]])
        for col, w in (("A", 22), ("B", 14), ("C", 50)): ws.column_dimensions[col].width = w
        try: wb.save(p)
        except PermissionError: QMessageBox.warning(self, "Kaydedilemedi", "Dosya Excel'de açık olabilir; kapatıp tekrar deneyin."); return
        self.log("OK", f"Tag listesi Excel'e aktarıldı: {p}"); QMessageBox.information(self, "Tamam", f"{len(STORE.tags)} adres aktarıldı.")
