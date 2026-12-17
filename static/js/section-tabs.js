(() => {
    document.querySelectorAll('[data-section-switcher]').forEach((switcher) => {
        const tabs = Array.from(
            switcher.querySelectorAll('[role="tab"]'),
        ).filter((tab) => tab.closest('[data-section-switcher]') === switcher);
        const panels = tabs.map((tab) => (
            document.getElementById(tab.getAttribute('aria-controls'))
        ));

        const activate = (activeTab, { focus = false, updateHash = false } = {}) => {
            tabs.forEach((tab, index) => {
                const isActive = tab === activeTab;
                tab.setAttribute('aria-selected', String(isActive));
                tab.classList.toggle('is-active', isActive);
                tab.tabIndex = isActive ? 0 : -1;
                panels[index].hidden = !isActive;
            });

            if (updateHash) {
                window.history.replaceState(
                    null,
                    '',
                    `#${activeTab.getAttribute('aria-controls')}`,
                );
            }

            if (focus) {
                activeTab.focus();
            }
        };

        const hash = window.location.hash.slice(1);
        const hashTarget = document.getElementById(hash);
        const hashTab = tabs.find((tab, index) => (
            panels[index].id === hash
            || (hashTarget && panels[index].contains(hashTarget))
        ));
        const selectedTab = hashTab
            || tabs.find((tab) => tab.getAttribute('aria-selected') === 'true')
            || tabs[0];

        activate(selectedTab);

        switcher.addEventListener('click', (event) => {
            const tab = event.target.closest('[role="tab"]');
            if (tab && tabs.includes(tab)) {
                activate(tab, { updateHash: true });
            }
        });

        switcher.addEventListener('keydown', (event) => {
            const currentIndex = tabs.indexOf(event.target);
            if (currentIndex < 0) {
                return;
            }

            let nextIndex;
            if (event.key === 'ArrowRight') {
                nextIndex = (currentIndex + 1) % tabs.length;
            } else if (event.key === 'ArrowLeft') {
                nextIndex = (currentIndex - 1 + tabs.length) % tabs.length;
            } else if (event.key === 'Home') {
                nextIndex = 0;
            } else if (event.key === 'End') {
                nextIndex = tabs.length - 1;
            } else {
                return;
            }

            event.preventDefault();
            activate(tabs[nextIndex], { focus: true, updateHash: true });
        });
    });
})();
