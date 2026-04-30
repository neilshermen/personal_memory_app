(function () {
    const search = document.querySelector("#main-search");
    document.addEventListener("keydown", function (event) {
        if (event.key === "/" && search && document.activeElement !== search) {
            event.preventDefault();
            search.focus();
        }
    });

    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const message = form.getAttribute("data-confirm");
            if (message && !window.confirm(message)) {
                event.preventDefault();
            }
        });
    });
})();
