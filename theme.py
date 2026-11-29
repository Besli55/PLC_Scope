C = dict(bg="#0B0F14", panel="#121820", card="#18212C", line="#243040", text="#DCE6F2",
         dim="#7F90A6", accent="#00B4D8", ok="#2ECC71", err="#F0506E", warn="#F5A524")

QSS = f"""
* {{ font-family: 'Segoe UI'; font-size: 13px; color: {C['text']}; }}
QMainWindow, QWidget#root, QStackedWidget, QWidget#page {{ background: {C['bg']}; }}
QFrame#sidebar {{ background: {C['panel']}; border-right: 1px solid {C['line']}; }}
QFrame#topbar, QFrame#logdock {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 10px; }}
QLabel#brand {{ font-size: 18px; font-weight: 700; color: {C['accent']}; padding: 16px 12px; }}
QLabel#title {{ font-size: 20px; font-weight: 600; }}
QLabel#hint {{ color: {C['dim']}; font-size: 12px; }}
QLabel#badge_ro {{ background: rgba(46,204,113,.15); color: {C['ok']}; border: 1px solid {C['ok']};
    border-radius: 10px; padding: 3px 12px; font-weight: 600; }}
QPushButton#nav {{ text-align: left; padding: 10px 18px; border: none; border-left: 3px solid transparent;
    border-radius: 0; background: transparent; color: {C['dim']}; }}
QPushButton#nav:hover {{ background: {C['card']}; color: {C['text']}; }}
QPushButton#nav:checked {{ background: {C['card']}; color: {C['accent']}; border-left: 3px solid {C['accent']}; font-weight: 600; }}
QPushButton {{ background: {C['card']}; border: 1px solid {C['line']}; border-radius: 8px; padding: 8px 18px; }}
QPushButton:hover {{ border-color: {C['accent']}; }}
QPushButton:disabled {{ color: {C['dim']}; background: {C['panel']}; }}
QPushButton#primary {{ background: {C['accent']}; color: #04222B; font-weight: 700; border: none; }}
QPushButton#primary:hover {{ background: #26C6E8; }}
QPushButton#danger {{ background: {C['err']}; color: white; font-weight: 700; border: none; }}
QLineEdit, QSpinBox, QComboBox, QDoubleSpinBox {{ background: {C['bg']}; border: 1px solid {C['line']};
    border-radius: 7px; padding: 6px 10px; selection-background-color: {C['accent']}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {C['accent']}; }}
QComboBox QAbstractItemView {{ background: {C['card']}; selection-background-color: {C['accent']}; }}
QTableWidget {{ background: {C['panel']}; alternate-background-color: #151C26; gridline-color: {C['line']};
    border: 1px solid {C['line']}; border-radius: 8px; }}
QHeaderView::section {{ background: {C['card']}; color: {C['dim']}; border: none; padding: 7px;
    border-bottom: 1px solid {C['line']}; font-weight: 600; }}
QTableWidget::item:selected {{ background: rgba(0,180,216,.25); }}
QPlainTextEdit {{ background: {C['bg']}; border: none; font-family: Consolas; font-size: 12px; }}
QGroupBox {{ border: 1px solid {C['line']}; border-radius: 10px; margin-top: 14px; padding: 14px; background: {C['panel']}; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {C['accent']}; font-weight: 600; }}
QScrollBar:vertical {{ background: {C['bg']}; width: 10px; }}
QScrollBar::handle:vertical {{ background: {C['line']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""
