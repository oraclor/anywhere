#!/usr/bin/env python3
"""Convert upstream xingjiu29/Taobao Surge module to Anywhere Taobao.amod.

Standalone version for the oraclor/anywhere repo (run by GitHub Actions):
downloads Taobao.sgmodule + its JS files + the module icon from upstream,
converts, and writes Taobao.amod at the repo root. Deterministic output:
same upstream input produces a byte-identical file, so the workflow only
commits when something actually changed.

Conversion notes (verified against NodePassProject/Anywhere
Documentations/Module.md, Routing.md, MITM.md):
- Routing types: 0=IPv4 CIDR, 1=IPv6 CIDR, 2=Domain Suffix, 3=Domain Keyword.
  No exact-domain / AND / DEST-PORT / PROTOCOL / NOT types exist.
- Scripts cannot touch headers (only ctx.body is read back), so the
  [Header Rewrite] rules become native header-replace/delete ops.
- Map Local / URL-Rewrite reject become phase-0 scripts using
  Anywhere.respond.
- The 24 toggle arguments become [Parameter] pickers "[true, false]"
  (upstream defaults kept: tab_hide_shangou=false, rest true) read via
  Anywhere.params.get(); the shim rebuilds the original `k=v&k=v`
  $argument string from them.
- Script bodies are decompressed by the engine before process() runs and
  re-emitted as identity, so the shim does plain utf8 decode/encode only
  (per the official MITM worked example), no manual gzip handling.
- Module icon: upstream #!icon= is a 1024px PNG (~165KB); the .amod icon
  cap is 64KB decoded, so it is resized (512px, ~63KB) and embedded as
  both icon-light and icon-dark.

Upstream restructured 2026-12-11, then again by 2026-12-24 (sync broke
2026-12-24, fixed 2027-01-01): arguments 17->24 (hide_home_icon_bar +
21 tab_hide_* channel toggles + mine_hide_coupon_card; tab_hide_shangou
defaults false, rest true), AND rules 6->11, scripts 8->5 in a single
minified Taobao.js (TaobaoBadge.js / TaobaoGlobal.js gone), reject 6,
direct 3, header-rewrite 10 (two patterns), map-local 15, MITM
hostnames 5. Counts below assert the new structure so the next
upstream restructure fails loudly instead of silently shipping a
half-converted module.
"""
import base64
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

SG_URL = "https://raw.githubusercontent.com/xingjiu29/Taobao/main/Taobao.sgmodule"
JS_BASE = "https://raw.githubusercontent.com/xingjiu29/Taobao/refs/heads/main/"

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO_ROOT, "Taobao.amod")
TMP = tempfile.gettempdir()


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "oraclor-anywhere-sync/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def b64(text):
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def node_check(path):
    r = subprocess.run(["node", "--check", path], capture_output=True, text=True)
    if r.returncode != 0:
        print("SYNTAX FAIL:", path)
        print(r.stderr[:2000])
        sys.exit(1)
    print("syntax ok:", os.path.basename(path))


def fit_icon(raw_png):
    """Resize a PNG to fit the 64KB .amod icon cap. Returns PNG bytes."""
    if len(raw_png) <= 65536:
        return raw_png
    try:
        from PIL import Image
    except ImportError:
        sys.exit("icon too big (%d bytes) and Pillow is not installed" % len(raw_png))
    im = Image.open(io.BytesIO(raw_png)).convert("RGBA")
    for size in (512, 256, 192, 128):
        out = im.resize((size, size), Image.LANCZOS)
        buf = io.BytesIO()
        out.save(buf, format="PNG", optimize=True)
        if len(buf.getvalue()) <= 65536:
            print(f"icon resized to {size}px: {len(buf.getvalue())} bytes")
            return buf.getvalue()
    sys.exit("icon still too big after resizing")


