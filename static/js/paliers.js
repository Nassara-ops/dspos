// Formulaire de projet : ajout de paliers de contreparties et retrait visuel d'un palier.
// Sans JavaScript, la page propose un palier vide à chaque enregistrement.
(function () {
  var liste = document.getElementById("liste-paliers");
  var modele = document.getElementById("modele-palier");
  var total = document.getElementById("id_paliers-TOTAL_FORMS");
  var bouton = document.getElementById("ajouter-palier");
  if (!liste || !modele || !total || !bouton) { return; }

  bouton.hidden = false;
  bouton.addEventListener("click", function () {
    var index = parseInt(total.value, 10);
    var cadre = document.createElement("div");
    cadre.innerHTML = modele.innerHTML.replace(/__prefix__/g, index).trim();
    var palier = cadre.firstElementChild;
    liste.appendChild(palier);
    total.value = index + 1;
    var premier = palier.querySelector("input:not([type=hidden]), textarea");
    if (premier) { premier.focus(); }
  });

  // « Retirer ce palier » : on masque les champs, la suppression a lieu à l'enregistrement.
  liste.addEventListener("change", function (evenement) {
    var case_ = evenement.target;
    if (case_.matches('input[type="checkbox"][name$="-DELETE"]')) {
      case_.closest("[data-palier]").classList.toggle("retire", case_.checked);
    }
  });
})();
