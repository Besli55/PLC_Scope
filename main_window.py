import time
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel,
    QPushButton, QStackedWidget, QPlainTextEdit, QButtonGroup)
from plc_driver import S7ReadOnlyDriver
import pages as P
import pages2 as P2
import pages3 as P3
from theme import C, QSS

MENU = ["Genel Bakış", "PLC Bağlantıları", "Dijital Girişler (I)", "Dijital Çıkışlar (Q)",
        "Analog Girişler (AI/PIW)", "Analog Çıkışlar (AQ/PQW)", "DB İzleme", "DB Tarama", "OPC UA / DA",
        "Paket Analizi", "Tag Seçimi", "Manuel Yazma", "Kayıtlar", "Proje Ayarları"]
STAGE = {}

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("PLCScope — Siemens PLC Okuma & Analiz"); self.resize(1380, 860)
        self.setStyleSheet(QSS); self.drv = S7ReadOnlyDriver()
        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        side = QFrame(); side.setObjectName("sidebar"); side.setFixedWidth(240); sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 8); sl.setSpacing(0)
        b = QLabel("◈  PLCScope"); b.setObjectName("brand"); sl.addWidget(b)
        self.stack = QStackedWidget(); self.grp = QButtonGroup(self); self.grp.setExclusive(True)
        self.log_view = QPlainTextEdit(); self.log_view.setReadOnly(True); self.log_view.setMaximumBlockCount(2000)
        self.conn = P.ConnectionPage(self.drv, self.log)
        self.conn.connected.connect(self._upd); self.conn.disconnected.connect(self._upd)
        self.di = P.BitPage(self.drv, self.log, "I"); self.dq = P.BitPage(self.drv, self.log, "Q")
        self.db = P.DbPage(self.drv, self.log)
        self.overview = QWidget(); self.overview.setObjectName("page"); ol = QVBoxLayout(self.overview)
        ol.setContentsMargins(20, 16, 20, 16); ol.addWidget(P.title("Genel Bakış",
            "Sol menüden 'PLC Bağlantıları' ile başlayın. Uygulama varsayılan olarak SALT OKUMA modundadır."))
        ol.addStretch()
        self.ai = P2.AnalogPage(self.drv, self.log, "AI"); self.aq = P2.AnalogPage(self.drv, self.log, "AQ")
        self.pk = P2.PacketPage(self.log); self.wr = P2.WritePage(self.conn, self.log)
        self.logs = P2.LogsPage(self.log_view, self.log); self.set = P2.SettingsPage(self.conn, self.di, self.dq, self.db, self.log)
        self.scan = P3.DbScanPage(self.drv, self.log); self.opc = P3.OpcPage(self.conn, self.log); self.tags = P3.TagPage(self.log)
        built = {0: self.overview, 1: self.conn, 2: self.di, 3: self.dq, 4: self.ai, 5: self.aq, 6: self.db, 7: self.scan,
                 8: self.opc, 9: self.pk, 10: self.tags, 11: self.wr, 12: self.logs, 13: self.set}
        for i, name in enumerate(MENU):
            btn = QPushButton(name); btn.setObjectName("nav"); btn.setCheckable(True); btn.setCursor(Qt.PointingHandCursor)
            self.grp.addButton(btn, i); sl.addWidget(btn)
            self.stack.addWidget(built.get(i) or P.PlaceholderPage(name, STAGE.get(i, 14)))
        self.grp.idClicked.connect(self.stack.setCurrentIndex); self.grp.button(0).setChecked(True); sl.addStretch()
        mode = QLabel("  Mod: SALT OKUMA"); mode.setObjectName("hint"); sl.addWidget(mode)
        h.addWidget(side)
        right = QVBoxLayout(); right.setContentsMargins(14, 12, 14, 12); right.setSpacing(10)
        top = QFrame(); top.setObjectName("topbar"); tl = QHBoxLayout(top); tl.setContentsMargins(16, 10, 16, 10)
        self.led = QLabel("●"); self.state = QLabel("Bağlı değil"); self.lat = QLabel("Gecikme: —")
        self.vol = QLabel("Okunan: 0 B"); self.last = QLabel("Son okuma: —")
        for w in (self.led, self.state): tl.addWidget(w)
        tl.addStretch()
        for w in (self.lat, self.vol, self.last): w.setObjectName("hint"); tl.addSpacing(18); tl.addWidget(w)
        right.addWidget(top); right.addWidget(self.stack, 1)
        dock = QFrame(); dock.setObjectName("logdock"); dl = QVBoxLayout(dock); dl.setContentsMargins(8, 8, 8, 8)
        t = QLabel("Olay / Hata Kaydı"); t.setObjectName("hint"); dl.addWidget(t); dl.addWidget(self.log_view)
        dock.setFixedHeight(170); right.addWidget(dock); h.addLayout(right, 1)
        self.timer = QTimer(self); self.timer.timeout.connect(self._upd); self.timer.start(500)
        self.log("INFO", "PLCScope başlatıldı — salt okuma modu.")

    def log(self, level, msg):
        col = {"OK": C['ok'], "ERR": C['err'], "WARN": C['warn']}.get(level, C['dim'])
        self.log_view.appendHtml(f"<span style='color:{C['dim']}'>{time.strftime('%H:%M:%S')}</span> "
                                 f"<b style='color:{col}'>[{level}]</b> {msg}")

    def _upd(self):
        ok = self.drv.connected; col = C['ok'] if ok else C['err']
        self.led.setStyleSheet(f"color:{col}; font-size:18px;")
        self.state.setText(f"Bağlı: {self.drv.ip}:{self.drv.port}" if ok else "Bağlı değil")
        if ok and self.drv.last_latency_ms is not None:
            self.lat.setText(f"Gecikme: {self.drv.last_latency_ms:.0f} ms")
        self.vol.setText(f"Okunan: {self.drv.bytes_read} B")
        if self.drv.last_ok: self.last.setText("Son okuma: " + time.strftime("%H:%M:%S", time.localtime(self.drv.last_ok)))

    def closeEvent(self, e):
        for p in (self.di, self.dq, self.db, self.ai, self.aq, self.pk): p.stop()
        self.drv.disconnect(); e.accept()
