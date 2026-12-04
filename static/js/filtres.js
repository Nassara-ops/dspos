// Catalogue : le panneau des filtres est replié sur téléphone (sauf si des filtres sont actifs)
// et toujours ouvert sur grand écran. Sans JavaScript, il reste ouvert.
(function () {
  var panneau = document.getElementById("filtres");
  if (!panneau) { return; }
  var etroit = window.matchMedia("(max-width: 899px)");

  function ajuster() {
    if (!etroit.matches) {
      panneau.open = true;
    } else if (!panneau.dataset.actif) {
      panneau.open = false;
    }
  }

  panneau.addEventListener("toggle", function () {
    if (!etroit.matches && !panneau.open) { panneau.open = true; }
  });
  etroit.addEventListener("change", ajuster);
  ajuster();
})();
