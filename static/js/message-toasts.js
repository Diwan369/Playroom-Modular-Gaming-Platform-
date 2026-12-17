(() => {
    document.querySelectorAll("[data-toast-message]").forEach((message) => {
        window.setTimeout(() => {
            message.classList.add("is-dismissing");
            window.setTimeout(() => message.remove(), 300);
        }, 2000);
    });
})();
