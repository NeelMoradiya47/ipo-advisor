"""Password lock for the hosted report.

The report is encrypted here (AES-256-GCM, key derived from the password with
PBKDF2-SHA256) and decrypted in the reader's browser. The web host only ever
stores the encrypted text, so the link is useless without the password.
"""
import base64
import json
import os

ITERATIONS = 600_000


def _key(password, salt):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt,
                      iterations=ITERATIONS).derive(password.encode("utf-8"))


def encrypt(data, password):
    """bytes -> dict of base64 strings that decrypt() and the lock page understand."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, iv = os.urandom(16), os.urandom(12)
    sealed = AESGCM(_key(password, salt)).encrypt(iv, data, None)
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    return {"salt": b64(salt), "iv": b64(iv), "data": b64(sealed), "iter": ITERATIONS}


def decrypt(box, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    d = lambda s: base64.b64decode(s)
    return AESGCM(_key(password, d(box["salt"]))).decrypt(d(box["iv"]), d(box["data"]), None)


def locked_page(report_html, password):
    """The page that is actually uploaded: a password box around the encrypted report."""
    box = json.dumps(encrypt(report_html.encode("utf-8"), password))
    return PAGE.replace("__BOX__", box)


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>IPO advisor</title>
<style>
:root{--bg:#f3f4f8;--surface:#fff;--ink:#151a2e;--muted:#5a6079;--line:#dde0ea;--accent:#2946c9;--bad:#b42324}
@media (prefers-color-scheme: dark){:root{color-scheme:dark;--bg:#0f1117;--surface:#181b25;--ink:#eceef6;--muted:#a3a9be;--line:#2b3042;--accent:#8fa5ff;--bad:#ff8b86}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
#gate{max-width:380px;margin:12vh auto 0;padding:0 16px;display:none}
#gate form{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:22px;display:flex;flex-direction:column;gap:14px}
h1{font-size:22px;margin:0}
p{margin:0;color:var(--muted);font-size:15px}
label{font-size:14px;color:var(--muted);display:flex;flex-direction:column;gap:6px}
label.row{flex-direction:row;align-items:center;gap:8px}
input[type=password]{font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}
button{font:inherit;font-weight:600;padding:10px 14px;border:0;border-radius:8px;background:var(--accent);color:var(--bg);cursor:pointer}
input:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#err{color:var(--bad);font-size:14px;min-height:1.3em}
</style>
</head>
<body>
<div id="gate">
  <form id="form">
    <h1>IPO advisor</h1>
    <p>This report is locked. Enter the password to open it.</p>
    <label>Password<input type="password" id="pw" autocomplete="current-password" required></label>
    <label class="row"><input type="checkbox" id="keep" checked> Remember on this device</label>
    <button type="submit" id="go">Open report</button>
    <div id="err" role="alert"></div>
  </form>
</div>
<script>
const BOX = __BOX__;
const KEY = "ipo-advisor-password";
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

async function open(password) {
  const material = await crypto.subtle.importKey("raw", new TextEncoder().encode(password), "PBKDF2", false, ["deriveKey"]);
  const key = await crypto.subtle.deriveKey(
    {name: "PBKDF2", salt: bytes(BOX.salt), iterations: BOX.iter, hash: "SHA-256"},
    material, {name: "AES-GCM", length: 256}, false, ["decrypt"]);
  const plain = await crypto.subtle.decrypt({name: "AES-GCM", iv: bytes(BOX.iv)}, key, bytes(BOX.data));
  return new TextDecoder().decode(plain);
}

function show(html, remembered) {
  const doc = new DOMParser().parseFromString(html, "text/html");
  document.head.innerHTML = doc.head.innerHTML;
  document.body.innerHTML = doc.body.innerHTML;
  // With a remembered password the page reloads itself to pick up each new refresh.
  if (remembered) setTimeout(() => location.reload(), 5 * 60 * 1000);
}

function saved() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }

(async () => {
  const gate = document.getElementById("gate");
  const stored = saved();
  if (stored) {
    try { show(await open(stored), true); return; }
    catch (e) { try { localStorage.removeItem(KEY); } catch (e2) {} }
  }
  gate.style.display = "block";
  document.getElementById("form").addEventListener("submit", async ev => {
    ev.preventDefault();
    const err = document.getElementById("err"), go = document.getElementById("go");
    const password = document.getElementById("pw").value;
    const keep = document.getElementById("keep").checked;
    err.textContent = ""; go.disabled = true; go.textContent = "Opening...";
    try {
      const html = await open(password);
      if (keep) { try { localStorage.setItem(KEY, password); } catch (e) {} }
      show(html, keep);
    } catch (e) {
      err.textContent = "Wrong password. Try again.";
      go.disabled = false; go.textContent = "Open report";
    }
  });
})();
</script>
</body>
</html>
"""
