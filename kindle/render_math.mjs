// Render TeX to SVG with MathJax, the same engine the website uses.
// Input on stdin: JSON [{id, tex, display}].
// Output: <out>/<id>.svg for each item, and <out>/meta.json with each size in ex.
import fs from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { mathjax } = require("mathjax-full/js/mathjax.js");
const { TeX } = require("mathjax-full/js/input/tex.js");
const { SVG } = require("mathjax-full/js/output/svg.js");
const { liteAdaptor } = require("mathjax-full/js/adaptors/liteAdaptor.js");
const { RegisterHTMLHandler } = require("mathjax-full/js/handlers/html.js");
const { AllPackages } = require("mathjax-full/js/input/tex/AllPackages.js");

const out = process.argv[2];
const items = JSON.parse(fs.readFileSync(0, "utf8"));
const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const doc = mathjax.document("", {
  InputJax: new TeX({ packages: AllPackages.filter((p) => p !== "bussproofs") }),
  // fontCache "none" makes each SVG self-contained, so it converts to PNG on its own.
  OutputJax: new SVG({ fontCache: "none" }),
});

// MathJax's box is tight; tall brackets can touch or cross it. Add this
// margin (in MathJax units, 1000 per em) on every side so nothing is clipped.
const PAD = 60;

const meta = {};
for (const { id, tex, display } of items) {
  const svg = adaptor.firstChild(doc.convert(tex, { display }));
  const style = adaptor.getAttribute(svg, "style") || "";
  let w = parseFloat(adaptor.getAttribute(svg, "width"));
  let h = parseFloat(adaptor.getAttribute(svg, "height"));
  let va = parseFloat((style.match(/vertical-align:\s*(-?[\d.]+)ex/) || [0, 0])[1]);
  const [x, y, vw, vh] = adaptor.getAttribute(svg, "viewBox").split(/\s+/).map(Number);
  const exPerUnit = h / vh;
  adaptor.setAttribute(svg, "viewBox", `${x - PAD} ${y - PAD} ${vw + 2 * PAD} ${vh + 2 * PAD}`);
  w += 2 * PAD * exPerUnit;
  h += 2 * PAD * exPerUnit;
  va -= PAD * exPerUnit; // The margin below the baseline moves the image down.
  adaptor.setAttribute(svg, "width", `${w}ex`);
  adaptor.setAttribute(svg, "height", `${h}ex`);
  const html = adaptor.outerHTML(svg);
  meta[id] = { w, h, va, err: html.includes("data-mjx-error") };
  // Black on white reads best on e-ink.
  fs.writeFileSync(`${out}/${id}.svg`, '<?xml version="1.0"?>\n' + html.replace(/currentColor/g, "#000"));
}
fs.writeFileSync(`${out}/meta.json`, JSON.stringify(meta));
