import struct, unittest
import addressing as A

class T(unittest.TestCase):
    def test_real_bigendian(self): self.assertAlmostEqual(A.decode("REAL", struct.pack(">f", 25.5)), 25.5)
    def test_int_neg(self): self.assertEqual(A.decode("INT", b"\xff\xfe"), -2)
    def test_word(self): self.assertEqual(A.decode("WORD", b"\x12\x34"), 0x1234)
    def test_dint(self): self.assertEqual(A.decode("DINT", struct.pack(">i", -70000)), -70000)
    def test_bool_bit(self): self.assertTrue(A.decode("BOOL", b"\x04", 2)); self.assertFalse(A.decode("BOOL", b"\x04", 1))
    def test_lreal(self): self.assertAlmostEqual(A.decode("LREAL", struct.pack(">d", 3.14159)), 3.14159)
    def test_time(self): self.assertEqual(A.decode("TIME", struct.pack(">i", 1500)), "1500 ms")
    def test_date(self): self.assertEqual(A.decode("DATE", struct.pack(">H", 0)), "1990-01-01")
    def test_dt(self): self.assertEqual(A.decode("DATE_AND_TIME", bytes([0x26,0x11,0x27,0x14,0x30,0x15,0x12,0x30])), "2026-11-27 14:30:15.123")
    def test_short(self):
        with self.assertRaises(A.AddressError): A.decode("REAL", b"\x00\x01")
    def test_parse(self):
        self.assertEqual(A.parse_bit("I120.7"), ("I", 120, 7)); self.assertEqual(A.parse_db("DB10.DBD4"), (10, "D", 4, None))
        self.assertEqual(A.parse_db("DB10.DBX0.1"), (10, "X", 0, 1))
    def test_bad(self):
        for s in ("I0.8", "X1.0", "Q-1.0"):
            with self.assertRaises(A.AddressError): A.parse_bit(s)
        with self.assertRaises(A.AddressError): A.parse_db("DB10.DBX0")
        with self.assertRaises(A.AddressError): A.type_size("FOO")
    def test_scale(self): self.assertAlmostEqual(A.scale(13824, 0, 27648, 0, 10), 5.0)
    def test_overlap(self):
        self.assertTrue(A.check_overlap([(0, "REAL", 2), (4, "WORD", 1)]))
        self.assertTrue(A.check_overlap([(0, "REAL", 30)], db_size=100))
        self.assertFalse(A.check_overlap([(0, "REAL", 2), (8, "WORD", 1)], db_size=100))

if __name__ == "__main__": unittest.main()

from s7parser import parse_s7
import write_service as W

def _tpkt(s7): 
    body = b"\x02\xf0\x80" + s7; return b"\x03\x00" + (4 + len(body)).to_bytes(2, "big") + body

class T2(unittest.TestCase):
    def test_read_req(self):
        item = bytes([0x12, 0x0A, 0x10, 0x02]) + (20).to_bytes(2, "big") + (10).to_bytes(2, "big") + b"\x84" + ((4 * 8).to_bytes(3, "big"))
        param = b"\x04\x01" + item
        s7 = b"\x32\x01\x00\x00" + (7).to_bytes(2, "big") + len(param).to_bytes(2, "big") + b"\x00\x00" + param
        r = parse_s7(_tpkt(s7)); it = r["items"][0]
        self.assertEqual((it["db"], it["start"], it["len"], it["area"]), (10, 4, 20, "DB"))
    def test_read_resp(self):
        data = b"\xff\x04" + (32).to_bytes(2, "big") + b"\x41\xcc\x00\x00" + b"\x00" * 0
        data = b"\xff\x04" + (32).to_bytes(2, "big") + struct.pack(">f", 25.5)
        param = b"\x04\x01"
        s7 = b"\x32\x03\x00\x00" + (7).to_bytes(2, "big") + (2).to_bytes(2, "big") + len(data).to_bytes(2, "big") + b"\x00\x00" + param + data
        r = parse_s7(_tpkt(s7)); self.assertAlmostEqual(A.decode("REAL", r["values"][0][1]), 25.5)
    def test_s7plus(self): self.assertEqual(parse_s7(_tpkt(b"\x72\x01\x00\x00"))["status"], "Çözümlenemedi")
    def test_not_s7(self): self.assertIsNone(parse_s7(b"hello"))
    def test_write_validate(self):
        self.assertEqual(W.validate("DB10.DBD4", "REAL", "25.50")[4], struct.pack(">f", 25.5))
        for a, t, v in (("DB10.DBX0.0", "INT", "1"), ("DB10.DBW2", "REAL", "1"), ("DB10.DBW2", "INT", "99999"), ("DB10.DBX0.0", "BOOL", "x")):
            with self.assertRaises(A.AddressError): W.validate(a, t, v)
    def test_reader_has_no_write(self):
        src = open("plc_driver.py", encoding="utf-8").read().split('"""', 2)[2]
        self.assertNotIn("db_write", src); self.assertNotIn("write_area", src)

