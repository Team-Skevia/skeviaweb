"""
The homepage film, drawn flat: an older laptop wakes, its screen grows into the ANVIL window,
and a question gets answered with no internet. Writes the four hero files into ../assets.

  pip install cairocffi   (plus ffmpeg on PATH, and Source Sans 3 installed)
  python flat_film.py                 full render
  python flat_film.py --stills 0,2,6  preview PNGs only
"""
import argparse, math, os, subprocess
import cairocffi as cairo

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, DUR = 1920, 1080, 30, 6.0

def rgb(h): return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4))
FOREST, LINE, DARK = rgb("0c2b1d"), rgb("dfe9e2"), rgb("071a11")
WIN, EDGE, FIELD = rgb("161616"), rgb("2e3a33"), rgb("1f221f")
TEXT, MUTED, GREEN, BUBBLE, LIT = rgb("f1f1f1"), rgb("9aa39d"), rgb("0c6b14"), rgb("123d22"), rgb("41a84b")

def clamp(x): return max(0.0, min(1.0, x))
def seg(t, a, b): return clamp((t - a) / (b - a))
def ease(k): return 4*k**3 if k < .5 else 1 - (-2*k+2)**3/2
def out(k): return 1 - (1-k)**3
def lerp(a, b, k): return a + (b-a)*k

def rrect(c, x, y, w, h, r):
    r = min(r, w/2, h/2)
    c.new_sub_path()
    for cx, cy, a in ((x+w-r, y+r, -90), (x+w-r, y+h-r, 0), (x+r, y+h-r, 90), (x+r, y+r, 180)):
        c.arc(cx, cy, r, math.radians(a), math.radians(a+90))
    c.close_path()

def fill(c, col, a=1.0): c.set_source_rgba(*col, a); c.fill()

def text(c, s, x, y, size, col=TEXT, a=1.0, weight=cairo.FONT_WEIGHT_NORMAL, family="Source Sans 3", center=False):
    c.select_font_face(family, cairo.FONT_SLANT_NORMAL, weight)
    c.set_font_size(size)
    if center: x -= c.text_extents(s)[4] / 2
    c.set_source_rgba(*col, a); c.move_to(x, y); c.show_text(s)

mark = cairo.ImageSurface.create_from_png(os.path.join(HERE, "mark.png") if os.path.exists(os.path.join(HERE, "mark.png"))
                                          else os.path.join(HERE, "..", "assets", "mark.png"))
def draw_mark(c, cx, cy, h, a):
    k = h / mark.get_height()
    c.save(); c.translate(cx - mark.get_width()*k/2, cy - h/2); c.scale(k, k)
    c.set_source_rgba(*LINE, a); c.mask_surface(mark, 0, 0); c.restore()

# screen rectangle on the old laptop, and the window it becomes
S0 = (1000, 318, 540, 354)
S1 = (880, 170, 920, 740)

def laptop(c, a, grow):
    """A thick, square-cornered older laptop in line art."""
    if a <= 0: return
    c.save()
    c.translate(1270, 495); c.scale(1 + .5*grow, 1 + .5*grow); c.translate(-1270, -495)
    c.set_line_width(5); c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_source_rgba(*LINE, a)
    rrect(c, 962, 280, 616, 436, 16); c.stroke()                       # lid, wide bezel
    rrect(c, 990, 716, 70, 20, 5); c.stroke(); rrect(c, 1480, 716, 70, 20, 5); c.stroke()  # hinges
    c.move_to(962, 736); c.line_to(1578, 736); c.line_to(1668, 830); c.line_to(872, 830); c.close_path(); c.stroke()
    rrect(c, 872, 830, 796, 46, 10); c.stroke()                        # deep base
    for i, (y, x0, x1) in enumerate(((752, 978, 1562), (768, 964, 1576), (784, 950, 1590))):
        n = 14 - i % 2
        step = (x1 - x0) / n
        for k in range(n):
            c.move_to(x0 + k*step + 4, y); c.line_to(x0 + (k+1)*step - 6, y)
    c.stroke()
    rrect(c, 1210, 798, 120, 24, 4); c.stroke()                        # small touchpad
    for x in (900, 930, 960):
        rrect(c, x, 846, 20, 12, 2); c.stroke()                        # ports
    c.arc(1630, 852, 5, 0, 7); c.stroke()
    c.restore()

QUESTION = "Make this sound more polite: send me the report today."
REPLY = ["Could you send me the report today", "when you get a chance? Thank you."]

