"""OPC UA / OPC DA varlık tespiti. Yalnızca bağlantı denemesi yapar; veri okumaz/yazmaz."""
import socket, struct

UA_PORTS = [4840, 4841, 48010, 49320, 53530, 62541]

def tcp_open(host, port, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

def opcua_hello(host, port, timeout=2.0):
    """OPC UA TCP 'Hello' gönderir. ACK/ERR yanıtı gelirse OPC UA sunucusu doğrulanır.
    Dönüş: dict(ok, kind, detail)"""
    url = f"opc.tcp://{host}:{port}".encode()
    body = struct.pack("<IIIII", 0, 65536, 65536, 0, 0) + struct.pack("<i", len(url)) + url
    msg = b"HELF" + struct.pack("<I", 8 + len(body)) + body
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            s.settimeout(timeout); s.sendall(msg)
            hdr = b""
            while len(hdr) < 8:
                c = s.recv(8 - len(hdr))
                if not c: break
                hdr += c
            if len(hdr) < 8:
                return {"ok": False, "kind": "", "detail": "Yanıt yok"}
            kind, size = hdr[:3], struct.unpack("<I", hdr[4:8])[0]
            body = b""
            while len(body) < min(size - 8, 4096):
                c = s.recv(min(size - 8, 4096) - len(body))
                if not c: break
                body += c
    except OSError as e:
        return {"ok": False, "kind": "", "detail": f"Bağlantı hatası: {e}"}
    if kind == b"ACK" and len(body) >= 20:
        v, rb, sb, mm, mc = struct.unpack("<IIIII", body[:20])
        return {"ok": True, "kind": "ACK", "detail": f"Protokol v{v}, tampon {rb}/{sb} bayt"}
    if kind == b"ERR":
        code = struct.unpack("<I", body[:4])[0] if len(body) >= 4 else 0
        return {"ok": True, "kind": "ERR", "detail": f"OPC UA hata yanıtı (0x{code:08X}) — sunucu var, uç nokta URL'si reddedilmiş olabilir"}
    return {"ok": False, "kind": "", "detail": "OPC UA dışı yanıt"}

def local_opc_da_servers():
    """Bu Windows bilgisayarında kayıtlı OPC DA sunucuları (kayıt defteri 'OPC' anahtarı). Windows dışında None."""
    try:
        import winreg
    except ImportError:
        return None
    out = []
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "CLSID") as k:
            i = 0
            while True:
                try:
                    clsid = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    winreg.CloseKey(winreg.OpenKey(k, clsid + "\\OPC"))
                except OSError:
                    continue
                def val(sub):
                    try: return winreg.QueryValue(k, sub)
                    except OSError: return ""
                out.append((val(clsid) or "(adsız)", val(clsid + "\\ProgID"), clsid))
    except OSError:
        pass
    return out
