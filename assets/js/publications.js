// Filters for publications.html. Without this script the page lists every
// paper; with it, the filters appear and are kept in the URL (for example
// publications.html?venues=sigplan&faculty=tiark) so a filtered view can be linked.
document.addEventListener("DOMContentLoaded", function () {
	var form = document.getElementById("pub-filters");
	if (!form) return;

	var faculty = document.getElementById("pub-faculty");
	var papers = document.querySelectorAll("li.pub");
	var sections = document.querySelectorAll("section.pub-year");

	var params = new URLSearchParams(window.location.search);
	if (params.get("venues") === "sigplan") form.elements.venues.value = "sigplan";
	faculty.value = params.get("faculty") || "";
	if (faculty.selectedIndex < 0) faculty.value = "";

	function apply() {
		var sigplanOnly = form.elements.venues.value === "sigplan";
		var who = faculty.value;

		Array.prototype.forEach.call(papers, function (li) {
			li.hidden =
				(sigplanOnly && !li.hasAttribute("data-sigplan")) ||
				(who !== "" && li.dataset.faculty.split(" ").indexOf(who) < 0);
		});
		Array.prototype.forEach.call(sections, function (section) {
			section.hidden = !section.querySelector("li.pub:not([hidden])");
		});

		var next = new URLSearchParams();
		if (sigplanOnly) next.set("venues", "sigplan");
		if (who) next.set("faculty", who);
		var query = next.toString();
		history.replaceState(null, "", query ? "?" + query : window.location.pathname);
	}

	form.addEventListener("change", apply);
	form.addEventListener("submit", function (e) { e.preventDefault(); });
	form.hidden = false;
	apply();
});
