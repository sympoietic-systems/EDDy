// Standalone zero-dependency p5-compatible monochrome SVG runner.
// Executed in a fresh Node subprocess with --permission (no fs/net/child_process).

import vm from "node:vm";

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function readStdin(maxBytes = 262144) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let total = 0;
    process.stdin.on("data", (chunk) => {
      total += chunk.length;
      if (total > maxBytes) {
        reject(new Error("Input payload exceeded maxBytes limit."));
        return;
      }
      chunks.push(chunk);
    });
    process.stdin.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    process.stdin.on("error", reject);
  });
}

function toHexColor(args, fallback = "#E8EBF0") {
  if (args.length === 0) return fallback;
  const first = args[0];
  if (typeof first === "string") {
    const clean = first.trim();
    if (/^#[0-9a-fA-F]{3,8}$/.test(clean) || /^[a-zA-Z]+$/.test(clean)) return clean;
    return fallback;
  }
  const g = Math.max(0, Math.min(255, Math.round(Number(first) || 0)));
  const hex = g.toString(16).padStart(2, "0");
  return `#${hex}${hex}${hex}`;
}

function toOpacity(args) {
  if (args.length >= 2 && typeof args[1] === "number") {
    return Math.max(0, Math.min(1, args[1] / 255));
  }
  if (args.length >= 4 && typeof args[3] === "number") {
    return Math.max(0, Math.min(1, args[3] / 255));
  }
  return 1;
}

function createRunner(input) {
  let canvasW = Math.max(100, Math.min(1600, Number(input.width) || 800));
  let canvasH = Math.max(100, Math.min(1200, Number(input.height) || 500));
  const maxPrimitives = Math.max(100, Math.min(10000, Number(input.maxPrimitives) || 4000));

  let bgHex = "#08090B";
  let strokeColor = "#E8EBF0";
  let strokeOpacity = 0.92;
  let doStroke = true;
  let sw = 1.25;
  let fillColor = "#E8EBF0";
  let fillOpacity = 1.0;
  let doFill = false;

  let seed = (Number(input.seed) || 42) >>> 0;
  const nextRand = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 0xffffffff;
  };

  let shapeVertices = null;
  const elements = [];
  let lineCount = 0;
  let curveCount = 0;
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;

  const track = (x, y) => {
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
  };

  const pushEl = (svg) => {
    if (elements.length >= maxPrimitives) {
      throw new Error(`Primitive limit (${maxPrimitives}) exceeded.`);
    }
    elements.push(svg);
  };

  const styleAttrs = () => {
    const s = doStroke
      ? `stroke="${esc(strokeColor)}" stroke-opacity="${strokeOpacity.toFixed(2)}" stroke-width="${sw.toFixed(2)}"`
      : 'stroke="none"';
    const f = doFill
      ? `fill="${esc(fillColor)}" fill-opacity="${fillOpacity.toFixed(2)}"`
      : 'fill="none"';
    return `${f} ${s}`;
  };

  const sandbox = {
    PI: Math.PI,
    TWO_PI: Math.PI * 2,
    HALF_PI: Math.PI / 2,
    QUARTER_PI: Math.PI / 4,
    CLOSE: "close",
    sin: Math.sin,
    cos: Math.cos,
    tan: Math.tan,
    abs: Math.abs,
    min: Math.min,
    max: Math.max,
    floor: Math.floor,
    ceil: Math.ceil,
    round: Math.round,
    sqrt: Math.sqrt,
    pow: Math.pow,
    width: canvasW,
    height: canvasH,
    createCanvas(w, h) {
      canvasW = Math.max(100, Math.min(1600, Math.round(Number(w) || 800)));
      canvasH = Math.max(100, Math.min(1200, Math.round(Number(h) || 500)));
      sandbox.width = canvasW;
      sandbox.height = canvasH;
    },
    background(...args) {
      bgHex = toHexColor(args, "#08090B");
    },
    stroke(...args) {
      doStroke = true;
      strokeColor = toHexColor(args, "#E8EBF0");
      strokeOpacity = toOpacity(args);
    },
    noStroke() {
      doStroke = false;
    },
    strokeWeight(w) {
      sw = Math.max(0.2, Math.min(24, Number(w) || 1));
    },
    fill(...args) {
      doFill = true;
      fillColor = toHexColor(args, "#E8EBF0");
      fillOpacity = toOpacity(args);
    },
    noFill() {
      doFill = false;
    },
    line(x1, y1, x2, y2) {
      if (!doStroke) return;
      track(x1, y1);
      track(x2, y2);
      lineCount += 1;
      pushEl(
        `<line x1="${Number(x1).toFixed(2)}" y1="${Number(y1).toFixed(2)}" x2="${Number(x2).toFixed(2)}" y2="${Number(y2).toFixed(2)}" ${styleAttrs()} />`,
      );
    },
    rect(x, y, w, h) {
      track(x, y);
      track(Number(x) + Number(w), Number(y) + Number(h));
      pushEl(
        `<rect x="${Number(x).toFixed(2)}" y="${Number(y).toFixed(2)}" width="${Math.max(0, Number(w)).toFixed(2)}" height="${Math.max(0, Number(h)).toFixed(2)}" ${styleAttrs()} />`,
      );
    },
    ellipse(cx, cy, w, h = w) {
      const rx = Math.max(0, Number(w) / 2);
      const ry = Math.max(0, Number(h) / 2);
      track(Number(cx) - rx, Number(cy) - ry);
      track(Number(cx) + rx, Number(cy) + ry);
      curveCount += 1;
      pushEl(
        `<ellipse cx="${Number(cx).toFixed(2)}" cy="${Number(cy).toFixed(2)}" rx="${rx.toFixed(2)}" ry="${ry.toFixed(2)}" ${styleAttrs()} />`,
      );
    },
    circle(cx, cy, d) {
      sandbox.ellipse(cx, cy, d, d);
    },
    bezier(x1, y1, cx1, cy1, cx2, cy2, x2, y2) {
      track(x1, y1);
      track(cx1, cy1);
      track(cx2, cy2);
      track(x2, y2);
      curveCount += 1;
      pushEl(
        `<path d="M ${Number(x1).toFixed(2)} ${Number(y1).toFixed(2)} C ${Number(cx1).toFixed(2)} ${Number(cy1).toFixed(2)}, ${Number(cx2).toFixed(2)} ${Number(cy2).toFixed(2)}, ${Number(x2).toFixed(2)} ${Number(y2).toFixed(2)}" ${styleAttrs()} />`,
      );
    },
    arc(cx, cy, w, h, start, stop) {
      const rx = Math.max(0.1, Number(w) / 2);
      const ry = Math.max(0.1, Number(h) / 2);
      const x1 = Number(cx) + rx * Math.cos(start);
      const y1 = Number(cy) + ry * Math.sin(start);
      const x2 = Number(cx) + rx * Math.cos(stop);
      const y2 = Number(cy) + ry * Math.sin(stop);
      const largeArc = Math.abs(stop - start) > Math.PI ? 1 : 0;
      track(x1, y1);
      track(x2, y2);
      curveCount += 1;
      pushEl(
        `<path d="M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${rx.toFixed(2)} ${ry.toFixed(2)} 0 ${largeArc} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}" ${styleAttrs()} />`,
      );
    },
    beginShape() {
      shapeVertices = [];
    },
    vertex(x, y) {
      if (shapeVertices) {
        shapeVertices.push([Number(x), Number(y)]);
        track(Number(x), Number(y));
      }
    },
    endShape(mode) {
      if (!shapeVertices || shapeVertices.length < 2) {
        shapeVertices = null;
        return;
      }
      const d = shapeVertices
        .map(([vx, vy], i) => `${i === 0 ? "M" : "L"} ${vx.toFixed(2)} ${vy.toFixed(2)}`)
        .join(" ");
      pushEl(`<path d="${d}${mode === "close" ? " Z" : ""}" ${styleAttrs()} />`);
      lineCount += shapeVertices.length - 1;
      shapeVertices = null;
    },
    randomSeed(s) {
      seed = (Number(s) || 0) >>> 0;
    },
    random(a, b) {
      const r = nextRand();
      if (a === undefined) return r;
      if (b === undefined) return r * Number(a);
      return Number(a) + r * (Number(b) - Number(a));
    },
    noise(x = 0, y = 0) {
      const s = Math.sin(Number(x) * 12.9898 + Number(y) * 78.233) * 43758.5453;
      return s - Math.floor(s);
    },
    map(n, start1, stop1, start2, stop2) {
      return ((Number(n) - Number(start1)) / (Number(stop1) - Number(start1))) * (Number(stop2) - Number(start2)) + Number(start2);
    },
    constrain(n, low, high) {
      return Math.max(Number(low), Math.min(Number(high), Number(n)));
    },
    lerp(a, b, t) {
      return Number(a) + (Number(b) - Number(a)) * Number(t);
    },
    dist(x1, y1, x2, y2) {
      return Math.hypot(Number(x2) - Number(x1), Number(y2) - Number(y1));
    },
  };

  const context = vm.createContext(sandbox, {
    codeGeneration: { strings: false, wasm: false },
  });

  const script = new vm.Script(String(input.source || ""), { filename: "resident-sketch.js" });
  script.runInContext(context, { timeout: 2000 });

  if (typeof sandbox.setup === "function") {
    vm.runInContext("setup();", context, { timeout: 2000 });
  }
  if (typeof sandbox.draw === "function") {
    vm.runInContext("draw();", context, { timeout: 2000 });
  }

  const svg = [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${canvasW} ${canvasH}" width="${canvasW}" height="${canvasH}" role="img" aria-label="Isolated p5 study">`,
    "<defs>",
    '<pattern id="stipple" width="24" height="24" patternUnits="userSpaceOnUse">',
    '<circle cx="1" cy="1" r="0.85" fill="#FFFFFF" fill-opacity="0.10" />',
    "</pattern>",
    "</defs>",
    `<rect width="${canvasW}" height="${canvasH}" fill="${esc(bgHex)}" />`,
    `<rect width="${canvasW}" height="${canvasH}" fill="url(#stipple)" />`,
    `<path d="M 16 10 V 22 M 10 16 H 22 M ${canvasW - 16} 10 V 22 M ${canvasW - 22} 16 H ${canvasW - 10} M 16 ${canvasH - 22} V ${canvasH - 10} M 10 ${canvasH - 16} H 22 M ${canvasW - 16} ${canvasH - 22} V ${canvasH - 10} M ${canvasW - 22} ${canvasH - 16} H ${canvasW - 10}" stroke="#FFFFFF" stroke-opacity="0.24" stroke-width="1" />`,
    '<g data-layer="p5-output">',
    ...elements,
    "</g>",
    "</svg>",
  ].join("\n");

  const isBlank = elements.length === 0;
  return {
    ok: true,
    svg,
    metrics: {
      primitive_count: elements.length,
      line_count: lineCount,
      curve_count: curveCount,
      is_blank: isBlank,
      bounds: isBlank
        ? null
        : {
            min_x: Number(minX.toFixed(2)),
            min_y: Number(minY.toFixed(2)),
            max_x: Number(maxX.toFixed(2)),
            max_y: Number(maxY.toFixed(2)),
          },
      width: canvasW,
      height: canvasH,
    },
  };
}

try {
  const raw = await readStdin();
  const payload = JSON.parse(raw);
  const result = createRunner(payload);
  process.stdout.write(JSON.stringify(result));
} catch (err) {
  process.stdout.write(
    JSON.stringify({
      ok: false,
      error: err instanceof Error ? err.message : String(err),
    }),
  );
  process.exitCode = 1;
}
