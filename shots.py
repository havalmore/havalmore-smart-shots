import re, subprocess, time, sys, os

SERIAL = "HMS-Y4TB-H34Y-FTB8"

def sh(*a):
    print("+", " ".join(a), flush=True)
    return subprocess.run(a, capture_output=True, text=True)

def dump(tag):
    sh("adb", "shell", "uiautomator", "dump", "/sdcard/ui.xml")
    subprocess.run(["adb", "pull", "/sdcard/ui.xml", "/tmp/ui.xml"], capture_output=True)
    try:
        x = open("/tmp/ui.xml", encoding="utf-8", errors="replace").read()
    except Exception:
        x = ""
    with open("shots/ui-%s.xml" % tag, "w", encoding="utf-8") as f:
        f.write(x)
    return x

def nodes(x):
    return re.findall(r"<node[^>]*>", x)

def center(n):
    m = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
    if not m:
        return None
    a, b, c, d = map(int, m.groups())
    if c <= a or d <= b:
        return None
    return ((a + c) // 2, (b + d) // 2)

def tap(p):
    if p:
        sh("adb", "shell", "input", "tap", str(p[0]), str(p[1]))
        time.sleep(1.5)
    return p

def tap_text(x, needles, need_clickable=False):
    ns = nodes(x)
    for needle in needles:
        for n in ns:
            if needle in n and (not need_clickable or 'clickable="true"' in n):
                p = center(n)
                if p:
                    print("tap text", needle, p, flush=True)
                    return tap(p)
    for needle in needles:
        for n in ns:
            if needle in n:
                p = center(n)
                if p:
                    print("tap text(fallback)", needle, p, flush=True)
                    return tap(p)
    print("NOT FOUND text", needles, flush=True)
    return None

def tap_class(x, cls):
    for n in nodes(x):
        if 'class="%s"' % cls in n:
            p = center(n)
            if p:
                print("tap class", cls, p, flush=True)
                return tap(p)
    print("NOT FOUND class", cls, flush=True)
    return None

def shot(name):
    with open("shots/" + name, "wb") as f:
        f.write(subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True).stdout)
    print("shot", name, os.path.getsize("shots/" + name), flush=True)

os.makedirs("shots", exist_ok=True)
print(sh("python3", "-V").stdout, flush=True)

x = dump("0-home")
print("--- screen text ---", flush=True)
print(" ".join(re.findall(r'text="([^"]+)"', x)), flush=True)

# 1) open activation screen from inside the app
tap_text(x, ["تجربة", "trial", "Trial", "ترخيص"])
time.sleep(8)
shot("2-activation.png")
x = dump("1-activation")
print("--- activation text ---", flush=True)
print(" ".join(re.findall(r'text="([^"]+)"', x)), flush=True)

# 2) type the serial
tap_class(x, "android.widget.EditText")
time.sleep(1)
sh("adb", "shell", "input", "text", SERIAL)
time.sleep(1)
shot("3-serial-typed.png")
x = dump("2-serial")
tap_class(x, "android.widget.Button")
time.sleep(18)
shot("4-activated.png")
x = dump("3-activated")
print("--- after activate text ---", flush=True)
print(" ".join(re.findall(r'text="([^"]+)"', x)), flush=True)

# 3) HUD
tap_text(x, ["عداد السرعة", "العداد", "HUD"])
time.sleep(12)
shot("5-hud.png")
x = dump("4-hud")
print("--- hud text ---", flush=True)
print(" ".join(re.findall(r'text="([^"]+)"', x)), flush=True)
print("DONE", flush=True)