def shim_header(arg_defaults):
    arg_json = json.dumps(arg_defaults)
    return """function process(ctx) {
  var __isResp = ctx.phase === "response";
  function __pairsToObj(pairs) {
    var o = {};
    for (var i = 0; i < pairs.length; i++) { o[pairs[i][0]] = pairs[i][1]; }
    return o;
  }
  var __bodyStr = Anywhere.codec.utf8.decode(ctx.body);
  var $request = {
    method: ctx.method,
    url: ctx.url,
    headers: __pairsToObj(ctx.headers),
    body: __bodyStr,
    bodyBytes: ctx.body
  };
  var $response = __isResp ? {
    status: ctx.status,
    headers: __pairsToObj(ctx.headers),
    body: __bodyStr,
    bodyBytes: ctx.body
  } : undefined;
  var console = {
    log: function (m) { try { Anywhere.log.info(String(m)); } catch (e) {} },
    info: function (m) { try { Anywhere.log.info(String(m)); } catch (e) {} },
    warn: function (m) { try { Anywhere.log.info(String(m)); } catch (e) {} },
    error: function (m) { try { Anywhere.log.info(String(m)); } catch (e) {} },
    debug: function (m) { try { Anywhere.log.info(String(m)); } catch (e) {} }
  };
  globalThis.$environment = { "surge-version": "6.0" };
  globalThis.$script = { startTime: Date.now() / 1000 };
  var $argument = (function () {
    var __defaults = """ + arg_json + """;
    var __parts = [];
    for (var __name in __defaults) {
      var __v = __defaults[__name];
      try {
        var __p = Anywhere.params.get(__name);
        if (__p !== undefined && __p !== null && __p !== "") __v = String(__p);
      } catch (e) {}
      __parts.push(__name + "=" + __v);
    }
    return __parts.join("&");
  })();
  function $done(result) {
    result = result || {};
    try {
      if (result.response) {
        var __rh = [];
        var __rhObj = result.response.headers || {};
        for (var __k in __rhObj) {
          if (Object.prototype.hasOwnProperty.call(__rhObj, __k)) __rh.push([__k, String(__rhObj[__k])]);
        }
        Anywhere.respond({
          status: (typeof result.response.status === "number" ? result.response.status : 200),
          headers: __rh,
          body: (typeof result.response.body === "string" ? result.response.body : "")
        });
      } else if (result.bodyBytes !== undefined && result.bodyBytes !== null) {
        var __tag = Object.prototype.toString.call(result.bodyBytes);
        if (__tag === "[object Uint8Array]") { ctx.body = result.bodyBytes; }
        else if (__tag === "[object ArrayBuffer]") { ctx.body = new Uint8Array(result.bodyBytes); }
        else if (typeof result.bodyBytes === "string") { ctx.body = result.bodyBytes; }
      } else if (typeof result.body === "string") {
        ctx.body = result.body;
      }
    } catch (e) {}
  }
"""


def wrap_js(filename, raw_js, arg_defaults):
    """Wrap one upstream JS file in the Anywhere process() shim.

    Old Taobao.js was a readable IIFE whose body is unwrapped byte-exact.
    Current upstream Taobao.js is a minified arrow IIFE on one line; the
    whole file becomes the process() body and runs as-is.
    """
    if raw_js.startswith("(function () {\n"):
        stripped = raw_js.rstrip("\n")
        assert stripped.endswith("})();"), (filename, stripped[-20:])
        js_lines = raw_js.splitlines()
        assert js_lines[0] == "(function () {" and js_lines[-1] == "})();", filename
        body = "\n".join(js_lines[1:-1])
        assert "$done({});" in body.splitlines()[-1], filename
        assert "(function () {" not in body, filename
    else:
        body = raw_js.rstrip("\n")
        assert "$done(" in body, filename
    wrapped = shim_header(arg_defaults) + body + "\n}\n"
    path = os.path.join(TMP, "taobao-" + filename.replace(".js", "") + ".anywhere.js")
    with open(path, "w", encoding="utf-8") as f:
        f.write(wrapped)
    node_check(path)
    return wrapped


