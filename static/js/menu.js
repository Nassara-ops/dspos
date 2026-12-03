// Menu burger : ouvre et ferme la navigation sur téléphone.
// Sans JavaScript, le menu reste visible (la règle de masquage dépend de la classe « js »).
(function () {
  var bouton = document.querySelector(".burger");
  var menu = document.getElementById("menu-principal");
  if (!bouton || !menu) { return; }

  bouton.addEventListener("click", function () {
    var ouvert = menu.classList.toggle("ouvert");
    bouton.setAttribute("aria-expanded", ouvert ? "true" : "false");
    bouton.setAttribute("aria-label", ouvert ? "Fermer le menu" : "Ouvrir le menu");
  });
})();
