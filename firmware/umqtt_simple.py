import usocket as socket
import ustruct as struct


class MQTTException(Exception):
    pass


class MQTTClient:
    def __init__(self, client_id, server, port=0, user=None, password=None,
                 keepalive=0, ssl=False, ssl_params={}):
        if port == 0:
            port = 8883 if ssl else 1883
        self.client_id = client_id
        self.sock = None
        self.server = server
        self.port = port
        self.ssl = ssl
        self.ssl_params = ssl_params
        self.pid = 0
        self.cb = None
        self.user = user
        self.pswd = password
        self.keepalive = keepalive
        self.lw_topic = None
        self.lw_msg = None
        self.lw_qos = 0
        self.lw_retain = False

    def _send_str(self, s):
        self.sock.write(struct.pack("!H", len(s)))
        self.sock.write(s)

    def _recv_len(self):
        n = 0
        sh = 0
        while True:
            b = self.sock.read(1)[0]
            n |= (b & 0x7F) << sh
            if not (b & 0x80):
                return n
            sh += 7

    def set_callback(self, f):
        self.cb = f

    def set_last_will(self, topic, msg, retain=False, qos=0):
        assert 0 <= qos <= 2
        assert topic
        self.lw_topic = topic
        self.lw_msg = msg
        self.lw_qos = qos
        self.lw_retain = retain

    def connect(self, clean_session=True):
        self.sock = socket.socket()
        addr = socket.getaddrinfo(self.server, self.port)[0][-1]
        self.sock.connect(addr)

        if self.ssl:
            import ussl
            self.sock = ussl.wrap_socket(self.sock, **self.ssl_params)

        msg = bytearray(12)
        msg[0] = 0x10
        msg[1] = 10 + 2 + len(self.client_id)
        msg[2] = 0
        msg[3] = 4
        msg[4] = ord("M")
        msg[5] = ord("Q")
        msg[6] = ord("T")
        msg[7] = ord("T")
        msg[8] = 4
        msg[9] = clean_session << 1

        if self.user is not None:
            msg[9] |= 0xC0
            msg[1] += 2 + len(self.user) + 2 + len(self.pswd)

        if self.keepalive:
            assert self.keepalive < 65536
        msg[10] = self.keepalive >> 8
        msg[11] = self.keepalive & 0x00FF

        if self.lw_topic:
            msg[1] += 2 + len(self.lw_topic) + 2 + len(self.lw_msg)
            msg[9] |= 0x4 | (self.lw_qos & 0x1) << 3 | (self.lw_qos & 0x2) << 3
            msg[9] |= self.lw_retain << 5

        self.sock.write(msg)
        self._send_str(self.client_id)

        if self.lw_topic:
            self._send_str(self.lw_topic)
            self._send_str(self.lw_msg)

        if self.user is not None:
            self._send_str(self.user)
            self._send_str(self.pswd)

        resp = self.sock.read(4)
        if resp[0] != 0x20 or resp[1] != 0x02:
            raise MQTTException(resp)
        if resp[3] != 0:
            raise MQTTException(resp[3])
        return resp[2] & 1

    def disconnect(self):
        self.sock.write(b"\xe0\0")
        self.sock.close()

    def ping(self):
        self.sock.write(b"\xc0\0")

    def publish(self, topic, msg, retain=False, qos=0):
        pkt = bytearray(b"\x30\0\0\0")
        pkt[0] |= qos << 1 | retain
        sz = 2 + len(topic) + len(msg)
        if qos > 0:
            sz += 2

        i = 1
        while sz > 0x7F:
            pkt[i] = (sz & 0x7F) | 0x80
            sz >>= 7
            i += 1
        pkt[i] = sz

        self.sock.write(pkt, i + 1)
        self._send_str(topic)

        if qos > 0:
            self.pid += 1
            pid = self.pid
            struct.pack_into("!H", pkt, 0, pid)
            self.sock.write(pkt, 2)

        self.sock.write(msg)

    def subscribe(self, topic, qos=0):
        if self.cb is None:
            raise MQTTException("Callback is not set")

        pkt = bytearray(b"\x82\0\0\0")
        self.pid += 1
        pkt[1] = 2 + 2 + len(topic) + 1
        pkt[2] = self.pid >> 8
        pkt[3] = self.pid & 0xFF

        self.sock.write(pkt)
        self._send_str(topic)
        self.sock.write(bytes([qos]))

        while True:
            op = self.wait_msg()
            if op == 0x90:
                resp = self.sock.read(4)
                if resp[3] == 0x80:
                    raise MQTTException(resp[3])
                return

    def wait_msg(self):
        res = self.sock.read(1)
        self.sock.setblocking(True)

        if res is None:
            return None
        if res == b"":
            raise OSError(-1)

        if res == b"\xd0":
            sz = self.sock.read(1)[0]
            if sz != 0:
                raise MQTTException("Invalid PINGRESP")
            return None

        op = res[0]

        if op & 0xF0 != 0x30:
            return op

        sz = self._recv_len()
        topic_len = self.sock.read(2)
        topic_len = (topic_len[0] << 8) | topic_len[1]
        topic = self.sock.read(topic_len)
        sz -= topic_len + 2

        if op & 6:
            pid = self.sock.read(2)
            sz -= 2

        msg = self.sock.read(sz)

        if self.cb:
            self.cb(topic, msg)

        if op & 6 == 2:
            pkt = bytearray(b"\x40\x02\0\0")
            pkt[2] = pid[0]
            pkt[3] = pid[1]
            self.sock.write(pkt)

        return op

    def check_msg(self):
        self.sock.setblocking(False)
        try:
            return self.wait_msg()
        except OSError:
            return None
