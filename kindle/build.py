#!/usr/bin/env python3
"""Build a Kindle EPUB of the Intelligent Systems Compendium.

Kindles draw TeX math badly, so this script draws every equation with MathJax
(the engine the website uses) and puts it in the book as a sharp PNG. Each
image is sized in em and aligned to the text baseline, so inline math sits on
the line and scales with the reader's font size. Diagrams (SVG) become PNG too,
because Kindle conversion handles SVG badly.

See README.md in this folder for setup.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
BUILD = os.path.join(HERE, "build")

# Tuned for a Kindle Paperwhite (300 ppi). Raise PX_PER_EX for sharper math
# (bigger file); lower it for a smaller file.
PX_PER_EX = 26        # Image pixels per ex of math height.
EM_PER_EX = 0.44      # MathJax's ex, in em of the body font.
MAX_DISPLAY_EM = 26   # Display math wider than this is fitted to the screen width.

CSS = """
body { line-height: 1.45; }
img.math-inline { margin: 0; padding: 0; border: 0; }
img.math-display { display: block; margin: 0.6em auto; max-width: 100%; }
img { max-width: 100%; }
pre, code { font-size: 0.8em; white-space: pre-wrap; }
"""


def grey16(path):
    """Reduce a PNG to 16 greys, which is all an e-ink screen shows. The file gets about 4x smaller."""
    subprocess.run(["pngquant", "--force", "--ext", ".png", "--speed", "3", "16", path])


def check_tools():
    missing = [t for t in ("pandoc", "rsvg-convert", "pngquant", "node") if not shutil.which(t)]
    if missing:
        sys.exit(f"Missing: {', '.join(missing)}. See kindle/README.md for setup.")
    if not os.path.isdir(os.path.join(HERE, "node_modules", "mathjax-full")):
        sys.exit("MathJax is not installed. Run: (cd kindle && npm install)")


def join_chapters(pattern):
    """Join the chapter files in order. Return (markdown, chapter names, image names)."""
    parts, images = [], set()
    chapters = sorted(d for d in os.listdir(REPO)
                      if re.match(r"chapter \d+ - ", d) and re.search(pattern, d))
    if not chapters:
        sys.exit(f"No chapter folder matches {pattern!r}.")
    for ch in chapters:
        num, name = re.match(r"chapter (\d+) - (.+)", ch).groups()
        parts.append(f"\n\n# Chapter {int(num)}: {name[0].upper() + name[1:]}\n\n")
        for f in sorted(x for x in os.listdir(os.path.join(REPO, ch)) if x.endswith(".md")):
            lines, fence = [], False
            for line in open(os.path.join(REPO, ch, f), encoding="utf-8"):
                if line.lstrip().startswith(("```", "~~~")):
                    fence = not fence
                # Each file's headings go one level down, below the chapter heading.
                if not fence and re.match(r"#{1,5} ", line):
                    line = "#" + line
                lines.append(line)

            def image(m):
                images.add(m.group(2))
                return f"![{m.group(1)}](images/{out_name(m.group(2))})"
            body = re.sub(r"!\[([^\]]*)\]\((?:\.\./)*images/([^)\s]+)\)", image, "".join(lines))
            parts.append("\n\n" + body + "\n\n")
    return "".join(parts), chapters, images


def out_name(name):
    """SVG diagrams become PNG. Other images keep their name."""
    return os.path.splitext(name)[0] + ".png" if name.lower().endswith(".svg") else name


def convert_image(name):
    src = os.path.join(REPO, "images", name)
    dst = os.path.join(BUILD, "images", out_name(name))
    if not os.path.exists(src) or os.path.exists(dst):
        return
    if name.lower().endswith(".svg"):
        subprocess.run(["rsvg-convert", "-w", "1200", "--keep-aspect-ratio", "-b", "white", src, "-o", dst])
    else:
        shutil.copy(src, dst)
    if dst.lower().endswith(".png"):
        grey16(dst)


def walk(x, fn):
    """Call fn on every Math node of a pandoc AST. Replace the node with fn's result."""
    if isinstance(x, dict):
        if x.get("t") == "Math":
            return fn(x)
        return {k: walk(v, fn) for k, v in x.items()}
    if isinstance(x, list):
        return [walk(v, fn) for v in x]
    return x


def clean(x):
    """Make the AST safe for Kindle conversion, which rejects a book with invalid XHTML.

    A stray tag in the text, such as <where>, becomes plain text. HTML comments go away.
    A link to a file that is not in the book becomes plain text.
    """
    if isinstance(x, list):
        return [clean(v) for v in x if not (isinstance(v, dict) and v.get("t") in ("RawInline", "RawBlock")
                                            and v["c"][1].lstrip().startswith("<!--"))]
    if isinstance(x, dict):
        if x.get("t") == "RawInline":
            return {"t": "Str", "c": x["c"][1]}
        if x.get("t") == "RawBlock":
            return {"t": "Para", "c": [{"t": "Str", "c": x["c"][1]}]}
        if x.get("t") == "Link" and not re.match(r"(https?:|mailto:|#)", x["c"][2][0]):
            return {"t": "Span", "c": [["", [], []], clean(x["c"][1])]}
        return {k: clean(v) for k, v in x.items()}
    return x


