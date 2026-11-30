// Affiche seulement les blocs du formulaire d'inscription qui correspondent au type choisi.
// Sans JavaScript, tous les blocs restent visibles et la validation serveur s'applique quand même.
(function () {
  var blocPorteur = document.getElementById("bloc-porteur");
  var blocSponsor = document.getElementById("bloc-sponsor");
  var blocEntreprise = document.getElementById("bloc-entreprise");
  var blocParticulier = document.getElementById("bloc-particulier");

  function valeur(nom) {
    var coche = document.querySelector('input[name="' + nom + '"]:checked');
    return coche ? coche.value : "";
  }

  function afficher() {
    var typeCompte = valeur("type_compte");
    var typeSponsor = valeur("type_sponsor");
    blocPorteur.hidden = typeCompte !== "porteur";
    blocSponsor.hidden = typeCompte !== "sponsor";
    blocEntreprise.hidden = typeSponsor !== "entreprise";
    blocParticulier.hidden = typeSponsor !== "particulier";
  }

  document
    .querySelectorAll('input[name="type_compte"], input[name="type_sponsor"]')
    .forEach(function (radio) {
      radio.addEventListener("change", afficher);
    });
  afficher();
})();
