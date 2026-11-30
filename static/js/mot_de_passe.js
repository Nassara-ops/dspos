// Bouton « Afficher / Masquer » à côté des champs mot de passe.
// Sans JavaScript, le bouton reste caché et le champ se comporte normalement.
(function () {
  document.querySelectorAll(".oeil").forEach(function (bouton) {
    var champ = document.getElementById(bouton.dataset.cible);
    if (!champ) { return; }
    bouton.hidden = false;
    bouton.addEventListener("click", function () {
      var devientVisible = champ.type === "password";
      champ.type = devientVisible ? "text" : "password";
      bouton.textContent = devientVisible ? "Masquer" : "Afficher";
      bouton.setAttribute("aria-pressed", devientVisible ? "true" : "false");
      bouton.setAttribute("aria-label",
        devientVisible ? "Masquer le mot de passe" : "Afficher le mot de passe");
    });
  });
})();