def math_key(node):
    display = node["c"][0]["t"] == "DisplayMath"
    tex = node["c"][1]
    return hashlib.sha1(f"{display}|{tex}".encode()).hexdigest()[:16], tex, display


def render_math(ast):
    """Render each new equation to build/math/<key>.png. Return the size of every equation."""
    math_dir = os.path.join(BUILD, "math")
    sizes_file = os.path.join(math_dir, "sizes.json")
    sizes = json.load(open(sizes_file)) if os.path.exists(sizes_file) else {}
    todo = {}

    def collect(node):
        k, tex, display = math_key(node)
        if k not in sizes:
            todo[k] = {"id": k, "tex": tex, "display": display}
        return node
    walk(ast, collect)
    if todo:
        print(f"Drawing {len(todo)} equations...", flush=True)
        subprocess.run(["node", os.path.join(HERE, "render_math.mjs"), math_dir],
                       input=json.dumps(list(todo.values())), text=True, check=True, cwd=HERE)
        new = json.load(open(os.path.join(math_dir, "meta.json")))

        def to_png(k):
            h = max(1, round(new[k]["h"] * PX_PER_EX))
            subprocess.run(["rsvg-convert", "-h", str(h), "--keep-aspect-ratio", "-b", "white",
                            os.path.join(math_dir, f"{k}.svg"), "-o", os.path.join(math_dir, f"{k}.png")])
            grey16(os.path.join(math_dir, f"{k}.png"))
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(to_png, new))
        sizes.update(new)
        json.dump(sizes, open(sizes_file, "w"))
    return sizes


def main():
    p = argparse.ArgumentParser(description="Build a Kindle EPUB of the compendium.")
    p.add_argument("--chapters", default=".", metavar="REGEX",
                   help="only chapter folders that match, e.g. 'chapter 0[1-3] ' (default: all)")
    p.add_argument("-o", "--out", default=os.path.join(HERE, "intelligent-systems-compendium.epub"),
                   help="output file (default: kindle/intelligent-systems-compendium.epub)")
    args = p.parse_args()
    check_tools()
    os.makedirs(os.path.join(BUILD, "math"), exist_ok=True)
    os.makedirs(os.path.join(BUILD, "images"), exist_ok=True)

    md, chapters, images = join_chapters(args.chapters)
    open(os.path.join(BUILD, "book.md"), "w", encoding="utf-8").write(md)
    print(f"{len(chapters)} chapters, {len(images)} diagrams", flush=True)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(convert_image, sorted(images)))

    ast = json.loads(subprocess.run(
        ["pandoc", os.path.join(BUILD, "book.md"), "-f", "markdown+tex_math_dollars", "-t", "json"],
        capture_output=True, text=True, check=True).stdout)
    ast = clean(ast)
    sizes = render_math(ast)

    failed = []

    def to_image(node):
        k, tex, display = math_key(node)
        m = sizes.get(k)
        if not m or m["err"] or not os.path.exists(os.path.join(BUILD, "math", f"{k}.png")):
            failed.append(tex)
            return {"t": "Code", "c": [["", [], []], tex]}  # Show the TeX rather than nothing.
        h, w, va = m["h"] * EM_PER_EX, m["w"] * EM_PER_EX, m["va"] * EM_PER_EX
        if display:
            cls = "math-display"
            style = "width:100%;height:auto" if w > MAX_DISPLAY_EM else f"height:{h:.2f}em"
        else:
            cls, style = "math-inline", f"height:{h:.2f}em;vertical-align:{va:.2f}em"
        return {"t": "Image", "c": [["", [cls], [["style", style]]],
                                    [{"t": "Str", "c": tex}], [f"math/{k}.png", ""]]}
    ast = walk(ast, to_image)
    json.dump(ast, open(os.path.join(BUILD, "book.json"), "w"))

    css = os.path.join(BUILD, "kindle.css")
    open(css, "w").write(CSS)
    title = "Intelligent Systems Compendium"
    if args.chapters != ".":
        title += " (" + ", ".join(c.split(" - ", 1)[1] for c in chapters) + ")"
    subprocess.run(["pandoc", os.path.join(BUILD, "book.json"), "-f", "json", "-o", args.out,
                    "--toc", "--toc-depth=2", "--split-level=2", "--css", css,
                    "--resource-path", BUILD, "--metadata", f"title={title}",
                    "--metadata", "author=Henry Ndubuaku", "--metadata", "lang=en"], check=True)
    print(f"Wrote {args.out} ({os.path.getsize(args.out) / 1e6:.1f} MB)")
    if failed:
        print(f"{len(failed)} equations could not be drawn and appear as TeX:")
        for tex in failed[:10]:
            print("  ", tex[:100])


if __name__ == "__main__":
    main()
