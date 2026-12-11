"""비 오는 밤 창밖 보케 장면(SVG)을 매번 새로 그린다. 색감(warm/cool/neutral)에 따라 1장 벽 색이 정해진다."""
import random

PALETTES = {
    "warm": (["#F4B860", "#F4B860", "#FFD9A0", "#E36A5C", "#FFE9CF", "#5FA3B5", "#F09A5B"], "#2B2530", "#0D0B10"),
    "cool": (["#5FA3B5", "#4F86C6", "#7FB7D9", "#A9C8E8", "#FFE9CF", "#5FA3B5", "#8E7CC3", "#F4B860"], "#222A3A", "#0A0C12"),
    "neutral": (["#FFE9CF", "#E8E2D6", "#C9C3B8", "#F4B860", "#5FA3B5", "#B8B0C8", "#FFE9CF"], "#28272B", "#0C0C0E"),
}


def make(mode, seed):
    rnd = random.Random(seed)
    cols, c0, c1 = PALETTES[mode]
    W, H = 922, 1060
    out = [f'<svg aria-hidden="true" width="{W}" height="{H}" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" '
           f'style="position: absolute; inset: 0; width: 100%; height: 100%">',
           f'<defs><radialGradient id="vg" cx="{rnd.randint(40, 65)}%" cy="58%" r="75%"><stop offset="0" stop-color="{c0}"/>'
           f'<stop offset="1" stop-color="{c1}"/></radialGradient>'
           '<filter id="b1" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="26"/></filter>'
           '<filter id="b2" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="9"/></filter>'
           '<filter id="b3"><feGaussianBlur stdDeviation="1.2"/></filter></defs>',
           f'<rect width="{W}" height="{H}" fill="url(#vg)"/>', '<g filter="url(#b1)">']
    top = rnd.randint(300, 440)
    for _ in range(rnd.randint(22, 30)):
        out.append(f'<circle cx="{rnd.uniform(0, W):.0f}" cy="{rnd.uniform(top, H - 30):.0f}" r="{rnd.uniform(40, 95):.0f}" '
                   f'fill="{rnd.choice(cols)}" opacity="{rnd.uniform(0.25, 0.6):.2f}"/>')
    out.append('</g><g filter="url(#b2)">')
    for _ in range(rnd.randint(28, 38)):
        out.append(f'<circle cx="{rnd.uniform(0, W):.0f}" cy="{rnd.uniform(top - 80, H - 60):.0f}" r="{rnd.uniform(10, 30):.0f}" '
                   f'fill="{rnd.choice(cols)}" opacity="{rnd.uniform(0.35, 0.8):.2f}"/>')
    out.append('</g><g filter="url(#b3)">')
    for _ in range(rnd.randint(120, 170)):
        r = rnd.uniform(2, 7)
        out.append(f'<ellipse cx="{rnd.uniform(0, W):.0f}" cy="{rnd.uniform(0, H):.0f}" rx="{r:.1f}" ry="{r * 1.15:.1f}" fill="#FFFFFF" '
                   'fill-opacity="0.07" stroke="#FFFFFF" stroke-opacity="0.22" stroke-width="1"/>')
    for _ in range(rnd.randint(10, 16)):
        x, y, L = rnd.uniform(10, W - 10), rnd.uniform(0, 700), rnd.uniform(60, 200)
        out.append(f'<path d="M{x:.0f} {y:.0f} q{rnd.uniform(-6, 6):.0f} {L / 2:.0f} {rnd.uniform(-4, 4):.0f} {L:.0f}" stroke="#FFFFFF" '
                   'stroke-opacity="0.13" stroke-width="2.4" fill="none" stroke-linecap="round"/>')
    out.append('</g></svg>')
    return "".join(out)
