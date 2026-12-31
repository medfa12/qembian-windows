#!/usr/bin/env python3
"""hostbridged over TCP (Windows: no Unix SOCK_SEQPACKET): message borders come from the headers, not from the packets."""
import io, os, socket, sys, threading, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'hostbridge'))
import hbproto as hb
import hostbridged


def port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Tcp(unittest.TestCase):
    def setUp(self):
        self.log = io.StringIO()
        p = port()
        self.d = hostbridged.Daemon('127.0.0.1:%d' % p, 'fake', log=self.log, only=['wlan'])
        self.d.listen()
        self.stop = False
        self.t = threading.Thread(target=self.loop)
        self.t.start()
        self.s = socket.create_connection(('127.0.0.1', p), 5)
        self.buf = bytearray()

    def loop(self):
        while not self.stop:
            self.d.run_once(0.02)

    def tearDown(self):
        self.stop = True
        self.t.join()
        self.s.close()
        for c in list(self.d.conns):
            self.d.drop(c)
        self.d.listener.close()
        self.d.sel.close()

    def msgs(self, n):
        out = []
        while len(out) < n:
            d = self.s.recv(65536)
            self.assertTrue(d, 'closed')
            self.buf += d
            out += [hb.decode(m, from_guest=False) for m in hb.split(self.buf)]
        return out

    def test_only_the_named_services(self):
        self.assertEqual(sorted(self.d.services), ['echo', 'wlan'])

    def test_split_and_joined(self):
        big = os.urandom(hb.MAX_PAYLOAD)
        data = (hb.Msg(hb.OPEN, 1, 1, payload=b'echo').encode() + hb.Msg(hb.REQUEST, 1, 2, 1, payload=b'').encode()
                + hb.Msg(hb.REQUEST, 1, 3, 1, payload=big).encode())
        for i in range(0, 60):					# byte by byte over two borders, then the rest at once
            self.s.sendall(data[i:i + 1])
            time.sleep(0.001)
        self.s.sendall(data[60:])
        r = self.msgs(3)
        self.assertEqual([(m.id, m.status) for m in r], [(1, 0), (2, 0), (3, 0)])
        self.assertEqual(r[2].payload, big)

    def test_impossible_length_drops_the_connection(self):
        self.s.sendall(hb.Msg(hb.REQUEST, 1, 1, 1).encode(declared=hb.MAX_PAYLOAD + 1))
        self.assertEqual(self.s.recv(100), b'')

    def test_wlan_frames_over_udp(self):
        mine, qemu = port(socket.SOCK_DGRAM), port(socket.SOCK_DGRAM)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as q:
            q.bind(('127.0.0.1', qemu))
            q.settimeout(5)
            os.environ['HOSTBRIDGE_WLAN_QEMU'] = 'udp:%d:%d' % (mine, qemu)
            try:
                self.s.sendall(hb.Msg(hb.OPEN, 1, 1, payload=b'wlan').encode())
                self.assertEqual(self.msgs(1)[0].status, 0)
            finally:
                del os.environ['HOSTBRIDGE_WLAN_QEMU']
            con = bytes(6) + bytes([12]) + b'qembian-open'.ljust(32, b'\0') + bytes(1) + bytes(4) + bytes(8) + bytes(2)
            self.s.sendall(hb.Msg(hb.REQUEST, 1, 2, 4, payload=con).encode()
                           + hb.Msg(hb.REQUEST, 1, 3, 8, payload=b'\1').encode())
            self.msgs(3)					# the association response, both replies
            up = b'\xff' * 6 + b'\2' * 6 + b'\x08\x06' + b'question'
            self.s.sendall(hb.Msg(hb.REQUEST, 1, 4, 6, payload=bytes(4) + up).encode())
            self.assertEqual(q.recv(2000), up)
            q.sendto(b'answer frame', ('127.0.0.1', mine))
            m = self.msgs(1)[0]
            self.assertEqual((m.type, m.op, m.payload), (hb.NOTIFY, 0x21, b'answer frame'))


if __name__ == '__main__':
    unittest.main()