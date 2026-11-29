"""Pasif analiz için TPKT / COTP / S7comm ayrıştırıcı. Yalnızca çözümler; trafik üretmez/değiştirmez."""
AREAS = {0x81: "I", 0x82: "Q", 0x83: "M", 0x84: "DB"}
ROSCTR = {1: "Job", 2: "Ack", 3: "Ack_Data", 7: "Userdata"}
FUNCS = {0x00: "CPU services", 0x04: "Read Var", 0x05: "Write Var", 0xF0: "Setup communication",
         0x1A: "Request download", 0x1D: "Start upload", 0x28: "PLC control", 0x29: "PLC stop"}
COTP = {0xE0: "COTP Connection Request", 0xD0: "COTP Connection Confirm", 0xF0: "COTP Data",
        0x80: "COTP Disconnect Request", 0xC0: "COTP Disconnect Confirm"}

def parse_s7(p: bytes):
    """Dönüş: dict veya None (S7/TPKT değilse)."""
    if len(p) < 7 or p[0] != 3:
        return None
    cl = p[4]
    ptype = p[5]
    if ptype != 0xF0:
        return {"proto": "ISO-on-TCP", "func": COTP.get(ptype, f"COTP 0x{ptype:02X}"), "status": "Çözüldü",
                "info": COTP.get(ptype, "COTP"), "fields": {"COTP type": hex(ptype)}}
    s7 = p[5 + cl:]
    if not s7:
        return None
    if s7[0] == 0x72:
        return {"proto": "S7comm-plus", "func": "S7comm+", "status": "Çözümlenemedi",
                "info": "S7comm+ içeriği şifreli/çözümlenemez; yalnızca ham veri ve üst bilgi gösteriliyor",
                "fields": {"Protocol ID": "0x72"}}
    if s7[0] != 0x32 or len(s7) < 10:
        return None
    ro = s7[1]
    pdu = int.from_bytes(s7[4:6], "big")
    plen = int.from_bytes(s7[6:8], "big")
    dlen = int.from_bytes(s7[8:10], "big")
    hdr = 12 if ro in (2, 3) else 10
    param = s7[hdr:hdr + plen]
    data = s7[hdr + plen:hdr + plen + dlen]
    func = param[0] if param else None
    out = {"proto": "S7comm", "rosctr": ro, "pdu_ref": pdu, "func_code": func,
           "func": FUNCS.get(func, f"0x{func:02X}") if func is not None else ROSCTR.get(ro, str(ro)),
           "status": "Çözüldü", "items": [], "values": [],
           "fields": {"ROSCTR": ROSCTR.get(ro, ro), "PDU ref": pdu, "Param len": plen, "Data len": dlen}}
    if func in (0x04, 0x05) and ro == 1 and len(param) >= 2:
        n = param[1]
        for i in range(n):
            it = param[2 + 12 * i: 14 + 12 * i]
            if len(it) < 12 or it[0] != 0x12:
                break
            out["items"].append({"len": int.from_bytes(it[4:6], "big"), "db": int.from_bytes(it[6:8], "big"),
                                 "area": AREAS.get(it[8], hex(it[8])), "start": int.from_bytes(it[9:12], "big") >> 3})
        out["info"] = f"{out['func']} " + ", ".join(
            f"{x['area']}{x['db'] if x['area']=='DB' else ''} byte {x['start']} len {x['len']}" for x in out["items"])
    elif func == 0x04 and ro == 3:
        pos = 0
        while pos + 4 <= len(data):
            rc, ts = data[pos], data[pos + 1]
            l = int.from_bytes(data[pos + 2:pos + 4], "big")
            if ts in (3, 4, 5):
                l = (l + 7) // 8
            val = data[pos + 4:pos + 4 + l]
            out["values"].append((rc, bytes(val)))
            pos += 4 + l
            if l % 2 and pos < len(data):
                pos += 1
        out["info"] = f"Read Var yanıtı: {len(out['values'])} öğe, {sum(len(v) for _, v in out['values'])} bayt"
    else:
        out["info"] = f"{ROSCTR.get(ro, ro)} / {out['func']}"
    return out

def hexdump(b: bytes) -> str:
    rows = []
    for i in range(0, len(b), 16):
        c = b[i:i + 16]
        rows.append(f"{i:04X}  {' '.join(f'{x:02X}' for x in c):<47}  {''.join(chr(x) if 32 <= x < 127 else '.' for x in c)}")
    return "\n".join(rows)
