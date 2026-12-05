"""Generate the editable diagram sources (HTML with inline SVG, diagram-design format).

Run: python docs/assets/src/build.py   then export with diagram-design's export_svg.py --system-fonts.
"""
from pathlib import Path

PAPER, INK, MUTED, SOFT, ACCENT = "#fbfaf7", "#1f2328", "#4b5563", "#5b6472", "#b4441d"
RULE = "rgba(31,35,40,0.12)"
SANS = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
SERIF = "Georgia, 'Times New Roman', serif"

STYLES = {  # fill, stroke, tag stroke, tag text, dash
    "focal": ("rgba(180,68,29,0.07)", ACCENT, "rgba(180,68,29,0.5)", ACCENT, None),
    "session": ("#ffffff", INK, "rgba(31,35,40,0.4)", INK, None),
    "store": ("rgba(31,35,40,0.05)", MUTED, "rgba(75,85,99,0.5)", MUTED, None),
    "ext": ("rgba(75,85,99,0.08)", SOFT, "rgba(91,100,114,0.45)", SOFT, None),
    "optional": ("#ffffff", SOFT, "rgba(91,100,114,0.45)", SOFT, "4,3"),
}


def node(x, y, w, h, tag, name, sub, kind, stack=False):
    fill, stroke, tag_stroke, tag_text, dash = STYLES[kind]
    d = f' stroke-dasharray="{dash}"' if dash else ""
    tw = 10 + len(tag) * 6.6
    out = []
    if stack:
        out.append(f'<rect x="{x+6}" y="{y-6}" width="{w}" height="{h}" rx="6" fill="{PAPER}" stroke="{stroke}" stroke-width="1" opacity="0.55"/>')
    out += [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}"/>',
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1"{d}/>',
        f'<rect x="{x+8}" y="{y+8}" width="{tw}" height="14" rx="2" fill="none" stroke="{tag_stroke}" stroke-width="0.8"/>',
        f'<text x="{x+8+tw/2}" y="{y+18.2}" fill="{tag_text}" font-size="8.8" font-family="{MONO}" text-anchor="middle" letter-spacing="0.08em">{tag}</text>',
        f'<text x="{x+w/2}" y="{y+h/2+6}" fill="{INK}" font-size="15" font-weight="600" font-family="{SANS}" text-anchor="middle">{name}</text>',
        f'<text x="{x+w/2}" y="{y+h/2+22}" fill="{MUTED}" font-size="11.2" font-family="{MONO}" text-anchor="middle">{sub}</text>',
    ]
    return "\n".join(out)


def arrow(d, kind="flow"):
    color, width, dash, marker = {
        "flow": (MUTED, 1.2, "", "arrow"),
        "accent": (ACCENT, 1.5, "", "arrow-accent"),
        "return": (MUTED, 1.1, ' stroke-dasharray="5,4"', "arrow"),
    }[kind]
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{dash} marker-end="url(#{marker})"/>'


def label(cx, cy, text, color=MUTED):
    w = round(len(text) * 10 * 0.64 + 12)
    w += (4 - w % 4) % 4
    return (f'<rect x="{cx-w/2}" y="{cy-8}" width="{w}" height="16" rx="2" fill="{PAPER}"/>'
            f'<text x="{cx}" y="{cy+3.5}" fill="{color}" font-size="10" font-family="{MONO}" text-anchor="middle" letter-spacing="0.06em">{text}</text>')


def zone(x, y, w, h, text):
    lw = len(text) * 9 * 0.62 + 16 + len(text) * 1.2
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="rgba(31,35,40,0.025)" stroke="rgba(31,35,40,0.14)" stroke-width="0.8"/>'
            f'<rect x="{x+16}" y="{y-7}" width="{lw:.0f}" height="14" rx="2" fill="{PAPER}"/>'
            f'<text x="{x+24}" y="{y+3}" fill="{SOFT}" font-size="9" font-family="{MONO}" letter-spacing="0.14em">{text}</text>')


def legend(y, items):
    out = [f'<line x1="32" y1="{y}" x2="944" y2="{y}" stroke="{RULE}" stroke-width="0.8"/>']
    x = 32
    for kind, text in items:
        if kind in STYLES:
            fill, stroke, _, _, dash = STYLES[kind]
            d = f' stroke-dasharray="{dash}"' if dash else ""
            out.append(f'<rect x="{x}" y="{y+16}" width="16" height="11" rx="2" fill="{fill}" stroke="{stroke}" stroke-width="1"{d}/>')
        else:
            out.append(arrow(f"M {x},{y+21.5} H {x+24}", kind))
        out.append(f'<text x="{x+30}" y="{y+25}" fill="{MUTED}" font-size="11" font-family="{SANS}">{text}</text>')
        x += 40 + len(text) * 6.1
    return "\n".join(out)


def page(slug, title, desc, width, height, body):
    defs = "".join(
        f'<marker id="{mid}" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="{c}"/></marker>'
        for mid, c in (("arrow", MUTED), ("arrow-accent", ACCENT)))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<!-- diagram-design font source: system -->
