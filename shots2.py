import re, subprocess, time, os, json

PKG = "com.smartlink.smartsplit"
ACT = "com.smartlink.smartsplit.MainActivity"
SHOTS = "shots"
MAX_SHOTS = 24
DEADLINE = time.time() + 780
state = {"n": 0, "labels": []}

def run(args, timeout=25):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        print("TIMEOUT:", " ".join(args), flush=True)
        return None

def shell(*args, timeout=25):
    return run(["adb", "shell"] + list(args), timeout=timeout)

def dump(tag="x"):
    shell("uiautomator", "dump", "/sdcard/ui.xml", timeout=40)
    run(["adb", "pull", "/sdcard/ui.xml", "/tmp/ui.xml"], timeout=30)
    try:
        x = open("/tmp/ui.xml", encoding="utf-8", errors="replace").read()
    except Exception:
        x = ""
    if x.strip():
        open(os.path.join(SHOTS, "ui-%s.xml" % tag), "w", encoding="utf-8").write(x)
    return x

def nodes(x):
    return re.findall(r"<node[^>]*?/?>", x)

def attr(n, name):
    m = re.search(r'%s="([^"]*)"' % name, n)
    return m.group(1) if m else ""

def bounds(n):
    m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
    if not m:
        return None
    a, b, c, d = map(int, m.groups())
    if c - a < 8 or d - b < 8:
        return None
    return (a, b, c, d)

def center(n):
    b = bounds(n)
    return None if not b else ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2)

def tap(p, wait=3.0):
    shell("input", "tap", str(p[0]), str(p[1]))
    time.sleep(wait)

def back(wait=2.0):
    shell("input", "keyevent", "4")
    time.sleep(wait)

def texts(x):
    out = []
    for n in nodes(x):
        t = attr(n, "text").strip() or attr(n, "content-desc").strip()
        if t:
            out.append(t)
    return out

def sig(x):
    return "|".join(sorted(set(texts(x))))

def shot(label):
    state["n"] += 1
    name = "%02d.png" % state["n"]
    r = run(["adb", "exec-out", "screencap", "-p"], timeout=40)
    data = r.stdout.encode("latin-1", "replace") if r else b""
    with open(os.path.join(SHOTS, name), "wb") as f:
        f.write(data)
    state["labels"].append((name, label))
    print("SHOT", name, "|", label, "|", len(data), "bytes", flush=True)
    save_labels()
    return name

def save_labels():
    try:
        with open(os.path.join(SHOTS, "screens.txt"), "w", encoding="utf-8") as f:
            for name, label in state["labels"]:
                f.write("%s | %s\n" % (name, label))
    except Exception:
        pass

def clickable(x):
    out, seen = [], set()
    for n in nodes(x):
        if 'clickable="true"' not in n:
            continue
        t = attr(n, "text").strip() or attr(n, "content-desc").strip()
        cls = attr(n, "class")
        p = center(n)
        if not p or (t, cls, p) in seen:
            continue
        seen.add((t, cls, p))
        out.append({"text": t, "cls": cls, "p": p, "b": bounds(n)})
    return out

def launch():
    shell("am", "force-stop", PKG)
    time.sleep(1)
    r = shell("am", "start", "-n", "%s/%s" % (PKG, ACT), timeout=40)
    out = (r.stdout or "") if r else ""
    if "Starting" not in out and "Warning" not in out:
        print("am start odd, trying monkey", flush=True)
        r = shell("monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1", timeout=40)
        out = (r.stdout or "") if r else ""
    print("START:", " ".join(out.split())[:300], flush=True)
    time.sleep(12)
    diag("after-launch")
    x = dump("launch")
    if not texts(x):
        print("empty screen, retry launch", flush=True)
        shell("monkey", "-p", PKG, "-c", "android.intent.category.LAUNCHER", "1", timeout=40)
        time.sleep(10)
        diag("after-retry")
        x = dump("launch2")
    return x


