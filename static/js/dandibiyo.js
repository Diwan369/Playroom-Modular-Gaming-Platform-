(() => {
    const game = document.querySelector('[data-dandi-game]');
    if (!game) return;

    const marker = game.querySelector('[data-timing-marker]');
    const track = game.querySelector('[data-timing-track]');
    const button = game.querySelector('[data-action-button]');
    const title = game.querySelector('[data-phase-title]');
    const help = game.querySelector('[data-phase-help]');
    const feedback = game.querySelector('[data-feedback]');
    const biyo = game.querySelector('[data-biyo]');
    const distanceLabel = game.querySelector('[data-distance-label]');
    const actionUrl = game.dataset.actionUrl;
    const resultUrl = game.dataset.resultUrl;
    let phase = game.dataset.phase;
    let timing = 0;
    let direction = 1;
    let locked = false;
    let animationId = null;
    let lastFrame = performance.now();

    const setFeedback = (text) => {
        feedback.textContent = text;
    };

    const timingLoop = (now) => {
        const delta = Math.min(32, now - lastFrame);
        lastFrame = now;
        timing += direction * delta / 1500;
        if (timing >= 1) { timing = 1; direction = -1; }
        if (timing <= 0) { timing = 0; direction = 1; }
        marker.style.left = `${timing * 100}%`;
        if (phase === 'flick' || phase === 'strike' || phase === 'fielding') {
            animationId = requestAnimationFrame(timingLoop);
        }
    };

    const startLoop = () => {
        cancelAnimationFrame(animationId);
        timing = 0;
        direction = 1;
        lastFrame = performance.now();
        animationId = requestAnimationFrame(timingLoop);
    };

    async function send(payload) {
        if (locked) return null;
        locked = true;
        button.disabled = true;
        try {
            const response = await fetch(actionUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]')?.value
                        || document.cookie.match(/csrftoken=([^;]+)/)?.[1],
                },
                body: JSON.stringify(payload),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'The action was rejected.');
            return data;
        } catch (error) {
            setFeedback(error.message);
            locked = false;
            button.disabled = false;
            return null;
        }
    }

    function animateFlight(state) {
        return new Promise((resolve) => {
            phase = 'flight';
            title.textContent = 'FLIGHT PHASE';
            help.textContent = 'The Biyo follows the trajectory from your timed strike.';
            button.disabled = true;
            const distance = Number(state.active.distance || 0);
            const duration = Number(state.active.trajectory?.duration || 3);
            const start = performance.now();
            const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
            const runDuration = reduced ? 120 : duration * 1000;

            const frame = (now) => {
                const progress = Math.min(1, (now - start) / runDuration);
                const x = progress * 78;
                const y = 78 - (4 * progress * (1 - progress) * 78);
                biyo.style.left = `${12 + x}%`;
                biyo.style.bottom = `${18 + y}px`;
                distanceLabel.textContent = `${(distance * progress).toFixed(1)} m`;
                if (progress < 1) requestAnimationFrame(frame);
                else {
                    distanceLabel.textContent = `${distance.toFixed(1)} m`;
                    biyo.style.left = '90%';
                    resolve();
                }
            };
            requestAnimationFrame(frame);
        });
    }

    async function performAction() {
        if (phase === 'flick') {
            const data = await send({ kind: 'flick', timing });
            if (!data) return;
            setFeedback(data.feedback);
            phase = 'strike';
            title.textContent = 'STRIKE PHASE';
            help.textContent = 'Strike in the glowing timing zone.';
            button.textContent = 'STRIKE';
            locked = false;
            button.disabled = false;
            startLoop();
        } else if (phase === 'strike') {
            const data = await send({ kind: 'strike', timing });
            if (!data) return;
            if (data.state.phase === 'complete' || data.state.phase === 'flick') {
                renderNext(data.state, data.feedback);
            } else {
                setFeedback(data.feedback);
                await animateFlight(data.state);
                enterFielding(data.state);
            }
        } else if (phase === 'fielding') {
            const data = await send({ kind: 'catch', timing });
            if (!data) return;
            setFeedback(data.feedback);
            renderNext(data.state, data.feedback);
        }
    }

    function enterFielding(state) {
        phase = 'fielding';
        title.textContent = 'FIELDING PHASE';
        help.textContent = game.dataset.aiFielding === 'true'
            ? 'The AI is reacting to the visible trajectory.'
            : 'Catch the landing in the glowing zone.';
        button.textContent = 'CATCH';
        locked = false;
        button.disabled = false;
        startLoop();
        if (game.dataset.aiFielding === 'true') {
            button.disabled = true;
            window.setTimeout(async () => {
                const data = await send({ kind: 'ai_field' });
                if (data) {
                    setFeedback(data.feedback);
                    renderNext(data.state, data.feedback);
                }
            }, 650);
        }
    }

    function renderNext(state, feedbackText) {
        cancelAnimationFrame(animationId);
        locked = false;
        if (state.phase === 'complete') {
            phase = 'complete';
            title.textContent = 'MATCH COMPLETE';
            help.textContent = feedbackText;
            button.disabled = true;
            window.setTimeout(() => window.location.href = resultUrl, 900);
            return;
        }
        setFeedback(feedbackText + ' · Loading next batter...');
        window.setTimeout(() => window.location.reload(), 850);
    }

    async function runAiBat() {
        if (locked) return;
        phase = 'flight';
        title.textContent = 'AI BATTING';
        help.textContent = 'The AI is choosing its flick and strike timing.';
        button.disabled = true;
        const data = await send({ kind: 'ai_bat' });
        if (!data) return;
        setFeedback(data.feedback);
        if (data.state.phase === 'complete' || data.state.phase === 'flick') {
            renderNext(data.state, data.feedback);
        } else {
            await animateFlight(data.state);
            enterFielding(data.state);
        }
    }

    button.addEventListener('click', performAction);
    track.addEventListener('pointerdown', (event) => {
        event.preventEvent?.();
        if (phase === 'flick' || phase === 'strike' || phase === 'fielding') performAction();
    });
    window.addEventListener('keydown', (event) => {
        if (event.code === 'Space' || event.code === 'Enter') {
            event.preventDefault();
            if (!button.disabled) performAction();
        }
    });

    if (phase === 'flick') {
        title.textContent = 'FLICK PHASE';
        help.textContent = 'Press FLICK, Space, Enter, or tap the control.';
        button.textContent = 'FLICK';
        startLoop();
    }
    if (game.dataset.aiBatting === 'true') {
        window.setTimeout(runAiBat, 700);
    }
})();
