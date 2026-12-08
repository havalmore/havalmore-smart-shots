import re, subprocess, time, os, sys, json

PKG = "com.smartlink.smartsplit"
ACT = "com.smartlink.smartsplit.MainActivity"
SHOTS = "shots"
MAX_SHOTS = 26

state = {"n": 0, "labels": []}

def adb(*a, **kw):
    return subprocess.run(["adb"] + list(a), capture_output=True, **kw)

def shell(cmd):
    return subprocess.run(["adb", "shell", "sh", "-c", cmd], capture_output=True, text=True)

def dump(tag="x"):
    shell("uiautomator dump /sdcard/ui.xml >/dev/null 2>&1")
    subprocess.run(["adb", "pull", "/sdcard/ui.xml", "/tmp/ui.xml"], capture_output=True)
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
    if not b:
        return None
    return ((b[0] + b[2]) // 2, (b[1] + b[3]) // 2)

def tap(p, wait=3.0):
    shell("input tap %d %d" % (p[0], p[1]))
    time.sleep(wait)

def back(wait=2.5):
    shell("input keyevent 4")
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
    idx = state["n"]
    name = "%02d.png" % idx
    with open(os.path.join(SHOTS, name), "wb") as f:
        f.write(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True).stdout)
    state["labels"].append((name, label))
    print("SHOT", name, "|", label, flush=True)
    return name

def save_labels():
    with open(os.path.join(SHOTS, "screens.txt"), "w", encoding="utf-8") as f:
        for name, label in state["labels"]:
            f.write("%s | %s\n" % (name, label))

def clickable(x, skip=()):
    out = []
    seen = set()
    for n in nodes(x):
        if 'clickable="true"' not in n:
            continue
        t = attr(n, "text").strip() or attr(n, "content-desc").strip()
        cls = attr(n, "class")
        p = center(n)
        if not p:
            continue
        key = (t, cls, p)
        if key in seen or (t and t in skip):
            continue
        seen.add(key)
        out.append({"text": t, "cls": cls, "p": p, "b": bounds(n)})
    return out

def launch():
    shell("am force-stop %s" % PKG)
    time.sleep(1)
    r = shell("am start -W -n %s/%s" % (PKG, ACT))
    print("START:", (r.stdout or "").replace("\n", " ")[:200], flush=True)
    time.sleep(10)
    return dump("launch")

def crash_check(tag):
    r = shell("logcat -d -t 300")
    out = r.stdout or ""
    open(os.path.join(SHOTS, "logcat-%s.txt" % tag), "w", encoding="utf-8").write(out)
    bad = [l for l in out.splitlines() if ("FATAL EXCEPTION" in l or "ANR in" in l or PKG in l and "Exception" in l)]
    if bad:
        print("CRASH LINES:", len(bad), flush=True)
        for l in bad[:15]:
            print("  ", l[:200], flush=True)
    return bad

def sweep(x, home_sig, label_prefix, max_targets, depth=0):
    targets = clickable(x)
    print("%s targets: %d" % (label_prefix, len(targets)), flush=True)
    for i, t in enumerate(targets[:max_targets]):
        if state["n"] >= MAX_SHOTS:
            return x
        label = "%s > %s" % (label_prefix, (t["text"] or t["cls"]).strip()) if (t["text"] or t["cls"]) else label_prefix
        print("tap", t["text"], t["cls"], t["p"], flush=True)
        tap(t["p"], 3.5)
        y = dump("%s-%d" % (re.sub(r"\W+", "_", label_prefix)[:20], i))
        shot(label)
        if depth == 0 and t["b"] and t["b"][1] > 0.70 * 720 and state["n"] < MAX_SHOTS:
            sub = [s for s in clickable(y) if not (s["b"] and s["b"][1] > 0.70 * 720)]
            for j, s in enumerate(sub[:4]):
                if state["n"] >= MAX_SHOTS:
                    break
                tap(s["p"], 3.0)
                z = dump("sub-%d-%d" % (i, j))
                shot("%s > %s > %s" % (label_prefix, (t["text"] or t["cls"]), (s["text"] or s["cls"])))
                back(2.0)
        # return home
        y = dump("after-%d" % i)
        tries = 0
        while sig(y) != home_sig and tries < 3:
            back(2.0)
            y = dump("back-%d-%d" % (i, tries))
            tries += 1
        if sig(y) != home_sig:
            print("relaunch after", t["text"], flush=True)
            y = launch()
            home_sig = sig(y)
    return x

def main():
    os.makedirs(SHOTS, exist_ok=True)
    print(subprocess.run(["python3", "-V"], capture_output=True, text=True).stdout, flush=True)
    print(shell("getprop ro.build.version.sdk").stdout, flush=True)

    # landscape car-screen pass
    shell("settings put system accelerometer_rotation 0")
    shell("settings put system user_rotation 1")
    shell("wm size 1280x720")
    shell("wm density 160")
    time.sleep(3)

    x = launch()
    home_sig = sig(x)
    print("HOME TEXTS:", " ; ".join(texts(x))[:600], flush=True)
    shot("home (landscape 1280x720)")
    bad = crash_check("landscape")
    if bad and not texts(x):
        print("empty screen + crash", flush=True)
        save_labels()
        return
    x = sweep(x, home_sig, "home", 12)
    save_labels()
    crash_check("landscape-end")

    # portrait reference pass
    shell("settings put system user_rotation 0")
    shell("wm size reset")
    shell("wm density reset")
    time.sleep(3)
    x = launch()
    shot("portrait reference: home")
    for i, t in enumerate(clickable(x)[:4]):
        if state["n"] >= MAX_SHOTS:
            break
        tap(t["p"], 3.0)
        shot("portrait reference: %s" % (t["text"] or t["cls"]))
        back(2.0)
    save_labels()
    crash_check("portrait")
    print("TOTAL SHOTS:", state["n"], flush=True)

try:
    main()
except Exception as e:
    import traceback
    traceback.print_exc()
    try:
        save_labels()
    except Exception:
        pass
print("DONE", flush=True)
