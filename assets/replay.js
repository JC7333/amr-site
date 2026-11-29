/* Page Démo : rejoue la session enregistrée et la vérifie dans le navigateur.
   Tout le contenu est déjà dans la page (lisible sans JavaScript) ; ce script
   l'affiche pas à pas et contrôle le fichier de la session. Rien n'est envoyé :
   le zip est lu sur ce site, son empreinte et ses signatures Ed25519 sont
   vérifiées par le navigateur (WebCrypto, DecompressionStream). */
(function () {
  "use strict";

  /* ---------- Rejeu ---------- */
  var replay = document.getElementById("rejeu");
  var timer = null;
  function events() { return Array.prototype.slice.call(replay.querySelectorAll(".ev")); }
  function stop() { if (timer) { clearTimeout(timer); timer = null; } }
  function show(key, animate) {
    stop();
    var list = events(), queue = [];
    list.forEach(function (ev) {
      var keep = key === "all" || ev.getAttribute("data-case").split(" ").indexOf(key) >= 0;
      ev.hidden = !keep;
      ev.classList.remove("pending");
      if (keep && animate) { ev.classList.add("pending"); queue.push(ev); }
    });
    Array.prototype.forEach.call(replay.querySelectorAll(".chapter"), function (ch) {
      ch.hidden = !ch.querySelector(".ev:not([hidden])");
    });
    Array.prototype.forEach.call(replay.querySelectorAll(".case"), function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-show") === key ? "true" : "false");
    });
    (function next() {
      var ev = queue.shift();
      if (!ev) return;
      ev.classList.remove("pending");
      timer = setTimeout(next, 900);
    })();
  }
  if (replay) {
    var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.getElementById("cases").hidden = false;
    Array.prototype.forEach.call(replay.querySelectorAll(".case"), function (b) {
      b.addEventListener("click", function () { show(b.getAttribute("data-show"), !still); });
    });
    if (!still && !location.hash) show("all", true);
  }

  /* ---------- Vérification de la session ---------- */
  var root = document.getElementById("session-check");
  if (!root) return;
  var text = JSON.parse(document.getElementById("session-text").textContent);
  var outcome = document.getElementById("session-outcome");
  var tamper = document.getElementById("session-tamper");

  function el(tag, cls, content) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (content !== undefined) node.textContent = content;
    return node;
  }
  function icon(kind) { return document.getElementById("icon-" + kind).content.firstElementChild.cloneNode(true); }
  function step(kind, title, lines) {
    var box = el("div", "step step-" + kind);
    box.appendChild(icon(kind));
    var body = el("div");
    body.appendChild(el("h2", "", title));
    (lines || []).forEach(function (line) { body.appendChild(el("p", "", line)); });
    box.appendChild(body);
    outcome.appendChild(box);
  }
  function bytes(b64u) {
    var b64 = b64u.replace(/-/g, "+").replace(/_/g, "/");
    while (b64.length % 4) b64 += "=";
    var bin = atob(b64), out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  function hex(buf) {
    return Array.prototype.map.call(new Uint8Array(buf), function (b) { return ("0" + b.toString(16)).slice(-2); }).join("");
  }
  var enc = new TextEncoder(), dec = new TextDecoder();

  /* Lecture d'un zip (répertoire central), fichiers stockés ou compressés (deflate). */
  async function unzip(buf, wanted) {
    var v = new DataView(buf), end = -1;
    for (var i = buf.byteLength - 22; i >= Math.max(0, buf.byteLength - 65557); i--) {
      if (v.getUint32(i, true) === 0x06054b50) { end = i; break; }
    }
    if (end < 0) throw new Error("zip");
    var count = v.getUint16(end + 10, true), pos = v.getUint32(end + 16, true), files = {};
    for (var n = 0; n < count; n++) {
      if (v.getUint32(pos, true) !== 0x02014b50) throw new Error("zip");
      var method = v.getUint16(pos + 10, true), size = v.getUint32(pos + 20, true);
      var nameLen = v.getUint16(pos + 28, true), extraLen = v.getUint16(pos + 30, true), commentLen = v.getUint16(pos + 32, true);
      var local = v.getUint32(pos + 42, true);
      var name = dec.decode(new Uint8Array(buf, pos + 46, nameLen));
      if (wanted.indexOf(name) >= 0) {
        var start = local + 30 + v.getUint16(local + 26, true) + v.getUint16(local + 28, true);
        var data = new Uint8Array(buf, start, size);
        if (method === 8) {
          var stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
          data = new Uint8Array(await new Response(stream).arrayBuffer());
        } else if (method !== 0) throw new Error("zip");
        files[name] = dec.decode(data);
      }
      pos += 46 + nameLen + extraLen + commentLen;
    }
    return files;
  }

  async function ed25519(x, signature, message) {
    var key = await crypto.subtle.importKey("jwk", { kty: "OKP", crv: "Ed25519", x: x }, { name: "Ed25519" }, false, ["verify"]);
    return crypto.subtle.verify({ name: "Ed25519" }, key, signature, enc.encode(message));
  }

  async function run() {
    outcome.replaceChildren();
    var started = performance.now(), buf;
    try {
      var answer = await fetch(root.getAttribute("data-zip"));
      if (!answer.ok) throw new Error();
      buf = await answer.arrayBuffer();
    } catch (err) { step("no", text.loadError); return; }
    /* Un octet changé dans les données du premier fichier du zip (agent/installation-1.jsonl),
       que la vérification des signatures ne relit pas : seule l'empreinte doit le voir. */
    if (tamper.checked) { buf = buf.slice(0); new Uint8Array(buf)[100] ^= 1; }
    try {
      var digest = hex(await crypto.subtle.digest("SHA-256", buf));
      var expected = root.getAttribute("data-sha256");
      step(digest === expected ? "ok" : "no", digest === expected ? text.zipOk : text.zipBad, ["SHA-256 " + digest]);
      var files = await unzip(buf, root.getAttribute("data-files").split(" "));
      var proof = JSON.parse(files["registre/preuve.json"]);
      var registry = JSON.parse(files["registre/cle-publique-registre.json"]).public_key_jwk;
      var ps = proof.mandate.principal_signature, rv = proof.mandate.revocation.principal_signature;
      var payload = tamper.checked ? ps.payload.replace('"duration_hours":24.0', '"duration_hours":240.0') : ps.payload;
      var okMandate = await ed25519(ps.public_key, bytes(ps.signature), payload);
      step(okMandate ? "ok" : "no", okMandate ? text.mandateOk : text.mandateBad, [ps.key_id + " · " + proof.mandate.id]);
      var okRevoke = await ed25519(ps.public_key, bytes(rv.signature), rv.payload);
      step(okRevoke ? "ok" : "no", okRevoke ? text.revokeOk : text.revokeBad, [rv.signed_at]);
      var tokens = [];
      files["registre/journal-registre-agent.jsonl"].split("\n").forEach(function (line) {
        if (!line.trim()) return;
        var row = JSON.parse(line), msg;
        if (row.sens !== "serveur>client") return;
        try { msg = JSON.parse(row.brut); } catch (e) { return; }
        ((msg.result && msg.result.content) || []).forEach(function (c) {
          if (c.type !== "text" || c.text.indexOf('"token"') < 0) return;
          try { tokens.push(JSON.parse(c.text).token); } catch (e) { /* pas un jeton */ }
        });
      });
      var good = 0;
      for (var i = 0; i < tokens.length; i++) {
        var parts = tokens[i].split("."), head = JSON.parse(dec.decode(bytes(parts[0])));
        var claims = JSON.parse(dec.decode(bytes(parts[1])));
        if (head.alg === "EdDSA" && head.kid === registry.kid && claims.amr_mandate_id === proof.mandate.id &&
            await ed25519(registry.x, bytes(parts[2]), parts[0] + "." + parts[1])) good++;
      }
      var allTokens = tokens.length > 0 && good === tokens.length;
      step(allTokens ? "ok" : "no", allTokens ? good + " " + text.tokensOk : text.tokensBad, [registry.kid]);
      step("idle", text.time.replace("{ms}", Math.max(1, Math.round(performance.now() - started))));
    } catch (err) {
      step("idle", text.unsupported);
    }
  }

  document.getElementById("session-nojs").hidden = true;
  document.getElementById("session-form").hidden = false;
  document.getElementById("session-run").addEventListener("click", run);
  tamper.addEventListener("change", function () { if (outcome.firstChild) run(); });
})();