def main():
    sg = fetch(SG_URL).decode("utf-8")
    lines = sg.splitlines()

    # ---- module header ----
    desc = ""
    arg_defaults = {}
    icon_url = ""
    for ln in lines:
        if ln.startswith("#!desc="):
            desc = ln[len("#!desc="):]
        if ln.startswith("#!arguments="):
            arg_defaults = dict(p.split(":", 1) for p in ln[len("#!arguments="):].split(","))
        if ln.startswith("#!icon="):
            icon_url = ln[len("#!icon="):].strip()
    assert len(arg_defaults) == 24, f"expected 24 args, got {len(arg_defaults)}: {list(arg_defaults)}"
    assert set(arg_defaults.values()) <= {"true", "false"}, arg_defaults
    assert [k for k, v in arg_defaults.items() if v == "false"] == ["tab_hide_shangou"], arg_defaults
    assert icon_url.startswith("http"), f"no icon URL in sgmodule: {icon_url!r}"
    icon_bytes = fit_icon(fetch(icon_url))
    assert icon_bytes[:8] == b"\x89PNG\r\n\x1a\n", "icon is not PNG"
    b64_icon = base64.b64encode(icon_bytes).decode("ascii")

    # ---- sections ----
    sections = {}
    cur = None
    for ln in lines:
        m = re.match(r"^\[(.+)\]$", ln.strip())
        if m:
            cur = m.group(1)
            sections[cur] = []
        elif cur is not None:
            sections[cur].append(ln)

    # ---- [Rule] -> two routing sets ----
    reject_rules, direct_rules, dropped = [], [], []
    for ln in sections["Rule"]:
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith("AND,"):
            dropped.append(ln)
            continue
        parts = ln.split(",")
        kind, val, action = parts[0], parts[1], parts[2]
        if kind in ("DOMAIN", "DOMAIN-SUFFIX"):
            rule = f"2, {val}"
        elif kind == "IP-CIDR":
            rule = f"0, {val}"
        else:
            dropped.append(ln)
            continue
        (reject_rules if action == "REJECT" else direct_rules).append(rule)
    assert len(dropped) == 11, f"dropped {len(dropped)}"
    assert len(reject_rules) == 6, reject_rules
    assert len(direct_rules) == 3, direct_rules

    # ---- [URL Rewrite] ----
    rw_lines = [l.strip() for l in sections["URL Rewrite"] if l.strip()]
    assert len(rw_lines) == 1 and rw_lines[0].endswith(" - reject")
    reject_pattern = rw_lines[0].split()[0]  # first token is the URL regex

    # ---- [Map Local] ----
    ml_patterns = []
    for ln in sections["Map Local"]:
        ln = ln.strip()
        if not ln:
            continue
        assert ' data="{}"' in ln and 'header="Content-Type: application/json"' in ln
        # first token is the URL regex; later tokens (e.g. data-type=text) are Surge-only
        ml_patterns.append(ln.split()[0])
    assert len(ml_patterns) == 15, len(ml_patterns)

    # ---- [Header Rewrite] -> native header ops, faithful to upstream ----
    hr_lines = [l.strip() for l in sections["Header Rewrite"] if l.strip()]
    assert len(hr_lines) == 10, len(hr_lines)
    hr_ops = []  # (pattern, op_code, header, value_or_None)
    for ln in hr_lines:
        m = re.match(r"^http-request (\S+) header-(replace|del) (\S+)(?: (\S+))?$", ln)
        assert m, ln
        pattern, op, header, value = m.group(1), m.group(2), m.group(3), m.group(4)
        if op == "replace":
            assert value, ln
            hr_ops.append((pattern, 3, header, value))
        else:
            hr_ops.append((pattern, 2, header, None))
    assert len({p for p, _, _, _ in hr_ops}) == 2, "expected two header-rewrite patterns"

    # ---- [Script] ----
    # Surge line: Name = type=..., pattern=REGEX, requires-body=1,
    # [binary-body-mode=0,] timeout=N, [argument="..."], script-path=URL
    # The pattern regex itself may contain commas, so it ends at the first
    # ", <known Surge parameter>=" boundary; script-path is extracted
    # separately. The per-script argument="k=true&..." string is the
    # all-true default the shim already rebuilds from [Parameter] pickers.
    scripts = []  # (name, phase, pattern, js_filename)
    for ln in sections["Script"]:
        ln = ln.strip()
        if not ln:
            continue
        m = re.match(r"^(.+?) = type=(http-request|http-response), ?pattern=", ln)
        assert m, ln
        name = m.group(1)
        phase = "0" if m.group(2) == "http-request" else "1"
        rest = ln[m.end():]
        pm = re.match(
            r"(.+?), ?(?:requires-body|binary-body-mode|timeout|argument|script-path|max-size|engine)=",
            rest)
        assert pm, ln
        pattern = pm.group(1)
        assert ", " not in pattern, (name, pattern)
        sm = re.search(r"script-path=(\S+)", ln)
        assert sm, ln
        js_filename = sm.group(1).rsplit("/", 1)[-1]
        scripts.append((name, phase, pattern, js_filename))
    assert len(scripts) == 5, scripts
    assert scripts[0][1] == "0", scripts[0]
    assert all(s[1] == "1" for s in scripts[1:])
    js_files = sorted({s[3] for s in scripts})
    assert js_files == ["Taobao.js"], js_files

    # ---- [MITM] hostnames ----
    mitm_lines = [l.strip() for l in sections["MITM"] if l.strip()]
    assert len(mitm_lines) == 1 and mitm_lines[0].startswith("hostname = ")
    hostnames = mitm_lines[0][len("hostname = "):].replace("%APPEND% ", "").split(", ")
    assert len(hostnames) == 5, hostnames

    # ---- fetch + wrap each JS file ----
    wrapped_by_file = {}
    for js_filename in js_files:
        raw_js = fetch(JS_BASE + js_filename).decode("utf-8")
        wrapped_by_file[js_filename] = wrap_js(js_filename, raw_js, arg_defaults)
    assert "tab_hide_shangou" in wrapped_by_file["Taobao.js"]
    assert "newfacerecommend" in wrapped_by_file["Taobao.js"]

    respond_js = """function process(ctx) {
  Anywhere.respond({ status: 200, headers: [["Content-Type", "application/json"]], body: "{}" });
}
"""
    respond_path = os.path.join(TMP, "taobao-respond.anywhere.js")
    with open(respond_path, "w", encoding="utf-8") as f:
        f.write(respond_js)
    node_check(respond_path)

    b64_by_file = {name: b64(w) for name, w in wrapped_by_file.items()}
    b64_respond = b64(respond_js)

    # ---- assemble .amod ----
    short_desc = "移除开屏广告与弹窗广告，精简首页/我的/搜索/商详/下单/闪购页（移植自杏九 Taobao Surge 模块）"
    out_lines = []
    out_lines.append("name = 淘宝去广告")
    out_lines.append(f"description = {short_desc}")
    out_lines.append(f"icon-light = {b64_icon}")
    out_lines.append(f"icon-dark = {b64_icon}")
    out_lines.append("")
    out_lines.append("[Routing]")
    out_lines.append("name = 淘宝广告拦截")
    out_lines.append("routing = 2")
    out_lines.extend(reject_rules)
    out_lines.append("")
    out_lines.append("[Routing]")
    out_lines.append("name = 淘宝直连")
    out_lines.append("routing = 1")
    out_lines.extend(direct_rules)
    out_lines.append("")
    out_lines.append("[MITM]")
    out_lines.append("name = 淘宝去广告")
    out_lines.append("hostname = " + ", ".join(hostnames))
    out_lines.append(f"0, 100, {reject_pattern}, {b64_respond}")
    for pat in ml_patterns:
        out_lines.append(f"0, 100, {pat}, {b64_respond}")
    for pattern, op_code, header, value in hr_ops:
        if op_code == 3:
            out_lines.append(f"0, 3, {pattern}, {header}, {value}")
        else:
            out_lines.append(f"0, 2, {pattern}, {header}")
    for _name, phase, pat, js_filename in scripts:
        out_lines.append(f"{phase}, 100, {pat}, {b64_by_file[js_filename]}")
    out_lines.append("")
    out_lines.append("[Parameter]")
    for n, default in arg_defaults.items():
        out_lines.append(f'1, 0, {n}, {n}, , {default}, "[true, false]"')

    amod = "\n".join(out_lines) + "\n"
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(amod)

    # ---- validation ----
    size = len(amod.encode("utf-8"))
    print("amod size:", size, "bytes (limit 921600)")
    assert size < 900 * 1024, "too big"
    assert "[Routing]" in amod and "[MITM]" in amod and "[Parameter]" in amod
    assert "icon-light = " in amod and "icon-dark = " in amod
    assert amod.count("icon-light = ") == 1 and amod.count("icon-dark = ") == 1
    n_rules = 0
    n_script_rules = 0
    for ln in amod.splitlines():
        if ln[:2] in ("0,", "1,") and ", 100, " in ln:
            parts = ln.split(", ", 3)
            assert len(parts) == 4, "bad rule line: " + ln[:80]
            assert ", " not in parts[2], "pattern contains ', ': " + parts[2][:60]
            raw = base64.b64decode(parts[3]).decode("utf-8")
            assert raw.startswith("function process(ctx)"), "bad script head"
            n_script_rules += 1
        elif re.match(r"^[01], [123], ", ln):
            n_rules += 1  # native header ops only (routing IP + params excluded)
    print("native MITM rules:", n_rules, "| script MITM rules:", n_script_rules)
    assert n_script_rules == 21, n_script_rules  # 1 reject + 15 maplocal + 5 taobao
    assert n_rules == 10, n_rules  # header ops: 2 patterns x (1 replace + 4 delete)
    for h in hostnames:
        assert h in amod, h
    for _n, _p, pat, _f in scripts:
        assert pat in amod, pat
    for pat in ml_patterns:
        assert pat in amod, pat
    assert reject_pattern in amod
    for n, default in arg_defaults.items():
        assert f'1, 0, {n}, {n}, , {default}, "[true, false]"' in amod, n
    print("routing reject rules:", len(reject_rules), "| direct rules:", len(direct_rules))
    print("dropped AND rules:", len(dropped))
    print("parameters:", len(arg_defaults))
    print("OK:", OUT)


if __name__ == "__main__":
    main()
