#!/usr/bin/env python3
"""Pingo: widget em liquid glass que acompanha o ditado do OpenWhispr (F9).

Uso: pingo.py              roda o widget
     pingo.py --demo DIR   passa por todos os estados e salva um PNG de cada em DIR
     pingo.py --test       confere a lógica de transição
"""
import array, fcntl, math, os, subprocess, sys, threading, wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "pingo"
RECORDING = ("preparing", "recording")


def transition(old, new):
    """Estado do OpenWhispr antes/depois -> (visual, som). None = nada muda."""
    if old == new or (old in RECORDING and new in RECORDING):
        return None, None
    if new in RECORDING:
        return "listening", "start"
    sound = "stop" if old in RECORDING else None
    if new == "processing":
        return "processing", sound
    return ("done" if old == "processing" else "idle"), sound


# graves no centro, agudos nas pontas: desenho de equalizador
FREQS = [170, 240, 330, 440, 570, 720, 900, 1150, 1500, 2000, 2700, 3600]
ORDER = [10, 8, 6, 4, 2, 0, 1, 3, 5, 7, 9, 11]


def bands(pcm, rate=16000):
    """Energia (0..1) de cada faixa de frequência, via Goertzel."""
    out = []
    for f in FREQS:
        k = 2 * math.cos(2 * math.pi * f / rate)
        a = b = 0.0
        for x in pcm:
            a, b = x + k * a - b, a
        amp = math.sqrt(max(0.0, a * a + b * b - k * a * b)) * 2 / max(1, len(pcm)) / 32768
        out.append(min(1.0, (amp * 14 * (1 + f / 900)) ** 0.7))  # agudos têm menos energia na voz
    return [round(out[i], 3) for i in ORDER]


def drop(path, f0, f1, length, rate=44100):
    """Gota d'água: senoide que sobe de tom e decai rápido, mais um respingo menor."""
    samples = array.array("h", [0]) * int(rate * (length + 0.09))
    for start, dur, gain, mult in ((0.0, length, 0.55, 1.0), (0.085, length * 0.5, 0.18, 1.7)):
        phase = 0.0
        for i in range(int(rate * dur)):
            t = i / rate
            freq = (f0 + (f1 - f0) * (t / dur) ** 2) * mult
            phase += 2 * math.pi * freq / rate
            env = min(1.0, t / 0.003) * math.exp(-5.5 * t / dur) * min(1.0, (dur - t) / 0.01)
            n = int(start * rate) + i
            if n < len(samples):
                samples[n] += int(32767 * gain * env * math.sin(phase))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())


