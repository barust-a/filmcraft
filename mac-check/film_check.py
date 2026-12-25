"""Checks FilmCraft #6885, #6776 and #7093 in the real app. Usage: film_check.py APP CLI FOLDER [PORT]

It starts APP itself with its own HOME in FOLDER, and stops only that process. All input goes through the app's own control channel."""
import json, math, os, secrets, struct, subprocess, sys, threading, time, wave
from control import Control

app_path, cli, folder = sys.argv[1:4]; port = int(sys.argv[4]) if len(sys.argv) > 4 else 9886
token = secrets.token_hex(32); os.makedirs(f"{folder}/home", exist_ok=True)
env = {**os.environ, "HOME": f"{folder}/home", "FILMCRAFT_CONTROL_TOKEN": token}
pause = lambda s=0.8: time.sleep(s)

class App:
    def __init__(self):
        self.p = subprocess.Popen([app_path, "--control", str(port)], env=env, stdout=subprocess.DEVNULL, stderr=open(f"{folder}/app.log", "a")); self.c = Control(port, token); pause(5)
        self.c("ui.key", key="Escape"); pause()
    def ex(self, command, **p): return self.c("engine.execute", command=command, params=p)
    def shot(self, name): self.c("ui.screenshot", path=f"{folder}/{name}.png")
    def stop(self):
        if self.p.poll() is None: self.p.kill()
        self.p.wait(20)

