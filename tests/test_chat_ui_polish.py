"""Tests for PyCraft chat composer layout, safe Markdown rendering, and natural assistant prompt."""

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from google.genai import types

from app.agent import CHAT_SYSTEM_INSTRUCTION, run_agent_loop
from app.main import app


NODE_MARKDOWN_HARNESS = r"""
const md = require("./app/static/markdown.js");

function createMockDoc() {
  class MockNode {
    constructor(nodeType, nodeName) {
      this.nodeType = nodeType;
      this.nodeName = nodeName;
      this.childNodes = [];
      this.attributes = {};
      this.className = "";
    }
    get firstChild() { return this.childNodes[0] || null; }
    get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
    appendChild(child) {
      this.childNodes.push(child);
      return child;
    }
    replaceChildren(...nodes) {
      this.childNodes = [...nodes];
    }
    setAttribute(k, v) {
      this.attributes[k] = String(v);
      if (k === "class") this.className = String(v);
    }
    getAttribute(k) {
      return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null;
    }
    addEventListener() {}
    set textContent(val) {
      this.childNodes = val ? [{ nodeType: 3, nodeValue: String(val), textContent: String(val) }] : [];
    }
    get textContent() {
      return this.childNodes.map((c) => (c.nodeType === 3 ? c.nodeValue : c.textContent)).join("");
    }
  }

  return {
    createElement(tag) {
      const el = new MockNode(1, String(tag).toLowerCase());
      el.tagName = el.nodeName.toUpperCase();
      return el;
    },
    createElementNS(ns, tag) {
      const el = new MockNode(1, String(tag).toLowerCase());
      el.namespaceURI = ns;
      el.tagName = el.nodeName;
      return el;
    },
    createTextNode(text) {
      return { nodeType: 3, nodeValue: String(text), textContent: String(text) };
    },
  };
}

function collectByTag(node, tag, out = []) {
  if (!node || node.nodeType !== 1) return out;
  if (node.nodeName === tag) out.push(node);
  for (const ch of node.childNodes) collectByTag(ch, tag, out);
  return out;
}

const assert = (cond, msg) => {
  if (!cond) {
    console.error("ASSERTION FAILED:", msg);
    process.exit(1);
  }
};

const doc = createMockDoc();

// 1. Headings, bold, italic, nested bold in italic, lists, snake_case preservation
const basic = md.renderSafeMarkdownElement(
  "### Key Points\n---\n\nHere is **bold**, *italic*, *hello **world***, and `my_var_name` plus foo_bar_baz.\n\n- First item\n  - Sub item\n- Second item\n\n1. Step one\n2. Step two\n\n---",
  doc
);
assert(collectByTag(basic, "h3").length === 1, "Expected 1 h3 heading");
assert(collectByTag(basic, "hr").length === 0, "Decorative hrs near heading/end must be omitted");
assert(collectByTag(basic, "strong").some((el) => el.textContent === "bold"), "Expected bold text");
assert(collectByTag(basic, "strong").some((el) => el.textContent === "world"), "Expected nested bold inside italic");
assert(basic.textContent.includes("foo_bar_baz"), "snake_case must not be stripped");
assert(collectByTag(basic, "em").every((el) => el.textContent !== "bar"), "snake_case must not create <em>");
assert(collectByTag(basic, "ul").length === 2, "Expected outer + nested ul");
assert(collectByTag(basic, "ol").length === 1, "Expected ol");

// 2. Meaningful mid-prose hr preserved once, repeated hrs collapsed
const hrMid = md.renderSafeMarkdownElement("Paragraph one.\n\n---\n---\n\nParagraph two.", doc);
assert(collectByTag(hrMid, "hr").length === 1, "Expected 1 middle hr between prose paragraphs");

// 3. Fenced code block preserves indentation and raw angle brackets safely
const codeSample = "```python\ndef greet(name):\n    if name:\n        return '<script>alert(1)</script>'\n```";
const codeTree = md.renderSafeMarkdownElement(codeSample, doc);
const pres = collectByTag(codeTree, "pre");
assert(pres.length === 1, "Expected 1 <pre>");
assert(pres[0].textContent.includes("    if name:\n        return '<script>alert(1)</script>'"), "Indentation and literal tags preserved");
assert(collectByTag(codeTree, "script").length === 0, "No script element inside code block");

// 4. Math rendering ($O(n^2)$ without $ delimiters) while keeping currency & shell variables intact
const mathTree = md.renderSafeMarkdownElement(
  "Time complexity is $O(n^2)$ or $O(n \\log n)$, with $\\alpha \\le \\beta$. Costs $5 and $10; check $HOME.",
  doc
);
const sups = collectByTag(mathTree, "sup");
assert(sups.length === 1 && sups[0].textContent === "2", "Expected O(n^2) to use <sup>2</sup>");
assert(!mathTree.textContent.includes("$O("), "Dollar signs must be removed from rendered math");
assert(mathTree.textContent.includes("\u03b1 \u2264 \u03b2"), "Expected alpha <= beta unicode symbols");
assert(mathTree.textContent.includes("$5 and $10"), "Currency $5 and $10 must stay literal");
assert(mathTree.textContent.includes("$HOME"), "Shell variable $HOME must stay literal");

// 5. Links safety: http/https allowed cleanly (including parens), javascript:/data: blocked
const linkTree = md.renderSafeMarkdownElement(
  "Docs: [PyCraft](https://example.com/wiki/Sort_(algo)) and [Evil](javascript:alert(1)) and [Data](data:text/html,hi)",
  doc
);
const links = collectByTag(linkTree, "a");
assert(links.length === 1, "Only safe http/https link should render as <a>");
assert(links[0].href === "https://example.com/wiki/Sort_(algo)", "Balanced parentheses in URL preserved");
assert(links[0].target === "_blank" && links[0].rel === "noopener noreferrer", "Safe external link attributes required");
assert(linkTree.textContent.includes("Evil") && linkTree.textContent.includes("Data"), "Unsafe links retain safe label text");

// 6. XSS prevention: script, img, svg tags render purely as inert text
const xssTree = md.renderSafeMarkdownElement(
  "Test: <script>window.__xss=1</script> <img src=x onerror=alert(1)>",
  doc
);
assert(collectByTag(xssTree, "script").length === 0, "No <script> elements created");
assert(collectByTag(xssTree, "img").length === 0, "No <img> elements created");
assert(xssTree.textContent.includes("<script>window.__xss=1</script>"), "Script text visible literally and inert");

console.log(JSON.stringify({ ok: true }));
"""