def main(demo_dir=None):
    os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")  # janela transparente em GPU NVIDIA
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("WebKit2", "4.1")
    gi.require_version("GdkX11", "3.0")
    from gi.repository import Gdk, GdkX11, Gio, GLib, Gtk, WebKit2
    import cairo

    CACHE.mkdir(parents=True, exist_ok=True)
    if not demo_dir:  # uma instância só
        lock = open(CACHE / "lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return print("Pingo já está aberto")
    sounds = {"start": CACHE / "start.wav", "stop": CACHE / "stop.wav"}
    drop(sounds["start"], 520, 1500, 0.11)
    drop(sounds["stop"], 380, 1050, 0.16)

    scale = 0.55  # tamanho do widget
    width, height, margin = round(320 * scale), round(180 * scale), 0
    win = Gtk.Window(title="Pingo", decorated=False, resizable=False)
    win.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
    for setter in (win.set_keep_above, win.set_skip_taskbar_hint, win.set_skip_pager_hint):
        setter(True)
    win.set_accept_focus(False)
    win.set_focus_on_map(False)
    win.stick()
    win.set_size_request(width, height)
    win.set_app_paintable(True)
    visual = win.get_screen().get_rgba_visual()
    if visual:
        win.set_visual(visual)

    view = WebKit2.WebView()
    view.set_background_color(Gdk.RGBA(0, 0, 0, 0))
    view.set_zoom_level(scale)
    win.add(view)

    def place(*_):
        display = Gdk.Display.get_default()
        area = (display.get_primary_monitor() or display.get_monitor(0)).get_workarea()
        win.move(area.x + (area.width - width) // 2, area.y + area.height - height - margin)

    def click_through(*_):
        win.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

    win.connect("realize", click_through)
    win.get_screen().connect("monitors-changed", place)
    win.connect("destroy", Gtk.main_quit)

    def js(code):
        view.evaluate_javascript(code, -1, None, None, None, None, None)

    mic = {"proc": None}

    def listen_levels():
        """Volume do microfone para as barras; o áudio não é salvo."""
        proc = subprocess.Popen(
            ["arecord", "-q", "-t", "raw", "-f", "S16_LE", "-r", "16000", "-c", "1", "--buffer-time=100000", "-"],
            stdout=subprocess.PIPE)
        mic["proc"] = proc

        def pump():
            while chunk := proc.stdout.read(1600):  # 50 ms
                pcm = array.array("h", chunk[: len(chunk) // 2 * 2])
                rms = math.sqrt(sum(s * s for s in pcm) / max(1, len(pcm))) / 32768
                # ponytail: piso fixo para o ruído ambiente; calibrar sozinho se mudar de microfone
                v = min(1.0, max(0.0, rms - 0.025) * 11)
                gate = min(1.0, v * 3)
                GLib.idle_add(js, f"level({v:.3f}, {[round(b * gate, 3) for b in bands(pcm)]})")

        threading.Thread(target=pump, daemon=True).start()

    def stop_levels():
        if mic["proc"]:
            mic["proc"].terminate()
            mic["proc"].wait()
            mic["proc"] = None

    hidden = {}  # id da janela -> GdkWindow do indicador do OpenWhispr

    def hide_openwhispr(visible=False):
        """Deixa o indicador do OpenWhispr invisível e sem capturar cliques (reversível)."""
        ids = subprocess.run(
            ["xdotool", "search", "--name", "^Voice Recorder$"], capture_output=True, text=True).stdout.split()
        for wid in ids:
            cls = subprocess.run(["xprop", "-id", wid, "WM_CLASS"], capture_output=True, text=True).stdout
            if "open-whispr" not in cls:
                continue
            subprocess.run(["xprop", "-id", wid, "-f", "_NET_WM_WINDOW_OPACITY", "32c",
                            "-set", "_NET_WM_WINDOW_OPACITY", "0xffffffff" if visible else "0"])
            other = hidden.get(wid) or GdkX11.X11Window.foreign_new_for_display(
                Gdk.Display.get_default(), int(wid))
            if other:
                hidden[wid] = other
                size = cairo.RectangleInt(0, 0, other.get_width(), other.get_height())
                other.input_shape_combine_region(cairo.Region(size) if visible else cairo.Region(), 0, 0)
                Gdk.Display.get_default().flush()
        return True

    state = {"raw": "idle", "timer": 0}

    def back_to_idle():
        state["timer"] = 0
        js("show('idle')")
        return False

    def apply(new):
        look, sound = transition(state["raw"], new)
        state["raw"] = new
        if sound:
            subprocess.Popen(["pw-play", str(sounds[sound])])
        if not look:
            return
        if state["timer"]:
            GLib.source_remove(state["timer"])
            state["timer"] = 0
        js(f"show('{look}')")
        if look == "listening" and not demo_dir:
            listen_levels()
        else:
            stop_levels()
        if look == "done":
            state["timer"] = GLib.timeout_add(1200, back_to_idle)

    bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def poll():
        try:
            reply = bus.call_sync(
                "com.openwhispr.App", "/com/openwhispr/App", "com.openwhispr.App", "GetStatus",
                None, None, Gio.DBusCallFlags.NO_AUTO_START, 200, None)
            apply(reply.unpack()[0])
        except GLib.Error:  # OpenWhispr fechado: widget fica parado
            apply("idle")
        return True

    def run_demo():
        steps = ["idle", "recording", "processing", "idle"]
        names = ["parado", "ouvindo", "processando", "concluido"]

        def step(i):
            if i == len(steps):
                Gtk.main_quit()
                return False
            apply(steps[i])
            if i == 1:
                js("level(0.8)")

            def shot():
                def saved(v, result, _):
                    v.get_snapshot_finish(result).write_to_png(f"{demo_dir}/{names[i]}.png")
                    step(i + 1)
                view.get_snapshot(WebKit2.SnapshotRegion.VISIBLE,
                                  WebKit2.SnapshotOptions.TRANSPARENT_BACKGROUND, None, saved, None)
                return False

            GLib.timeout_add(700, shot)
            return False

        step(0)

    def loaded(_, event):
        if event == WebKit2.LoadEvent.FINISHED:
            if demo_dir:
                run_demo()
            else:
                hide_openwhispr()
                GLib.timeout_add(80, poll)
                GLib.timeout_add(1000, hide_openwhispr)  # o OpenWhispr pode recriar a janela

    view.connect("load-changed", loaded)
    view.load_uri((HERE / "widget.html").as_uri())
    place()
    win.show_all()
    place()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 15, Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, 2, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        stop_levels()
        if not demo_dir:
            hide_openwhispr(visible=True)


def test():
    assert transition("idle", "preparing") == ("listening", "start")
    assert transition("preparing", "recording") == (None, None)
    assert transition("recording", "processing") == ("processing", "stop")
    assert transition("processing", "idle") == ("done", None)
    assert transition("recording", "idle") == ("idle", "stop")
    assert transition("idle", "idle") == (None, None)
    tone = [int(20000 * math.sin(2 * math.pi * 330 * i / 16000)) for i in range(800)]
    loud = bands(tone)
    assert loud[ORDER.index(2)] == max(loud) > 0.5 and loud[ORDER.index(11)] < 0.2
    assert bands([0] * 800) == [0.0] * 12
    print("ok")


if __name__ == "__main__":
    if "--test" in sys.argv:
        test()
    elif "--demo" in sys.argv:
        main(sys.argv[sys.argv.index("--demo") + 1])
    else:
        main()
