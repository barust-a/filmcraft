"""The apps' control channel."""
import itertools, json, socket, time

class Control:
    def __init__(self, port, token):
        for _ in range(60):
            try:
                self.sock = socket.create_connection(("127.0.0.1", port)); break
            except OSError:
                time.sleep(0.5)
        self.file = self.sock.makefile("rw"); self.ids = itertools.count(1)
        self("auth", token=token)
    def __call__(self, method, **params):
        i = next(self.ids)
        self.file.write(json.dumps({"id": i, "method": method, "params": params}) + "\n"); self.file.flush()
        while True:
            reply = json.loads(self.file.readline())
            if reply.get("id") == i: break
        if reply.get("error"): raise RuntimeError((method, reply["error"]))
        return reply.get("result")

