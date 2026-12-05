(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.PyCraftMarkdown = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : window, function () {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";

  const LATEX_SYMBOLS = {
    alpha: "\u03b1",
    beta: "\u03b2",
    gamma: "\u03b3",
    delta: "\u03b4",
    epsilon: "\u03b5",
    varepsilon: "\u03b5",
    zeta: "\u03b6",
    eta: "\u03b7",
    theta: "\u03b8",
    vartheta: "\u03b8",
    iota: "\u03b9",
    kappa: "\u03ba",
    lambda: "\u03bb",
    mu: "\u03bc",
    nu: "\u03bd",
    xi: "\u03be",
    pi: "\u03c0",
    rho: "\u03c1",
    sigma: "\u03c3",
    tau: "\u03c4",
    upsilon: "\u03c5",
    phi: "\u03c6",
    varphi: "\u03c6",
    chi: "\u03c7",
    psi: "\u03c8",
    omega: "\u03c9",
    Gamma: "\u0393",
    Delta: "\u0394",
    Theta: "\u0398",
    Lambda: "\u039b",
    Xi: "\u039e",
    Pi: "\u03a0",
    Sigma: "\u03a3",
    Phi: "\u03a6",
    Psi: "\u03a8",
    Omega: "\u03a9",
    times: "\u00d7",
    cdot: "\u00b7",
    div: "\u00f7",
    pm: "\u00b1",
    mp: "\u2213",
    le: "\u2264",
    leq: "\u2264",
    ge: "\u2265",
    geq: "\u2265",
    ne: "\u2260",
    neq: "\u2260",
    approx: "\u2248",
    equiv: "\u2261",
    sim: "\u223c",
    to: "\u2192",
    rightarrow: "\u2192",
    leftarrow: "\u2190",
    leftrightarrow: "\u2194",
    Rightarrow: "\u21d2",
    implies: "\u21d2",
    iff: "\u21d4",
    infty: "\u221e",
    sum: "\u2211",
    prod: "\u220f",
    int: "\u222b",
    partial: "\u2202",
    nabla: "\u2207",
    in: "\u2208",
    notin: "\u2209",
    subset: "\u2282",
    subseteq: "\u2286",
    supset: "\u2283",
    cup: "\u222a",
    cap: "\u2229",
    emptyset: "\u2205",
    forall: "\u2200",
    exists: "\u2203",
    neg: "\u00ac",
    land: "\u2227",
    lor: "\u2228",
    ldots: "\u2026",
    dots: "\u2026",
    cdots: "\u22ef",
    degree: "\u00b0",
    circ: "\u2218",
    log: "log",
    ln: "ln",
    lg: "lg",
    exp: "exp",
    sin: "sin",
    cos: "cos",
    tan: "tan",
    sec: "sec",
    csc: "csc",
    cot: "cot",
    max: "max",
    min: "min",
    sup: "sup",
    inf: "inf",
    lim: "lim",
    gcd: "gcd",
    bmod: "mod",
    mod: "mod",
  };

  function getDoc(doc) {
    if (doc) return doc;
    if (typeof document !== "undefined") return document;
    throw new Error("A DOM Document object is required.");
  }

  /**
   * Validate a URL string and allow only safe http/https URLs.
   * Rejects javascript:, data:, vbscript:, file:, and relative paths.
   */
  function getSafeHttpUrl(rawUrl) {
    if (typeof rawUrl !== "string") return null;
    let cleaned = rawUrl.trim();
    if (cleaned.startsWith("<") && cleaned.endsWith(">")) {
      cleaned = cleaned.slice(1, -1).trim();
    }
    if (!cleaned || !/^https?:\/\//i.test(cleaned)) {
      return null;
    }
    try {
      const parsed = new URL(cleaned);
      if (parsed.protocol === "http:" || parsed.protocol === "https:") {
        return parsed.href;
      }
    } catch {
      return null;
    }
    return null;
  }

  /**
   * Create a tiny SVG icon using safe DOM element construction.
   */
  function createSvgIcon(kind, doc) {
    const d = getDoc(doc);
    const svg = d.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "ui-icon");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("width", "13");
    svg.setAttribute("height", "13");
    svg.setAttribute("aria-hidden", "true");

    const addEl = (tag, attrs) => {
      const el = d.createElementNS(SVG_NS, tag);
      for (const [k, v] of Object.entries(attrs)) {
        el.setAttribute(k, v);
      }
      svg.appendChild(el);
    };

    if (kind === "check") {
      addEl("polyline", { points: "20 6 9 17 4 12" });
    } else {
      addEl("rect", { x: "9", y: "9", width: "13", height: "13", rx: "2", ry: "2" });
      addEl("path", { d: "M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" });
    }

    return svg;
  }

  /**
   * Read a balanced {...} group starting at startIdx, or null if not braced.
   */
  function readBracedGroup(str, startIdx) {
    if (str[startIdx] !== "{") return null;
    let depth = 0;
    for (let i = startIdx; i < str.length; i++) {
      if (str[i] === "\\" && i + 1 < str.length) {
        i++;
        continue;
      }
      if (str[i] === "{") depth++;
      else if (str[i] === "}") {
        depth--;
        if (depth === 0) {
          return {
            content: str.slice(startIdx + 1, i),
            nextIndex: i + 1,
          };
        }
      }
    }
    return null;
  }

  /**
   * Check whether an inline $...$ candidate represents math rather than currency/variables.
   */
  function isPlausibleInlineMath(expr, prevChar, nextChar) {
    if (!expr || expr.includes("\n")) return false;
    if (/^\s|\s$/.test(expr)) return false;
    if (prevChar && /[0-9a-zA-Z\\$]/.test(prevChar)) return false;
    if (nextChar && /[0-9a-zA-Z$]/.test(nextChar)) return false;
    if (/^[\d.,]+$/.test(expr)) return false;

    // Require clear mathematical structure if spaces are present (protects "$5 and $10")
    if (/\s/.test(expr) && !/[\\^_=<>+\-*/()]/.test(expr)) {
      return false;
    }

    // Reject single-token currency-looking values starting with digit + currency unit suffix
    if (/^\d[\d.,]*[kKmMbB%]?$/.test(expr)) {
      return false;
    }

    return true;
  }

  /**
   * Render lightweight TeX/math notation using safe DOM spans, sup, and sub elements.
   */
  function renderMathExpression(rawExpr, targetEl, doc) {
    const d = getDoc(doc);
    let expr = String(rawExpr || "").trim();
    if (!expr) return;

    // Strip harmless formatting braces/macros cleanly before recursive node building
    expr = expr
      .replace(/\\left(?=[()[\]|.\\])/g, "")
      .replace(/\\right(?=[()[\]|.\\])/g, "")
      .replace(/\\,|\\;|\\:|\\!/g, " ")
      .replace(/\\q?quad\b/g, " ");

    function appendMathNodes(src, outEl) {
      let i = 0;
      while (i < src.length) {
        const ch = src[i];

        if (ch === "^" || ch === "_") {
          const scriptTag = ch === "^" ? "sup" : "sub";
          const scriptEl = d.createElement(scriptTag);
          i++;
          if (src[i] === "{") {
            const grp = readBracedGroup(src, i);
            if (grp) {
              appendMathNodes(grp.content, scriptEl);
              i = grp.nextIndex;
            } else {
              outEl.appendChild(d.createTextNode(ch));
              continue;
            }
          } else if (src[i] === "\\") {
            const cmdMatch = src.slice(i).match(/^\\([a-zA-Z]+)/);
            if (cmdMatch) {
              const sym = LATEX_SYMBOLS[cmdMatch[1]] || cmdMatch[1];
              scriptEl.appendChild(d.createTextNode(sym));
              i += cmdMatch[0].length;
            } else if (i + 1 < src.length) {
              scriptEl.appendChild(d.createTextNode(src[i + 1]));
              i += 2;
            }
          } else if (i < src.length) {
            scriptEl.appendChild(d.createTextNode(src[i]));
            i++;
          } else {
            outEl.appendChild(d.createTextNode(ch));
            continue;
          }
          outEl.appendChild(scriptEl);
          continue;
        }

        if (ch === "\\") {
          const cmdMatch = src.slice(i).match(/^\\([a-zA-Z]+)/);
          if (cmdMatch) {
            const cmd = cmdMatch[1];
            i += cmdMatch[0].length;

            if (cmd === "frac") {
              while (src[i] === " ") i++;
              const num = readBracedGroup(src, i);
              if (num) {
                i = num.nextIndex;
                while (src[i] === " ") i++;
                const den = readBracedGroup(src, i);
                if (den) {
                  i = den.nextIndex;
                  const wrapNum = /[+\-\s]/.test(num.content);
                  const wrapDen = /[+\-\s]/.test(den.content);
                  if (wrapNum) outEl.appendChild(d.createTextNode("("));
                  appendMathNodes(num.content, outEl);
                  if (wrapNum) outEl.appendChild(d.createTextNode(")"));
                  outEl.appendChild(d.createTextNode(" / "));
                  if (wrapDen) outEl.appendChild(d.createTextNode("("));
                  appendMathNodes(den.content, outEl);
                  if (wrapDen) outEl.appendChild(d.createTextNode(")"));
                  continue;
                }
              }
            }

            if (cmd === "sqrt") {
              while (src[i] === " ") i++;
              const rad = readBracedGroup(src, i);
              outEl.appendChild(d.createTextNode("\u221a"));
              if (rad) {
                const needsParens = rad.content.length > 1;
                if (needsParens) outEl.appendChild(d.createTextNode("("));
                appendMathNodes(rad.content, outEl);
                if (needsParens) outEl.appendChild(d.createTextNode(")"));
                i = rad.nextIndex;
              }
              continue;
            }

            if (cmd === "text" || cmd === "mathrm" || cmd === "mathbf" || cmd === "mathit" || cmd === "operatorname") {
              while (src[i] === " ") i++;
              const txt = readBracedGroup(src, i);
              if (txt) {
                outEl.appendChild(d.createTextNode(txt.content));
                i = txt.nextIndex;
                continue;
              }
            }

            if (Object.prototype.hasOwnProperty.call(LATEX_SYMBOLS, cmd)) {
              outEl.appendChild(d.createTextNode(LATEX_SYMBOLS[cmd]));
            } else {
              outEl.appendChild(d.createTextNode(cmd));
            }
            continue;
          }

          if (i + 1 < src.length) {
            outEl.appendChild(d.createTextNode(src[i + 1]));
            i += 2;
            continue;
          }
        }

        if (ch === "{") {
          const grp = readBracedGroup(src, i);
          if (grp) {
            appendMathNodes(grp.content, outEl);
            i = grp.nextIndex;
            continue;
          }
        }

        // Collapse excess whitespace runs inside math
        let j = i;
        while (
          j < src.length &&
          src[j] !== "^" &&
          src[j] !== "_" &&
          src[j] !== "\\" &&
          src[j] !== "{"
        ) {
          j++;
        }
        const chunk = src.slice(i, j).replace(/\s{2,}/g, " ");
        outEl.appendChild(d.createTextNode(chunk));
        i = j;
      }
    }

    appendMathNodes(expr, targetEl);
  }

  /**
   * Read a [label](url "optional title") Markdown link at startIdx, supporting balanced parentheses in URLs.
   */
  function readMarkdownLink(str, startIdx) {
    if (str[startIdx] !== "[") return null;
    const closeBracket = str.indexOf("]", startIdx + 1);
    if (closeBracket <= startIdx + 1) return null;
    const label = str.slice(startIdx + 1, closeBracket);
    if (label.includes("\n")) return null;
    if (str[closeBracket + 1] !== "(") return null;

    let i = closeBracket + 2;
    let depth = 1;
    while (i < str.length && depth > 0) {
      if (str[i] === "\n") return null;
      if (str[i] === "\\" && i + 1 < str.length) {
        i += 2;
        continue;
      }
      if (str[i] === "(") depth++;
      else if (str[i] === ")") {
        depth--;
        if (depth === 0) break;
      }
      i++;
    }
    if (depth !== 0) return null;

    const inner = str.slice(closeBracket + 2, i).trim();
    if (!inner) return null;

    // Separate URL from optional quoted title
    let rawUrl = inner;
    const titleMatch = inner.match(/^(.+?)\s+"[^"\n]*"$/);
    if (titleMatch) {
      rawUrl = titleMatch[1].trim();
    } else if (/\s/.test(inner)) {
      return null;
    }

    return {
      label,
      rawUrl,
      nextIndex: i + 1,
    };
  }

  /**
   * Find closing emphasis delimiter (*, **, ***, _, __, ___, ~~) honoring boundaries.
   */
  function findClosingDelimiter(str, startIdx, delim, requireWordBoundary) {
    let i = startIdx;
    const delimChar = delim[0];
    while (i < str.length) {
      if (str[i] === "\\" && i + 1 < str.length) {
        i += 2;
        continue;
      }
      if (str[i] === "`") {
        const tickMatch = str.slice(i).match(/^`+/);
        const tickLen = tickMatch[0].length;
        const closeTick = str.indexOf(tickMatch[0], i + tickLen);
        if (closeTick !== -1) {
          i = closeTick + tickLen;
          continue;
        }
      }
      if (delim.length === 1 && str[i] === delimChar) {
        let runLen = 1;
        while (str[i + runLen] === delimChar) runLen++;
        if (runLen === 2) {
          i += 2;
          continue;
        }
        const closeAt = i + runLen - 1;
        const prev = i > 0 ? str[i - 1] : "";
        const next = closeAt + 1 < str.length ? str[closeAt + 1] : "";
        if (!/\s/.test(prev) && (!requireWordBoundary || !next || !/[0-9a-zA-Z_]/.test(next))) {
          return closeAt;
        }
        i += runLen;
        continue;
      }
      if (str.startsWith(delim, i)) {
        const prev = i > 0 ? str[i - 1] : "";
        const next = i + delim.length < str.length ? str[i + delim.length] : "";
        if (!/\s/.test(prev)) {
          if (!requireWordBoundary || !next || !/[0-9a-zA-Z_]/.test(next)) {
            return i;
          }
        }
      }
      i++;
    }
    return -1;
  }

  /**
   * Render inline Markdown tokens safely into targetEl using DOM nodes only.
   */
  function renderInlineNodes(text, targetEl, doc, options = {}) {
    const d = getDoc(doc);
    const input = String(text || "");
    const insideLink = Boolean(options.insideLink);

    function appendPlain(t) {
      if (!t) return;
      const last = targetEl.lastChild;
      if (last && last.nodeType === 3) {
        last.nodeValue += t;
      } else {
        targetEl.appendChild(d.createTextNode(t));
      }
    }

    let i = 0;
    while (i < input.length) {
      const ch = input[i];

      // 1. Backslash escapes
      if (ch === "\\" && i + 1 < input.length) {
        const rest = input.slice(i);

        // Inline LaTeX \(...\) or \[...\]
        if (input[i + 1] === "(") {
          const closeParen = input.indexOf("\\)", i + 2);
          if (closeParen !== -1) {
            const mathSpan = d.createElement("span");
            mathSpan.className = "md-math";
            renderMathExpression(input.slice(i + 2, closeParen), mathSpan, d);
            targetEl.appendChild(mathSpan);
            i = closeParen + 2;
            continue;
          }
        }
        if (input[i + 1] === "[") {
          const closeBrack = input.indexOf("\\]", i + 2);
          if (closeBrack !== -1) {
            const mathSpan = d.createElement("span");
            mathSpan.className = "md-math";
            renderMathExpression(input.slice(i + 2, closeBrack), mathSpan, d);
            targetEl.appendChild(mathSpan);
            i = closeBrack + 2;
            continue;
          }
        }

        if (/^\\([\\`*_{}[\]()#+\-.!~|$<>])/.test(rest)) {
          appendPlain(input[i + 1]);
          i += 2;
          continue;
        }
      }

      // 2. Inline code spans (`code` or ``code``)
      if (ch === "`") {
        const tickMatch = input.slice(i).match(/^`+/);
        const delim = tickMatch[0];
        let searchIdx = i + delim.length;
        let foundIdx = -1;
        while (searchIdx < input.length) {
          const candidate = input.indexOf(delim, searchIdx);
          if (candidate === -1) break;
          const beforeTick = candidate > 0 ? input[candidate - 1] : "";
          const afterTick = input[candidate + delim.length] || "";
          if (beforeTick !== "`" && afterTick !== "`") {
            foundIdx = candidate;
            break;
          }
          searchIdx = candidate + 1;
        }

        if (foundIdx !== -1) {
          let codeText = input.slice(i + delim.length, foundIdx);
          if (codeText.length >= 2 && codeText.startsWith(" ") && codeText.endsWith(" ") && /[^ ]/.test(codeText)) {
            codeText = codeText.slice(1, -1);
          }
          const codeEl = d.createElement("code");
          codeEl.className = "md-inline-code";
          codeEl.textContent = codeText;
          targetEl.appendChild(codeEl);
          i = foundIdx + delim.length;
          continue;
        }
      }

      // 3. Inline & inline-block math ($...$ and $$...$$)
      if (ch === "$") {
        const prevChar = i > 0 ? input[i - 1] : "";
        if (input.startsWith("$$", i) && prevChar !== "\\") {
          const closeDouble = input.indexOf("$$", i + 2);
          if (closeDouble !== -1 && closeDouble > i + 2) {
            const mathExpr = input.slice(i + 2, closeDouble);
            if (!mathExpr.includes("\n")) {
              const mathSpan = d.createElement("span");
              mathSpan.className = "md-math";
              renderMathExpression(mathExpr, mathSpan, d);
              targetEl.appendChild(mathSpan);
              i = closeDouble + 2;
              continue;
            }
          }
        } else if (prevChar !== "\\") {
          const closeSingle = input.indexOf("$", i + 1);
          if (closeSingle !== -1) {
            const candidate = input.slice(i + 1, closeSingle);
            const nextChar = closeSingle + 1 < input.length ? input[closeSingle + 1] : "";
            if (isPlausibleInlineMath(candidate, prevChar, nextChar)) {
              const mathSpan = d.createElement("span");
              mathSpan.className = "md-math";
              renderMathExpression(candidate, mathSpan, d);
              targetEl.appendChild(mathSpan);
              i = closeSingle + 1;
              continue;
            }
          }
        }
      }

      // 4. Markdown links [label](url)
      if (ch === "[" && !insideLink) {
        const parsedLink = readMarkdownLink(input, i);
        if (parsedLink) {
          const safeUrl = getSafeHttpUrl(parsedLink.rawUrl);
          if (safeUrl) {
            const a = d.createElement("a");
            a.className = "md-link";
            a.href = safeUrl;
            a.target = "_blank";
            a.rel = "noopener noreferrer";
            renderInlineNodes(parsedLink.label, a, d, { insideLink: true });
            targetEl.appendChild(a);
          } else {
            // Unsafe link scheme (e.g. javascript:, data:) renders strictly as inert text
            renderInlineNodes(parsedLink.label, targetEl, d, { insideLink: true });
          }
          i = parsedLink.nextIndex;
          continue;
        }
      }

      // 5. Autolinked bare http/https URLs
      if ((ch === "h" || ch === "H") && !insideLink) {
        const prev = i > 0 ? input[i - 1] : "";
        if (!prev || /[\s(<>"']/.test(prev)) {
          const urlMatch = input.slice(i).match(/^https?:\/\/[^\s<>\]"']+/i);
          if (urlMatch) {
            let candidateUrl = urlMatch[0];
            while (candidateUrl.length > 0 && /[.,;:!?]/.test(candidateUrl[candidateUrl.length - 1])) {
              candidateUrl = candidateUrl.slice(0, -1);
            }
            while (candidateUrl.endsWith(")")) {
              const opens = (candidateUrl.match(/\(/g) || []).length;
              const closes = (candidateUrl.match(/\)/g) || []).length;
              if (closes > opens) {
                candidateUrl = candidateUrl.slice(0, -1);
              } else {
                break;
              }
            }
            const safeUrl = getSafeHttpUrl(candidateUrl);
            if (safeUrl) {
              const a = d.createElement("a");
              a.className = "md-link";
              a.href = safeUrl;
              a.target = "_blank";
              a.rel = "noopener noreferrer";
              a.textContent = candidateUrl;
              targetEl.appendChild(a);
              i += candidateUrl.length;
              continue;
            }
          }
        }
      }

      // 6. Emphasis & Bold & Strikethrough
      if (ch === "*" || ch === "_" || ch === "~") {
        const prev = i > 0 ? input[i - 1] : "";

        // Bold + Italic (*** or ___)
        if (input.startsWith("***", i) || input.startsWith("___", i)) {
          const delim = input.slice(i, i + 3);
          const isUnderscore = delim[0] === "_";
          const nextAfterOpen = input[i + 3] || "";
          const openValid = nextAfterOpen && !/\s/.test(nextAfterOpen) && (!isUnderscore || !prev || !/[0-9a-zA-Z_]/.test(prev));
          if (openValid) {
            const closeIdx = findClosingDelimiter(input, i + 3, delim, isUnderscore);
            if (closeIdx > i + 3) {
              const strong = d.createElement("strong");
              const em = d.createElement("em");
              renderInlineNodes(input.slice(i + 3, closeIdx), em, d, options);
              strong.appendChild(em);
              targetEl.appendChild(strong);
              i = closeIdx + 3;
              continue;
            }
          }
        }

        // Bold (** or __)
        if (input.startsWith("**", i) || input.startsWith("__", i)) {
          const delim = input.slice(i, i + 2);
          const isUnderscore = delim[0] === "_";
          const nextAfterOpen = input[i + 2] || "";
          const openValid = nextAfterOpen && !/\s/.test(nextAfterOpen) && (!isUnderscore || !prev || !/[0-9a-zA-Z_]/.test(prev));
          if (openValid) {
            const closeIdx = findClosingDelimiter(input, i + 2, delim, isUnderscore);
            if (closeIdx > i + 2) {
              const strong = d.createElement("strong");
              renderInlineNodes(input.slice(i + 2, closeIdx), strong, d, options);
              targetEl.appendChild(strong);
              i = closeIdx + 2;
              continue;
            }
          }
        }

        // Strikethrough (~~)
        if (input.startsWith("~~", i)) {
          const nextAfterOpen = input[i + 2] || "";
          if (nextAfterOpen && !/\s/.test(nextAfterOpen)) {
            const closeIdx = findClosingDelimiter(input, i + 2, "~~", false);
            if (closeIdx > i + 2) {
              const del = d.createElement("del");
              renderInlineNodes(input.slice(i + 2, closeIdx), del, d, options);
              targetEl.appendChild(del);
              i = closeIdx + 2;
              continue;
            }
          }
        }

        // Italic (* or _)
        if (ch === "*" || ch === "_") {
          const isUnderscore = ch === "_";
          const nextAfterOpen = input[i + 1] || "";
          const openValid =
            nextAfterOpen &&
            nextAfterOpen !== ch &&
            !/\s/.test(nextAfterOpen) &&
            (!isUnderscore || !prev || !/[0-9a-zA-Z_]/.test(prev));
          if (openValid) {
            const closeIdx = findClosingDelimiter(input, i + 1, ch, isUnderscore);
            if (closeIdx > i + 1) {
              const em = d.createElement("em");
              renderInlineNodes(input.slice(i + 1, closeIdx), em, d, options);
              targetEl.appendChild(em);
              i = closeIdx + 1;
              continue;
            }
          }
        }
      }

      // 7. Plain text character
      appendPlain(ch);
      i++;
    }
  }

  function isFenceLine(line) {
    const match = line.match(/^\s{0,3}(`{3,}|~{3,})(.*)$/);
    if (!match) return null;
    const fence = match[1];
    const info = match[2].trim();
    if (fence[0] === "`" && info.includes("`")) return null;
    return { char: fence[0], length: fence.length, lang: info.split(/\s+/)[0] || "" };
  }

  function isHrLine(line) {
    return /^\s{0,3}([-*_])(?:\s*\1){2,}\s*$/.test(line);
  }

  function isHeadingLine(line) {
    return line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/);
  }

  function isListLine(line) {
    const match = line.match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
    if (!match) return null;
    return {
      indent: match[1].replace(/\t/g, "  ").length,
      ordered: /^\d+[.)]$/.test(match[2]),
      text: match[3],
    };
  }

  function isTableSeparatorLine(line) {
    const trimmed = line.trim();
    if (!trimmed.includes("|") && !trimmed.includes("-")) return false;
    return /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$/.test(trimmed);
  }

  function splitTableRow(line) {
    let trimmed = line.trim();
    if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
    if (trimmed.endsWith("|")) trimmed = trimmed.slice(0, -1);
    return trimmed.split("|").map((cell) => cell.trim());
  }

  function isBlockBoundary(lines, idx) {
    const line = lines[idx];
    if (!line.trim()) return true;
    if (isFenceLine(line)) return true;
    if (isHeadingLine(line)) return true;
    if (isHrLine(line)) return true;
    if (/^\s{0,3}>\s?/.test(line)) return true;
    if (isListLine(line)) return true;
    if (/^\s*\$\$/.test(line)) return true;
    if (
      idx + 1 < lines.length &&
      line.includes("|") &&
      isTableSeparatorLine(lines[idx + 1])
    ) {
      return true;
    }
    return false;
  }

  /**
   * Parse nested lists starting at lines[startIdx].
   */
  function parseListBlock(lines, startIdx) {
    const first = isListLine(lines[startIdx]);
    const baseIndent = first.indent;
    const ordered = first.ordered;
    const items = [];
    let i = startIdx;

    while (i < lines.length) {
      if (!lines[i].trim()) {
        // Look ahead: stay in list only if next non-blank line continues this list
        let j = i + 1;
        while (j < lines.length && !lines[j].trim()) j++;
        if (j < lines.length) {
          const nextItem = isListLine(lines[j]);
          if (nextItem && nextItem.indent >= baseIndent) {
            i = j;
            continue;
          }
        }
        break;
      }

      const marker = isListLine(lines[i]);
      if (marker) {
        if (marker.indent < baseIndent) break;
        if (marker.indent === baseIndent && marker.ordered === ordered) {
          const item = { textLines: [marker.text], sublists: [] };
          items.push(item);
          i++;

          // Gather wrapped continuation lines or nested sublists for this list item
          while (i < lines.length) {
            if (!lines[i].trim()) break;
            const nextMarker = isListLine(lines[i]);
            if (nextMarker) {
              if (nextMarker.indent > baseIndent) {
                const sub = parseListBlock(lines, i);
                item.sublists.push(sub.block);
                i = sub.nextIndex;
                continue;
              }
              break;
            }
            if (isFenceLine(lines[i]) || isHeadingLine(lines[i]) || isHrLine(lines[i])) {
              break;
            }
            const lineIndent = (lines[i].match(/^(\s*)/)[1] || "").replace(/\t/g, "  ").length;
            if (lineIndent > baseIndent) {
              item.textLines.push(lines[i].trim());
              i++;
              continue;
            }
            break;
          }
          continue;
        }
        if (marker.indent > baseIndent && items.length > 0) {
          const sub = parseListBlock(lines, i);
          items[items.length - 1].sublists.push(sub.block);
          i = sub.nextIndex;
          continue;
        }
        break;
      }
      break;
    }

    return {
      block: { type: "list", ordered, items },
      nextIndex: i,
    };
  }

  /**
   * Parse Markdown source into clean block nodes.
   */
  function parseMarkdownBlocks(markdownText) {
    const normalized = String(markdownText || "").replace(/\r\n?/g, "\n");
    const lines = normalized.split("\n");
    const blocks = [];
    let i = 0;

    while (i < lines.length) {
      const line = lines[i];

      if (!line.trim()) {
        i++;
        continue;
      }

      // 1. Fenced code block
      const fence = isFenceLine(line);
      if (fence) {
        const codeLines = [];
        i++;
        while (i < lines.length) {
          const closeMatch = lines[i].match(/^\s{0,3}(`{3,}|~{3,})\s*$/);
          if (closeMatch && closeMatch[1][0] === fence.char && closeMatch[1].length >= fence.length) {
            i++;
            break;
          }
          codeLines.push(lines[i]);
          i++;
        }
        blocks.push({
          type: "code",
          lang: fence.lang,
          code: codeLines.join("\n"),
        });
        continue;
      }

      // 2. Display math block ($$...$$)
      const singleLineMath = line.match(/^\s*\$\$(.+)\$\$\s*$/);
      if (singleLineMath) {
        blocks.push({ type: "mathBlock", expr: singleLineMath[1].trim() });
        i++;
        continue;
      }
      if (/^\s*\$\$\s*$/.test(line)) {
        const mathLines = [];
        i++;
        while (i < lines.length && !/^\s*\$\$\s*$/.test(lines[i])) {
          mathLines.push(lines[i]);
          i++;
        }
        if (i < lines.length) i++;
        if (mathLines.length > 0) {
          blocks.push({ type: "mathBlock", expr: mathLines.join(" ") });
        }
        continue;
      }

      // 3. Headings
      const heading = isHeadingLine(line);
      if (heading) {
        blocks.push({
          type: "heading",
          level: heading[1].length,
          text: heading[2].trim(),
        });
        i++;
        continue;
      }

      // 4. Horizontal rule
      if (isHrLine(line)) {
        blocks.push({ type: "hr" });
        i++;
        continue;
      }

      // 5. Blockquote
      if (/^\s{0,3}>\s?/.test(line)) {
        const quoteLines = [];
        while (i < lines.length && /^\s{0,3}>\s?/.test(lines[i])) {
          quoteLines.push(lines[i].replace(/^\s{0,3}>\s?/, ""));
          i++;
        }
        blocks.push({
          type: "blockquote",
          blocks: parseMarkdownBlocks(quoteLines.join("\n")),
        });
        continue;
      }

      // 6. GFM Pipe Table
      if (i + 1 < lines.length && line.includes("|") && isTableSeparatorLine(lines[i + 1])) {
        const headers = splitTableRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
          rows.push(splitTableRow(lines[i]));
          i++;
        }
        blocks.push({ type: "table", headers, rows });
        continue;
      }

      // 7. Ordered / Unordered List
      if (isListLine(line)) {
        const listResult = parseListBlock(lines, i);
        blocks.push(listResult.block);
        i = listResult.nextIndex;
        continue;
      }

      // 8. Paragraph
      const paraLines = [];
      while (i < lines.length) {
        if (paraLines.length > 0 && isBlockBoundary(lines, i)) {
          break;
        }
        paraLines.push(lines[i].replace(/\s+$/, ""));
        i++;
      }
      if (paraLines.length > 0) {
        blocks.push({
          type: "paragraph",
          lines: paraLines,
        });
      }
    }

    // Filter redundant decorative horizontal rules (leading, trailing, repeated, or adjacent to headings)
    const filtered = [];
    for (let idx = 0; idx < blocks.length; idx++) {
      const blk = blocks[idx];
      if (blk.type === "hr") {
        const prev = filtered.length > 0 ? filtered[filtered.length - 1] : null;
        const next = idx + 1 < blocks.length ? blocks[idx + 1] : null;
        if (!prev || !next || prev.type === "hr" || prev.type === "heading" || next.type === "heading" || next.type === "hr") {
          continue;
        }
      }
      filtered.push(blk);
    }

    return filtered;
  }

  function buildCodeBlockElement(lang, codeText, doc) {
    const d = getDoc(doc);
    const wrapper = d.createElement("div");
    wrapper.className = "md-code-block";

    const header = d.createElement("div");
    header.className = "md-code-header";

    const langSpan = d.createElement("span");
    langSpan.className = "md-code-lang";
    langSpan.textContent = lang ? lang.toLowerCase() : "code";

    const copyBtn = d.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "md-code-copy-btn";
    copyBtn.setAttribute("aria-label", "Copy code block");
    copyBtn.title = "Copy code";

    const copyLabel = d.createElement("span");
    copyLabel.textContent = "Copy";
    copyBtn.appendChild(createSvgIcon("copy", d));
    copyBtn.appendChild(copyLabel);

    copyBtn.addEventListener("click", () => {
      if (typeof navigator === "undefined" || !navigator.clipboard || !navigator.clipboard.writeText) {
        return;
      }
      navigator.clipboard.writeText(codeText).then(() => {
        copyBtn.replaceChildren(createSvgIcon("check", d), copyLabel);
        copyLabel.textContent = "Copied";
        setTimeout(() => {
          copyBtn.replaceChildren(createSvgIcon("copy", d), copyLabel);
          copyLabel.textContent = "Copy";
        }, 1600);
      }).catch(() => {});
    });

    header.appendChild(langSpan);
    header.appendChild(copyBtn);

    const pre = d.createElement("pre");
    pre.className = "md-code-pre";
    const code = d.createElement("code");
    code.className = "md-code";
    code.textContent = codeText;
    pre.appendChild(code);

    wrapper.appendChild(header);
    wrapper.appendChild(pre);
    return wrapper;
  }

  function renderListBlock(listBlock, doc) {
    const d = getDoc(doc);
    const listEl = d.createElement(listBlock.ordered ? "ol" : "ul");
    listEl.className = listBlock.ordered ? "md-list md-ol" : "md-list md-ul";

    listBlock.items.forEach((item) => {
      const li = d.createElement("li");
      li.className = "md-li";
      renderInlineNodes(item.textLines.join(" "), li, d);
      item.sublists.forEach((sub) => {
        li.appendChild(renderListBlock(sub, d));
      });
      listEl.appendChild(li);
    });

    return listEl;
  }

  function renderBlocksToContainer(blocks, containerEl, doc) {
    const d = getDoc(doc);

    blocks.forEach((blk) => {
      if (blk.type === "heading") {
        const tag = `h${Math.min(6, Math.max(1, blk.level))}`;
        const h = d.createElement(tag);
        h.className = `md-heading md-h${blk.level}`;
        renderInlineNodes(blk.text, h, d);
        containerEl.appendChild(h);
      } else if (blk.type === "paragraph") {
        const p = d.createElement("p");
        p.className = "md-p";
        blk.lines.forEach((line, lineIdx) => {
          if (lineIdx > 0) {
            p.appendChild(d.createElement("br"));
          }
          renderInlineNodes(line, p, d);
        });
        containerEl.appendChild(p);
      } else if (blk.type === "code") {
        containerEl.appendChild(buildCodeBlockElement(blk.lang, blk.code, d));
      } else if (blk.type === "mathBlock") {
        const div = d.createElement("div");
        div.className = "md-math-block";
        const span = d.createElement("span");
        span.className = "md-math";
        renderMathExpression(blk.expr, span, d);
        div.appendChild(span);
        containerEl.appendChild(div);
      } else if (blk.type === "list") {
        containerEl.appendChild(renderListBlock(blk, d));
      } else if (blk.type === "blockquote") {
        const bq = d.createElement("blockquote");
        bq.className = "md-blockquote";
        renderBlocksToContainer(blk.blocks, bq, d);
        containerEl.appendChild(bq);
      } else if (blk.type === "table") {
        const wrap = d.createElement("div");
        wrap.className = "md-table-wrap";
        const table = d.createElement("table");
        table.className = "md-table";

        const thead = d.createElement("thead");
        const headRow = d.createElement("tr");
        blk.headers.forEach((cell) => {
          const th = d.createElement("th");
          renderInlineNodes(cell, th, d);
          headRow.appendChild(th);
        });
        thead.appendChild(headRow);
        table.appendChild(thead);

        if (blk.rows.length > 0) {
          const tbody = d.createElement("tbody");
          blk.rows.forEach((row) => {
            const tr = d.createElement("tr");
            for (let c = 0; c < blk.headers.length; c++) {
              const td = d.createElement("td");
              renderInlineNodes(row[c] || "", td, d);
              tr.appendChild(td);
            }
            tbody.appendChild(tr);
          });
          table.appendChild(tbody);
        }

        wrap.appendChild(table);
        containerEl.appendChild(wrap);
      } else if (blk.type === "hr") {
        const hr = d.createElement("hr");
        hr.className = "md-hr";
        containerEl.appendChild(hr);
      }
    });
  }

  /**
   * Convert assistant Markdown text into a safe, formatted DOM container element.
   */
  function renderSafeMarkdownElement(markdownText, doc) {
    const d = getDoc(doc);
    const root = d.createElement("div");
    root.className = "message-markdown";
    const blocks = parseMarkdownBlocks(markdownText);
    if (blocks.length === 0 && markdownText) {
      const p = d.createElement("p");
      p.className = "md-p";
      p.textContent = String(markdownText);
      root.appendChild(p);
    } else {
      renderBlocksToContainer(blocks, root, d);
    }
    return root;
  }

  return {
    getSafeHttpUrl,
    isPlausibleInlineMath,
    parseMarkdownBlocks,
    renderMathExpression,
    renderInlineNodes,
    renderSafeMarkdownElement,
  };
});
