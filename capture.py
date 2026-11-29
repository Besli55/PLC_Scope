"""Pasif Ethernet yakalama (Scapy + Npcap). Paket göndermez, trafiği değiştirmez."""
import time
from PySide6.QtCore import QThread, Signal
from s7parser import parse_s7

def list_interfaces():
    from scapy.all import conf
    res = []
    for i in conf.ifaces.values():
        name = getattr(i, "description", None) or i.name
        res.append((f"{name}  [{getattr(i, 'ip', '') or '-'}]", getattr(i, "network_name", i.name)))
    return res

class CaptureThread(QThread):
    packet = Signal(dict)
    failed = Signal(str)

    def __init__(self, iface):
        super().__init__(); self.iface, self._run, self.n = iface, True, 0

    def _cb(self, pkt):
        from scapy.all import TCP, IP, Ether
        self.n += 1
        raw = bytes(pkt); d = {"no": self.n, "ts": float(pkt.time), "raw": raw, "len": len(raw), "parse": None}
        if pkt.haslayer(IP) and pkt.haslayer(TCP):
            ip, tcp = pkt[IP], pkt[TCP]
            d["src"], d["dst"] = f"{ip.src}:{tcp.sport}", f"{ip.dst}:{tcp.dport}"
            payload = bytes(tcp.payload); pr = parse_s7(payload) if payload else None
            d["parse"] = pr
            if pr:
                d.update(proto=pr["proto"], func=pr["func"], status=pr["status"], info=pr["info"])
            else:
                d.update(proto="TCP", func="-", status="Yük yok" if not payload else "Ayrıştırılamadı", info=f"Flags={tcp.flags}")
        elif pkt.haslayer(Ether):
            e = pkt[Ether]
            d.update(src=e.src, dst=e.dst, proto="PROFINET DCP" if e.type == 0x8892 else "Ethernet",
                     func="-", status="Üst bilgi", info=f"EtherType 0x{e.type:04X}")
        else:
            return
        self.packet.emit(d)

    def run(self):
        try:
            from scapy.all import sniff
            while self._run:
                sniff(iface=self.iface, filter="tcp port 102 or ether proto 0x8892",
                      prn=self._cb, store=False, timeout=1)
        except Exception as e:
            self.failed.emit(f"Yakalama başlatılamadı: {e}. Npcap kurulu mu (WinPcap uyumluluk modu ile) ve uygulama "
                             f"yönetici olarak mı çalışıyor?")

    def stop(self):
        self._run = False; self.wait(3000)
