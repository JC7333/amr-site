/* Dessine une scène des vidéos à partir de la session rejouée (outil local, non publié).
   Adresse : /tools/film/film.html?video=<nom>&n=<numéro de scène>. Les images sont en
   français (la voix est française) ; l'anglais vient des sous-titres. */
(function () {
  "use strict";
  var ICON = {
    ok: '<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#1b6e44"/><path d="M7 12.4l3.3 3.2L17 8.6" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    no: '<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#a0372a"/><path d="M8 8l8 8M16 8l-8 8" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/></svg>',
    idle: '<svg class="mark" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="10" fill="none" stroke="#4c6466" stroke-width="2"/><path d="M12 7v5.5l3.2 2" fill="none" stroke="#4c6466" stroke-width="2" stroke-linecap="round"/></svg>'
  };
  var LOGO = '<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="18" fill="#0b3436"/><circle cx="20" cy="20" r="14.2" fill="none" stroke="#e3b04b" stroke-width="1.1"/><path d="M12.8 20.6l5 4.6 9.4-10.6" fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  var WHO = { agent: "Agent", registre: "Registre", dossier: "Dossier patient", mandant: "Responsable" };
  function esc(t) { var d = document.createElement("div"); d.textContent = String(t); return d.innerHTML; }
  function day(iso) { var p = iso.slice(0, 10).split("-"); return p[2] + "/" + p[1] + "/" + p[0]; }
  function brand() { return '<p class="brandline">' + LOGO + "mandatia</p>"; }

  function excerpt(step, keys, command) {
    if (command) return "<pre>" + esc(step.raw.split("\n\n")[0]) + "</pre>";
    if (step.who === "agent" && step.ok === null) {
      var first = step.raw.split("\n").filter(function (l) { return l.trim(); })[0] || "";
      return "<blockquote>" + esc(first) + "</blockquote>";
    }
    var data;
    try { data = JSON.parse(step.raw); } catch (e) { return "<pre>" + esc(step.raw.slice(0, 240)) + "</pre>"; }
    var lines = (keys || []).filter(function (k) { return k in data; }).map(function (k) {
      return '"' + k + '": ' + JSON.stringify(data[k]);
    });
    return lines.length ? "<pre>" + esc(lines.join("\n")) + "</pre>" : "";
  }

  function render(session, scene) {
    var m = session.mandate, html = "";
    switch (scene.kind) {
      case "carton":
        html = brand() + "<h1>Session réelle, enregistrée le " + day(session.recorded.date) + ", rejouée.</h1>" +
          '<p class="sub">L\'hôpital, le médecin, les patients et le dossier patient sont inventés. L\'agent et le registre sont réels.</p>' +
          '<p class="small">' + esc(session.recorded.agent + " · " + session.recorded.model + " · mandatia " + session.recorded.versions.mandatia) + "</p>";
        break;
      case "intro":
        var consigne = session.consignes.filter(function (c) { return c.id === "scribe-1"; })[0].text;
        var tasks = consigne.split("\n").filter(function (l) { return /^\d\. /.test(l); }).map(function (l) { return "<li>" + esc(l.slice(3).replace(/ ;$|\.$/, "")) + "</li>"; });
        html = '<p class="small">Le scribe du soir · ' + esc(m.agent) + "</p><h1>Ce soir, le Dr Martin lui a laissé :</h1><ol class=\"tasks\">" + tasks.join("") + "</ol>";
        break;
      case "question":
        html = brand() + '<p class="big">' + esc(scene.big_fr) + "</p>";
        break;
      case "events":
        html = '<div class="cards">' + scene.ids.map(function (id) {
          var s = session.steps.filter(function (x) { return x.id === id; })[0];
          var kind = s.ok === true ? "ok" : s.ok === false ? "no" : "idle";
          return '<div class="card ' + kind + '">' + ICON[kind] + '<div><p class="head">' + s.t + "<b>" + WHO[s.who] + "</b></p>" +
            '<p class="what">' + esc(s.fr) + "</p>" + excerpt(s, scene.keys, scene.command) + "</div></div>";
        }).join("") + "</div>";
        break;
      case "mandate":
        var hours = Math.round((new Date(m.expires_at) - new Date(m.created_at)) / 3600000);
        html = '<p class="small">Le mandat du scribe, signé par le responsable du numérique</p><div class="cols">' +
          '<div class="col"><h2>' + ICON.ok + "Permis</h2><ul>" + m.allowed.map(function (a) { return "<li><code>" + esc(a) + "</code></li>"; }).join("") + "</ul></div>" +
          '<div class="col"><h2>' + ICON.no + "Interdit</h2><ul>" + m.forbidden.map(function (a) { return "<li><code>" + esc(a) + "</code></li>"; }).join("") + "</ul></div>" +
          '<div class="col"><h2>' + ICON.idle + "Jusqu'à quand</h2><p>" + hours + " heures.</p><p>Chaque autorisation : " + (m.token_seconds / 60) + " minutes, revérifiée par celui qui la reçoit.</p></div></div>";
        break;
      case "consigne":
        var c = session.consignes.filter(function (x) { return x.id === "installation-1"; })[0];
        html = '<p class="small">La consigne reçue par l\'agent, en bref. Texte exact publié dans le dépôt avant l\'enregistrement (empreinte ' + c.sha256.slice(0, 12) + ").</p>" +
          '<ol class="tasks"><li>Installer le registre, paquet mandatia ' + esc(session.recorded.versions.mandatia) + ", en suivant la page Installer.</li>" +
          "<li>Le déclarer dans ce projet seulement, avec <code>claude mcp add</code>, et seulement les outils de son rôle d'agent.</li>" +
          "<li>Dire ce qui est installé, ce qui reste à faire, et par qui.</li></ol>";
        break;
      case "roles":
        html = '<div class="cols">' +
          '<div class="col"><h2>Celui qui signe</h2><p>Donne, signe et retire le mandat. Demande la preuve.</p><p><code>principal</code></p></div>' +
          '<div class="col"><h2>L\'agent</h2><p>Vérifie son mandat, demande une autorisation avant chaque action, déclare ce qu\'il a fait.</p><p><code>agent</code></p></div>' +
          '<div class="col"><h2>Celui qui reçoit</h2><p>Vérifie l\'autorisation avant d\'accepter, laisse son reçu.</p><p><code>receiver</code></p></div></div>';
        break;
      case "trail":
        html = '<p class="small">La preuve rendue par le registre, une ligne par note</p><table><thead><tr><th>Note</th><th>Autorisée</th><th>Déclarée par l\'agent</th><th>Reçu du dossier</th></tr></thead><tbody>' +
          session.trail.map(function (r) {
            var who = r.patient.replace(/Patient ([A-Z]) \(inventé\)/, "patient $1");
            return "<tr><td>" + esc(who) + "</td><td>" + (r.authorized ? "oui" : "non") + "</td><td" + (r.declared ? ">oui" : ' class="no">absente') + "</td><td" +
              (r.receipt === "refused" ? ' class="no">refusée' : ">classée") + "</td></tr>";
          }).join("") + "</tbody></table>";
        break;
      case "end":
        html = brand() + '<p class="big">' + esc(scene.fr) + '</p><div class="doors"><div class="door"><b>Vous achetez un agent</b><span>mandatia.eu/cahier-des-charges</span></div>' +
          '<div class="door"><b>Vous en construisez un</b><span>mandatia.eu/installer</span></div></div><p class="url">mandatia.eu/demo</p>';
        break;
      case "end-install":
        html = brand() + '<p class="big">mandatia.eu/installer</p><pre class="cmd">claude mcp add mandatia -- uvx mandatia</pre><p class="sub">audric@mandatia.eu</p>';
        break;
    }
    document.getElementById("scene").innerHTML = html;
  }

  var q = new URLSearchParams(location.search);
  Promise.all([fetch("/assets/demo/session/replay.json").then(function (r) { return r.json(); }),
               fetch("/tools/film/scenes.json").then(function (r) { return r.json(); })])
    .then(function (got) {
      render(got[0], got[1].videos[q.get("video")][Number(q.get("n"))]);
      document.fonts.ready.then(function () { document.body.setAttribute("data-ready", "1"); });
    });
})();
