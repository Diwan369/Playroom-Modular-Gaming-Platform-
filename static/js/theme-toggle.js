(() => {
    const storageKey = "playroom-theme";
    const root = document.documentElement;
    const themeToggles = Array.from(document.querySelectorAll("[data-theme-toggle]"));
    const menuTrigger = document.querySelector("[data-account-menu-trigger]");
    const accountMenu = document.querySelector("[data-account-menu]");

    const setTheme = (theme) => {
        root.dataset.theme = theme;
        const nextTheme = theme === "dark" ? "light" : "dark";
        themeToggles.forEach((toggle) => {
            toggle.setAttribute("aria-label", `Switch to ${nextTheme} theme`);
            toggle.setAttribute("title", `Switch to ${nextTheme} theme`);
            toggle.setAttribute("aria-pressed", String(theme === "light"));
            const label = toggle.querySelector("[data-theme-label]");
            if (label) {
                label.textContent = `Switch to ${nextTheme} mode`;
            }
        });
    };

    let initialTheme = "light";
    try {
        const savedTheme = window.localStorage.getItem(storageKey);
        if (savedTheme === "light" || savedTheme === "dark") {
            initialTheme = savedTheme;
        }
    } catch (error) {
        console.error("Could not read the saved theme preference.", error);
    }

    setTheme(initialTheme);
    themeToggles.forEach((toggle) => {
        toggle.addEventListener("click", () => {
            const nextTheme = root.dataset.theme === "dark" ? "light" : "dark";
            setTheme(nextTheme);
            try {
                window.localStorage.setItem(storageKey, nextTheme);
            } catch (error) {
                console.error("Could not save the theme preference.", error);
            }
        });
    });

    if (!menuTrigger || !accountMenu) {
        return;
    }

    const closeMenu = (restoreFocus) => {
        accountMenu.hidden = true;
        menuTrigger.setAttribute("aria-expanded", "false");
        if (restoreFocus) {
            menuTrigger.focus();
        }
    };

    menuTrigger.addEventListener("click", () => {
        const isOpening = accountMenu.hidden;
        accountMenu.hidden = !isOpening;
        menuTrigger.setAttribute("aria-expanded", String(isOpening));
    });

    document.addEventListener("click", (event) => {
        if (!menuTrigger.contains(event.target) && !accountMenu.contains(event.target)) {
            closeMenu(false);
        }
    });

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !accountMenu.hidden) {
            closeMenu(true);
        }
    });
})();
