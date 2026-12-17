(() => {
    const countdown = document.querySelector('[data-match-countdown]');
    const value = countdown?.querySelector('[data-countdown-value]');
    const form = document.querySelector('[data-countdown-start-form]');
    const startedAt = Number(countdown?.dataset.startedAt);
    const initialElapsed = Number(countdown?.dataset.elapsed);

    if (
        !countdown
        || !value
        || !form
        || !Number.isFinite(startedAt)
        || !Number.isFinite(initialElapsed)
    ) {
        return;
    }

    const pageStartedAt = performance.now();
    let timerId = null;
    let submitted = false;
    let previousValue = '';

    const show = (nextValue) => {
        if (nextValue === previousValue) {
            return;
        }
        previousValue = nextValue;
        value.textContent = nextValue;
        value.classList.remove('is-changing');
        void value.offsetWidth;
        value.classList.add('is-changing');
    };

    const stop = () => {
        if (timerId !== null) {
            window.clearTimeout(timerId);
        }
    };

    const update = () => {
        const elapsed = initialElapsed + (performance.now() - pageStartedAt) / 1000;
        if (elapsed < 5) {
            show(String(5 - Math.floor(elapsed)));
        } else if (elapsed < 6) {
            show('GO!');
        } else {
            show('GO!');
            if (!submitted) {
                submitted = true;
                form.requestSubmit();
            }
            return;
        }

        const nextBoundary = elapsed < 5 ? Math.floor(elapsed) + 1 : 6;
        timerId = window.setTimeout(
            update,
            Math.max(10, Math.min(100, (nextBoundary - elapsed) * 1000)),
        );
    };

    window.addEventListener('pagehide', stop, { once: true });
    update();
})();
