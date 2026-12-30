// On seminars.html, open a talk's abstract and bio under its row instead of
// leaving the page. The details come from the talk's own page, which the title
// still links to: without this script, or if a talk fails to load, clicking
// goes there as usual.
document.addEventListener("DOMContentLoaded", function () {
	document.querySelectorAll(".seminar-table .post-link").forEach(function (link, i) {
		var row = link.closest("tr");
		var details = null; // the row shown under this talk, once loaded
		var loading = false;

		link.classList.add("expandable");
		link.setAttribute("role", "button");
		link.setAttribute("aria-expanded", "false");

		function show(open) {
			if (open) row.after(details);
			else details.remove(); // removing it also stops a playing video
			link.setAttribute("aria-expanded", String(open));
		}

		function load() {
			loading = true;
			fetch(link.href)
				.then(function (response) {
					if (!response.ok) throw new Error(response.status);
					return response.text();
				})
				.then(function (html) {
					var body = new DOMParser().parseFromString(html, "text/html").querySelector(".prose");
					var header = body.querySelector(".abstract-header");
					var time = header.querySelector(".talk-time"); // upcoming talks only
					header.remove(); // the row already shows the speaker, date and room
					if (time) body.prepend(time);

					var page = document.createElement("a");
					page.href = link.href;
					page.title = "Permalink"; // the talk's own page, for sharing
					page.setAttribute("aria-label", "Permalink");
					var footer = document.createElement("p");
					footer.className = "talk-permalink";
					footer.append(page);
					body.append(footer);

					var cell = document.createElement("td");
					cell.colSpan = row.cells.length;
					cell.append(document.adoptNode(body));
					details = document.createElement("tr");
					details.className = "seminar-details";
					details.id = "seminar-details-" + i;
					details.append(cell);
					link.setAttribute("aria-controls", details.id);
					show(true);
				})
				.catch(function () { window.location.href = link.href; })
				.finally(function () { loading = false; });
		}

		function toggle() {
			if (details) show(!details.isConnected);
			else if (!loading) load();
		}

		link.addEventListener("click", function (e) {
			// Leave "open in a new tab" clicks alone.
			if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
			e.preventDefault();
			toggle();
		});
		link.addEventListener("keydown", function (e) {
			if (e.key !== " ") return; // Enter already clicks a link
			e.preventDefault();
			toggle();
		});
	});
});