def window(c, x, y, w, h, t, a):
    if a <= 0: return
    c.save(); rrect(c, x, y, w, h, 18); c.clip()
    c.push_group()
    c.set_source_rgb(*WIN); c.paint()
    X, Y = x, y
    text(c, "ANVIL", X+40, Y+60, 34, weight=cairo.FONT_WEIGHT_BOLD)
    # offline badge: a struck-through signal
    bx, by = X+w-250, Y+30
    rrect(c, bx, by, 212, 46, 23); fill(c, FIELD)
    c.set_source_rgb(*MUTED); c.set_line_width(3); c.set_line_cap(cairo.LINE_CAP_ROUND)
    for r in (7, 15):
        c.new_sub_path(); c.arc(bx+36, by+32, r, math.radians(225), math.radians(315)); c.stroke()
    c.arc(bx+36, by+32, 2, 0, 7); c.fill(); c.move_to(bx+24, by+13); c.line_to(bx+48, by+35); c.stroke()
    text(c, "No internet", bx+66, by+31, 26, MUTED)
    c.rectangle(x, y+96, w, 2); fill(c, EDGE)

    sent = seg(t, 3.75, 3.95)
    hello = 1 - seg(t, 3.7, 3.85)
    if hello > 0:
        text(c, "What can I help with?", x+w/2, y+330, 52, TEXT, hello, family="Source Serif 4", center=True)
    if sent > 0:                                    # the question, as a bubble
        c.select_font_face("Source Sans 3"); c.set_font_size(32)
        tw = c.text_extents(QUESTION)[4]
        by = lerp(y+580, y+150, out(sent))
        rrect(c, x+w-40-tw-56, by, tw+56, 76, 24); fill(c, BUBBLE, sent)
        text(c, QUESTION, x+w-68-tw, by+49, 32, TEXT, sent)
    words = " ".join(REPLY).split()
    n = int(seg(t, 4.2, 5.35) * len(words) + 1e-6)
    if t >= 4.0:
        draw_mark(c, x+62, y+302, 42, 1)
        if n == 0:
            c.new_sub_path(); c.arc(x+112, y+302, 8 + 2*math.sin(t*14), 0, 7); fill(c, LIT)
        done = 0
        for i, line in enumerate(REPLY):
            lw = line.split()
            shown = " ".join(lw[:max(0, n - done)]); done += len(lw)
            if shown: text(c, shown, x+106, y+314 + i*56, 42)
    # input box
    iy = y + h - 130
    rrect(c, x+36, iy, w-72, 92, 20); fill(c, FIELD)
    rrect(c, x+36, iy, w-72, 92, 20); c.set_source_rgb(*GREEN); c.set_line_width(3); c.stroke()
    k = seg(t, 2.6, 3.6)
    typed = QUESTION[:int(k*len(QUESTION))] if t < 3.75 else ""
    if typed: text(c, typed, x+68, iy+57, 32)
    else: text(c, "Ask ANVIL anything", x+68, iy+57, 32, MUTED)
    c.select_font_face("Source Sans 3"); c.set_font_size(32)
    cx = x + 68 + (c.text_extents(typed)[4] if typed else 0)
    if t < 3.75 and (k > 0 and k < 1 or int(t*2) % 2 == 0):
        c.rectangle(cx+2, iy+27, 3, 40); fill(c, LIT)
    # send arrow
    c.move_to(x+w-110, iy+30); c.line_to(x+w-70, iy+46); c.line_to(x+w-110, iy+62); c.line_to(x+w-100, iy+46); c.close_path()
    fill(c, LIT if typed else MUTED)
    c.pop_group_to_source(); c.paint_with_alpha(a)
    c.restore()

def frame(c, t):
    c.set_source_rgb(*FOREST); c.paint()
    grow = ease(seg(t, 1.45, 2.45))
    laptop(c, 1 - seg(t, 1.5, 2.1), grow)
    x, y, w, h = (lerp(a, b, grow) for a, b in zip(S0, S1))
    wake = out(seg(t, .55, .95))
    r = lerp(4, 18, grow)
    rrect(c, x, y, w, h, r); fill(c, tuple(lerp(a, b, wake) for a, b in zip(DARK, WIN)))
    splash = wake * (1 - seg(t, 1.5, 1.85))
    if splash > 0:
        draw_mark(c, x+w/2, y+h/2, 120, splash)
    window(c, x, y, w, h, t, seg(t, 1.9, 2.45))
    if grow > 0:
        rrect(c, x, y, w, h, r); c.set_source_rgba(*EDGE, grow); c.set_line_width(2); c.stroke()

ap = argparse.ArgumentParser(); ap.add_argument("--stills", default=""); ap.add_argument("--out", default=os.path.join(HERE, "..", "assets"))
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)
surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
ctx = cairo.Context(surf)

if args.stills:
    for s in args.stills.split(","):
        frame(ctx, float(s)); surf.write_to_png(os.path.join(args.out, f"still_{s}.png"))
else:
    def encoder(name, crf, vf=()):
        return subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
            "-r", str(FPS), "-i", "-", *vf, "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-an", os.path.join(args.out, name)], stdin=subprocess.PIPE)
    def still(name, t):
        frame(ctx, t); surf.flush()
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-i", "-",
            "-frames:v", "1", "-q:v", "3", os.path.join(args.out, name)], input=bytes(surf.get_data()), check=True)
    encs = [encoder("anvil-hero.mp4", 20), encoder("anvil-hero-720.mp4", 22, ("-vf", "scale=1280:-2:flags=lanczos"))]
    for i in range(int(DUR*FPS)):
        frame(ctx, i / FPS); surf.flush(); px = bytes(surf.get_data())
        for e in encs: e.stdin.write(px)
    for e in encs:
        e.stdin.close(); e.wait()
    still("anvil-hero-start.jpg", 0); still("anvil-hero-end.jpg", DUR)
    print("done")
