// Gelesen-Haken: Stand für alle Geräte in gelesen.php. ?zeige=ungelesen oder ?zeige=gelesen filtert Listen.
(function () {
  var adresse = document.currentScript.src.replace(/gelesen\.js(\?.*)?$/, "gelesen.php");
  var haken = {};
  var zeige = new URLSearchParams(location.search).get("zeige");
  function anwenden() {
    document.querySelectorAll("input.haken").forEach(function (k) { k.checked = !!haken[k.dataset.notiz]; });
    var liste = document.querySelector("ul.liste");
    if (!liste) return;
    var zeilen = Array.prototype.slice.call(liste.querySelectorAll("li[data-notiz]"));
    zeilen.forEach(function (z) {
      var gelesen = !!haken[z.dataset.notiz];
      z.classList.toggle("gelesen", gelesen);
      z.hidden = (zeige === "ungelesen" && gelesen) || (zeige === "gelesen" && !gelesen);
    });
    if (zeige !== "ungelesen" && zeige !== "gelesen") return;
    document.body.classList.toggle("ansicht-gelesen", zeige === "gelesen");
    if (zeige === "gelesen") {
      zeilen.filter(function (z) { return !z.hidden; })
        .sort(function (a, b) { return haken[b.dataset.notiz] < haken[a.dataset.notiz] ? -1 : 1; })
        .forEach(function (z) { liste.appendChild(z); });
    }
    var name = zeige === "gelesen" ? "Gelesen" : "Ungelesen";
    var zahl = zeilen.filter(function (z) { return !z.hidden; }).length;
    var titel = document.getElementById("ansicht") || document.querySelector("main h1");
    if (!titel) {
      titel = document.createElement("h1");
      liste.parentNode.insertBefore(titel, liste);
    }
    if (!titel.dataset.grund) titel.dataset.grund = titel.id === "ansicht" ? "" : titel.textContent;
    titel.id = "ansicht";
    titel.textContent = (titel.dataset.grund ? titel.dataset.grund + " · " : "") + name + " (" + zahl + ")";
    document.title = name + " · " + document.title.replace(/^(Ungelesen|Gelesen) · /, "");
  }
  fetch(adresse, { cache: "no-store" })
    .then(function (r) { return r.ok ? r.json() : {}; })
    .then(function (d) { haken = d || {}; anwenden(); })
    .catch(function () {});
  document.addEventListener("change", function (ereignis) {
    var k = ereignis.target;
    if (!k.classList || !k.classList.contains("haken")) return;
    var an = k.checked;
    k.parentNode.classList.remove("fehler");
    fetch(adresse, { method: "POST", headers: { "Content-Type": "application/json" },
                     body: JSON.stringify({ notiz: k.dataset.notiz, gelesen: an }) })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (d) { haken = d || {}; anwenden(); })
      .catch(function () { k.checked = !an; k.parentNode.classList.add("fehler"); });
  });
})();