def diag(tag):
    pid = shell("pidof", PKG, timeout=20)
    print("PID(%s):" % tag, (pid.stdout or "").strip() or "NOT RUNNING", flush=True)
    foc = shell("dumpsys", "window", "windows", timeout=40)
    f = (foc.stdout or "") if foc else ""
    for line in f.splitlines():
        if "mCurrentFocus" in line or "mFocusedApp" in line:
            print("FOCUS:", line.strip()[:200], flush=True)
    r = shell("logcat", "-d", "-t", "600", timeout=40)
    out = (r.stdout or "") if r else ""
    keep = [l for l in out.splitlines() if PKG in l or "FATAL" in l or "ANR" in l or "AndroidRuntime" in l]
    print("LOGCAT(%s) %d lines:" % (tag, len(keep)), flush=True)
    for l in keep[-25:]:
        print("  LC", l[:220], flush=True)

def logcat(tag):
    r = shell("logcat", "-d", "-t", "400", timeout=40)
    out = (r.stdout or "") if r else ""
    open(os.path.join(SHOTS, "logcat-%s.txt" % tag), "w", encoding="utf-8").write(out)
    bad = [l for l in out.splitlines() if "FATAL EXCEPTION" in l or "ANR in" in l]
    for l in bad[:10]:
        print("CRASH:", l[:200], flush=True)
    return bad

def sweep(x, home_sig, prefix, max_targets, nested=False):
    targets = clickable(x)
    print("%s: %d clickable" % (prefix, len(targets)), flush=True)
    for i, t in enumerate(targets[:max_targets]):
        if time.time() > DEADLINE or state["n"] >= MAX_SHOTS:
            return home_sig
        label = "%s > %s" % (prefix, (t["text"] or t["cls"]).split(".")[-1])
        print("tap", t["text"], t["cls"], t["p"], flush=True)
        tap(t["p"], 3.5)
        y = dump("s%d" % i)
        shot(label)
        if nested and t["b"] and t["b"][1] > 0.70 * 720:
            subs = [s for s in clickable(y) if not (s["b"] and s["b"][1] > 0.70 * 720)]
            for j, s in enumerate(subs[:3]):
                if time.time() > DEADLINE or state["n"] >= MAX_SHOTS:
                    break
                tap(s["p"], 3.0)
                shot("%s > %s" % (label, (s["text"] or s["cls"]).split(".")[-1]))
                back(2.0)
        y = dump("a%d" % i)
        tries = 0
        while sig(y) != home_sig and tries < 3 and time.time() < DEADLINE:
            back(2.0)
            y = dump("b%d_%d" % (i, tries))
            tries += 1
        if sig(y) != home_sig:
            print("relaunch", flush=True)
            y = launch()
            home_sig = sig(y)
    return home_sig

def main():
    os.makedirs(SHOTS, exist_ok=True)
    print("sdk:", (shell("getprop", "ro.build.version.sdk").stdout or "").strip(), flush=True)
    shell("settings", "put", "system", "accelerometer_rotation", "0")
    shell("settings", "put", "system", "user_rotation", "1")
    shell("wm", "size", "1280x720")
    shell("wm", "density", "160")
    time.sleep(3)
    x = launch()
    home_sig = sig(x)
    print("HOME:", " ; ".join(texts(x))[:700], flush=True)
    shot("home landscape 1280x720")
    bad = logcat("landscape-start")
    if not texts(x) and bad:
        print("empty + crash, stopping", flush=True)
        return
    home_sig = sweep(x, home_sig, "home", 12, nested=True)
    logcat("landscape-end")

    shell("settings", "put", "system", "user_rotation", "0")
    shell("wm", "size", "reset")
    shell("wm", "density", "reset")
    time.sleep(3)
    x = launch()
    shot("portrait home")
    for i, t in enumerate(clickable(x)[:4]):
        if time.time() > DEADLINE or state["n"] >= MAX_SHOTS:
            break
        tap(t["p"], 3.0)
        shot("portrait > %s" % (t["text"] or t["cls"]).split(".")[-1])
        back(2.0)
    logcat("portrait")
    print("TOTAL", state["n"], flush=True)

try:
    main()
except Exception:
    import traceback
    traceback.print_exc()
save_labels()
print("DONE", flush=True)