import socket, threading, tempfile, os
import opcprobe, tagstore

class T3(unittest.TestCase):
    def test_probe_max(self):
        def mk(limit):
            def rd(n):
                if n > limit: raise IOError("range")
            return rd
        self.assertEqual(A.probe_max(mk(15), 99), 15)
        self.assertEqual(A.probe_max(mk(99), 99), 99)
        self.assertEqual(A.probe_max(mk(1), 99), 1)
        def dead(n): raise IOError("down")
        self.assertEqual(A.probe_max(dead, 99), 0)       # DB yok / bağlantı kopuk -> düşürme yok
        self.assertEqual(A.probe_max(mk(5), 0), 0)
    def test_db_addr(self):
        self.assertEqual(A.db_addr(10, "REAL", 4), "DB10.DBD4"); self.assertEqual(A.db_addr(3, "INT", 2), "DB3.DBW2")
        self.assertEqual(A.db_addr(1, "BOOL", 0, 5), "DB1.DBX0.5"); self.assertEqual(A.db_addr(1, "BYTE", 7), "DB1.DBB7")
    def test_opcua_hello(self):
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1); port = srv.getsockname()[1]
        def serve():
            c, _ = srv.accept(); c.recv(1024)
            body = struct.pack("<IIIII", 0, 8192, 8192, 0, 0); c.sendall(b"ACKF" + struct.pack("<I", 8 + len(body)) + body); c.close()
        threading.Thread(target=serve, daemon=True).start()
        r = opcprobe.opcua_hello("127.0.0.1", port); srv.close()
        self.assertTrue(r["ok"]); self.assertEqual(r["kind"], "ACK")
    def test_not_opcua(self):
        srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1); port = srv.getsockname()[1]
        def serve():
            c, _ = srv.accept(); c.recv(1024); c.sendall(b"HTTP/1.1 400 Bad Request\r\n\r\n"); c.close()
        threading.Thread(target=serve, daemon=True).start()
        self.assertFalse(opcprobe.opcua_hello("127.0.0.1", port)["ok"]); srv.close()
    def test_tcp_closed(self): self.assertFalse(opcprobe.tcp_open("127.0.0.1", 1, 0.3))
    def test_tagstore(self):
        p = os.path.join(tempfile.mkdtemp(), "t.json"); s = tagstore.TagStore(p); calls = []; s.listeners.append(lambda: calls.append(1))
        self.assertEqual(s.add([{"address": "DB1.DBD0", "type": "REAL", "source": "x"}, {"address": "DB1.DBD0", "type": "REAL"}]), (1, 1))
        s.set_desc(0, "Sıcaklık"); s2 = tagstore.TagStore(p); self.assertEqual(s2.tags[0]["desc"], "Sıcaklık")
        s.remove([0]); self.assertEqual(s.tags, []); self.assertEqual(len(calls), 2)