<title>{title}</title>
<style>
  body {{ margin: 0; padding: 2rem; background: {PAPER}; color: {INK}; font-family: {SANS}; }}
  .wrap {{ overflow-x: auto; }}
  svg {{ display: block; width: 100%; min-width: {width}px; }}
</style>
</head>
<body>
<div class="wrap">
<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="{slug}-title {slug}-desc">
<title id="{slug}-title">{title}</title>
<desc id="{slug}-desc">{desc}</desc>
<defs>{defs}</defs>
<rect width="100%" height="100%" fill="{PAPER}"/>
{body}
</svg>
</div>
</body>
</html>
"""


def architecture():
    b = [zone(268, 40, 216, 288, "RESEARCH TEAM")]
    # arrows first
    b += [
        arrow("M 168,268 H 288"),                                   # operator -> main
        arrow("M 364,232 V 144"),                                   # main -> researchers
        arrow("M 388,144 V 232", "return"),                         # researchers -> main
        arrow("M 464,256 H 584", "accent"),                         # main -> verifier
        arrow("M 584,280 H 464", "return"),                         # verifier -> main
        arrow("M 464,108 H 800"),                                   # researchers -> tools
        arrow("M 760,268 H 864 Q 872,268 872,260 V 144"),           # verifier -> tools
        arrow("M 376,304 V 416"),                                   # main -> repo
        arrow("M 672,304 V 416"),                                   # verifier -> repo
        arrow("M 288,452 H 168"),                                   # repo -> dashboard
        arrow("M 800,452 H 688", "return"),                         # lean -> repo
    ]
    b += [
        label(228, 254, "GOAL · BUDGET"),
        label(328, 188, "QUESTION"),
        label(424, 188, "RESULT"),
        label(524, 242, "FROZEN PROOF", ACCENT),
        label(524, 294, "VERDICT"),
        label(632, 94, "SEARCH · RUN"),
        label(916, 200, "RECOMPUTE"),
        label(416, 360, "CONTEXT.MD"),
        label(724, 360, "PINNED REVIEW"),
        label(228, 438, "REPORTS"),
        label(744, 438, "SIGNED CERT"),
    ]
    b += [
        node(32, 232, 136, 72, "YOU", "Operator", "via Lab Assistant", "ext"),
        node(288, 232, 176, 72, "LEAD", "Main", "strategy · CONTEXT.md", "session"),
        node(288, 72, 176, 72, "×2", "Researchers", "prove · search · compute", "session"),
        node(584, 232, 176, 72, "REVIEW", "Verifier", "Pass · Gaps · Fail", "focal"),
        node(800, 72, 144, 72, "TOOLS", "Tools", "literature · Python", "ext"),
        node(288, 416, 400, 72, "GIT", "Project repository", "PROBLEM · CONTEXT · knowledge/ · proofs/ · events/", "store"),
        node(32, 416, 136, 72, "WEB", "Dashboard", "read-only", "ext"),
        node(800, 416, 144, 72, "OPTIONAL", "Lean verifier", "independent host", "optional"),
    ]
    b.append(legend(516, [("focal", "Independent review"), ("session", "Claude Code session in Herdr"), ("store", "Project record"),
                          ("ext", "Operator, tools, viewer"), ("accent", "Proof under review"), ("return", "Reply")]))
    return page("architecture", "Research Engine architecture",
                "Main directs two researchers and sends each finished proof, frozen at one version, to an independent "
                "Verifier; all results, reviews and reports live in the project's Git repository.",
                976, 560, "\n".join(b))


def review_loop():
    b = [
        arrow("M 168,112 H 216"),
        arrow("M 384,112 H 432"),
        arrow("M 568,112 H 616", "accent"),
        arrow("M 800,112 H 848"),
        arrow("M 712,148 V 196 Q 712,204 704,204 H 308 Q 300,204 300,196 V 148", "return"),
    ]
    b += [
        label(506, 190, "ERRORS OR GAPS: REVISE AS A NEW VERSION"),
        label(824, 98, "PASS"),
    ]
    b += [
        node(32, 76, 136, 72, "MAIN", "Question", "what · why · done", "session"),
        node(216, 76, 168, 72, "RESEARCHER", "Proof", "statement + proof.md", "session"),
        node(432, 76, 136, 72, "SUBMIT", "Version n", "hash in events/", "store"),
        node(616, 76, 184, 72, "VERIFIER", "Fresh review", "reconstruct · recompute", "focal"),
        node(848, 76, 96, 72, "MAIN", "Record", "CONTEXT.md", "session"),
    ]
    b.append(legend(244, [("focal", "Independent review"), ("store", "Pinned version"), ("accent", "Frozen for review"),
                          ("return", "Findings return to the author")]))
    return page("review-loop", "Review of one claim",
                "A researcher's proof is submitted as a hashed version, reviewed by the Verifier, and either "
                "recorded or sent back with findings for a new version.", 976, 290, "\n".join(b))


if __name__ == "__main__":
    here = Path(__file__).parent
    (here / "architecture.html").write_text(architecture())
    (here / "review-loop.html").write_text(review_loop())