class Mcp:
    """filmcraft-cli as an AI client starts it, connected to the running app."""
    def __init__(self):
        self.p = subprocess.Popen([cli, "mcp", "--bridge", f"127.0.0.1:{port}"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.n = 0; self.ask("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "check", "version": "1"}); self.send({"method": "notifications/initialized"})
    def send(self, m): self.p.stdin.write(json.dumps({"jsonrpc": "2.0", **m}) + "\n"); self.p.stdin.flush()
    def ask(self, method, **params):
        self.n += 1; self.send({"id": self.n, "method": method, "params": params})
        while True:
            reply = json.loads(self.p.stdout.readline())
            if reply.get("id") == self.n: return reply
    def run(self, command, **params):
        r = self.ask("tools/call", name="command_run", arguments={"id": command, "params": params}).get("result") or {}
        return r.get("isError", False), " ".join(x.get("text", "") for x in r.get("content", []))
    def close(self): self.p.stdin.close(); self.p.wait(20)

def span(app, clip):
    tracks = app.ex("sequence.inspect")["video"]
    item = next(i for t in tracks for i in t["items"] if i.get("clip") == clip or i.get("id") == clip); return item["start"], item["end"]

def trim():
    """Drags the Out edge of a 5 s item to about twice its length, for each kind of media with no end."""
    result = {}
    for kind in ("file.newTransparentVideo", "file.newColorMatte", "file.newAdjustmentLayer"):
        app.ex("file.newProject"); app.ex("file.newSequence"); extra = {"color": "#2f7fd0"} if "Color" in kind else {}
        item = app.ex(kind, **extra)["item"]; clip = app.ex("timeline.place", item=item, track="V1", seconds=0.0)["clips"][0]
        app.ex("edit.deselectAll"); app.c("ui.set", timeline={"pps": 60, "scroll": 0}); pause(1.2); name = kind.split(".new")[1]
        start, end = span(app, clip); app.shot(f"trim-{name}-1-before"); at = app.c("ui.timeline.locate", clip=clip, edge="Out")
        x, y = at["x"] - 3, at["y"]
        app.c("ui.drag", **{"from": {"x": x, "y": y}, "to": {"x": x + 300, "y": y}, "steps": 40, "hold": True}); pause(); app.shot(f"trim-{name}-2-dragging")
        app.c("ui.release"); pause(1.2); app.shot(f"trim-{name}-3-after"); s2, e2 = span(app, clip); app.ex("edit.undo"); undone = span(app, clip)
        result[name] = {"length": round((e2 - s2) / (end - start), 2), "undo gives the old length back": undone == (start, end)}
    return all(r["length"] > 1.8 and r["undo gives the old length back"] for r in result.values()), result

def song(path, seconds=2100):
    second = bytes(int(128 + 60 * math.sin(i * math.tau * 220 / 8000)) for i in range(8000))
    with wave.open(path, "wb") as w: w.setnchannels(1); w.setsampwidth(1); w.setframerate(8000); w.writeframes(second * seconds)

def transcript():
    """A 5,000 word transcript from a file, over MCP into the open window."""
    app.ex("file.newProject"); song(f"{folder}/song.wav"); 
    item = app.ex("file.import", paths=[f"{folder}/song.wav"])["items"][0]; app.ex("file.newSequence"); app.ex("timeline.place", item=item, track="A1", seconds=0.0)
    second = 254016000000; line = "the river keeps the time and we keep walking under morning light until the city sings.".split()
    words = [{"text": line[i % len(line)], "start": int(i * 0.4 * second), "end": int((i * 0.4 + 0.35) * second)} for i in range(5000)]
    json.dump({"language": "en", "words": words}, open(f"{folder}/lyrics.json", "w")); m = Mcp(); refused = {}
    for title, p in {"missing": {"path": f"{folder}/none.json"}, "both": {"path": f"{folder}/lyrics.json", "transcript": {"words": []}}}.items(): refused[title] = m.run("transcript.set", item=item, **p)
    done = m.run("transcript.set", item=item, path=f"{folder}/lyrics.json"); m.close()
    got = len(app.ex("transcript.inspect")["words"]); app.c("ui.panel.show", panel="Text"); pause(1.5); tab = next(e for e in app.c("ui.elements", prefix="") if e.get("label") == "Transcript"); app.c("ui.click", x=tab["rect"][0] + 10, y=tab["rect"][1] + tab["rect"][3] / 2); pause(2); app.shot("transcript")
    app.ex("edit.undo"); after = len(app.ex("transcript.inspect").get("words") or [])
    return not done[0] and got > 4900 and after == 0 and all(r[0] for r in refused.values()), {"answer": done[1][:120], "words": got, "after undo": after, "refused": {k: v[1][:140] for k, v in refused.items()}}

def export(kill_after):
    """Exports the demo project over MCP with wait, and kills this script's own app after `kill_after` seconds."""
    global app
    app.c = Control(port, token)  # the app closes a connection that was idle during the last export
    app.ex("file.openDemoProject"); pause(3); out = f"{folder}/export-{'lost' if kill_after else 'whole'}.mp4"; m = Mcp(); answer = []
    call = threading.Thread(target=lambda: answer.append(m.run("file.exportMedia", path=out, format="h264", width=3840 if kill_after else 640, height=2160 if kill_after else 360, hardwareEncoding="off", wait=True))); began = time.time(); call.start()
    if kill_after:
        time.sleep(kill_after); busy = call.is_alive(); app.stop()
    call.join(600); m.close(); took = round(time.time() - began, 1); size = os.path.getsize(out) if os.path.exists(out) else None
    info = {"error": answer[0][0], "answer": answer[0][1][:400], "seconds": took, "file size": size}
    if kill_after: info["was exporting when killed"] = busy; app = App(); return answer[0][0] and busy, info
    return not answer[0][0] and bool(size), info

app, failed = App(), 0
only = sys.argv[5] if len(sys.argv) > 5 else ""
for title, check in [("6885 trim", trim), ("6776 transcript", transcript), ("7093 whole export", lambda: export(0)), ("7093 app killed", lambda: export(3))]:
    if only not in title: continue
    try: ok, info = check()
    except Exception as e: ok, info = False, repr(e)[:500]
    failed += not ok
    print("OK  " if ok else "FAIL", title, json.dumps(info, ensure_ascii=False), flush=True)
app.stop(); print("failed:", failed)