class ChatUiPolishTests(unittest.TestCase):
    """Verify composer layout, safe Markdown renderer, CSS, and natural chat instructions."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.repo_root = Path(__file__).resolve().parent.parent

    def test_index_loads_local_markdown_renderer_and_accessible_composer(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        html = res.text

        # Local script order: markdown.js before app.js, no remote CDNs
        md_idx = html.find('<script src="/static/markdown.js"></script>')
        app_idx = html.find('<script src="/static/app.js"></script>')
        self.assertGreater(md_idx, -1)
        self.assertGreater(app_idx, md_idx)
        self.assertNotIn("https://", html)
        self.assertNotIn("http://", html)

        # Clean accessible send button without emojis
        self.assertIn('id="send-button"', html)
        self.assertIn('aria-label="Send message"', html)
        self.assertIn('<div class="composer-box">', html)

    def test_markdown_static_asset_has_no_unsafe_dom_sinks(self):
        res = self.client.get("/static/markdown.js")
        self.assertEqual(res.status_code, 200)
        js = res.text
        self.assertIn("renderSafeMarkdownElement", js)
        self.assertIsNone(re.search(r"\b(innerHTML|outerHTML)\b", js))
        self.assertIsNone(re.search(r"\b(insertAdjacentHTML|document\.write)\b", js))

    def test_styles_keep_single_composer_container_and_markdown_styles(self):
        css = (self.repo_root / "app" / "static" / "styles.css").read_text(encoding="utf-8")

        # Composer uses flex/grid gap, static flow button, outer focus outline, and no textarea inner border
        self.assertIn(".composer-box:has(.message-input:focus-visible)", css)
        self.assertIn(".composer-box .message-input:focus-visible", css)
        self.assertIn("position: static;", css)
        self.assertIn("--bg-app: #000000;", css)

        # Markdown & bubble wrapping classes
        self.assertIn(".message-row.assistant .message-bubble.formatted-markdown", css)
        self.assertIn(".md-code-block", css)
        self.assertIn(".md-inline-code", css)
        self.assertIn(".md-link", css)
        self.assertIn(".md-math", css)

    def test_app_js_formats_assistant_messages_and_keeps_user_plain_text(self):
        js = (self.repo_root / "app" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn('role === "assistant"', js)
        self.assertIn("renderSafeMarkdownElement", js)
        self.assertIn("bubble.textContent = safeText;", js)

    def test_markdown_renderer_behavior_in_node(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("Node.js binary not available for JS Markdown harness")

        proc = subprocess.run(
            [node_bin, "-e", NODE_MARKDOWN_HARNESS],
            cwd=str(self.repo_root),
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, msg=f"Node harness failed: {proc.stderr}\n{proc.stdout}")
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(data.get("ok"))

    def test_chat_system_instruction_promotes_natural_uncluttered_replies(self):
        lower = CHAT_SYSTEM_INSTRUCTION.lower()
        self.assertIn("natural, conversational tone", lower)
        self.assertIn("short, readable paragraphs by default", lower)
        self.assertIn("match your level of detail", lower)
        self.assertIn("avoid unnecessary markdown decorations", lower)
        self.assertIn("repeated horizontal separators", lower)
        self.assertIn("emojis", lower)

        # Preserved workspace & safety rules
        self.assertIn("list_workspace_files" if "list_workspace_files" in lower else "tools to list files", lower)
        self.assertIn("delete `{path}`? this cannot be undone.", lower)
        self.assertIn("explicit user confirmation", lower)


class AgentPromptTransmissionTests(unittest.IsolatedAsyncioTestCase):
    """Confirm run_agent_loop passes CHAT_SYSTEM_INSTRUCTION to Gemini."""

    async def test_run_agent_loop_sends_natural_chat_system_instruction(self):
        mock_response = MagicMock()
        mock_response.function_calls = None
        mock_response.text = "A process has its own memory space, while threads share memory."
        mock_response.candidates = [MagicMock(content=MagicMock(parts=[]))]

        captured = {}

        def fake_generate_content(**kwargs):
            captured["config"] = kwargs.get("config")
            return mock_response

        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = fake_generate_content

        contents = [types.Content(role="user", parts=[types.Part.from_text(text="Compare process vs thread")])]
        reply, tools, modified, modified_paths = await run_agent_loop(
            client=mock_client,
            model_name="gemini-3.5-flash-lite",
            contents=contents,
            user_prompt="Compare process vs thread",
            conversation_history=[],
        )

        self.assertIn("process has its own memory space", reply)
        self.assertEqual(tools, [])
        self.assertFalse(modified)
        self.assertEqual(modified_paths, [])
        self.assertEqual(captured["config"].system_instruction, CHAT_SYSTEM_INSTRUCTION)


if __name__ == "__main__":
    unittest.main()
