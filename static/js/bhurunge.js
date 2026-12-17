(() => {
    const root = document.querySelector('[data-bhurunge-game]');
    if (!root) return;

    const actionUrl = root.dataset.actionUrl;
    const resultUrl = root.dataset.resultUrl;
    const status = root.querySelector('[data-bhurunge-status]');
    const arenaStatus = root.querySelector('[data-arena-status]');
    const timerLabel = root.querySelector('[data-countdown-label]');
    const timerValue = root.querySelector('[data-countdown-value]');
    const launchTimer = root.querySelector('[data-launch-countdown]');
    const startTime = Number(root.dataset.selectionStartedAt);
    const elapsedAtLoad = Number(root.dataset.selectionElapsed);
    const selectionSeconds = Number(root.dataset.selectionSeconds);
    const launchSeconds = Number(root.dataset.launchCountdownSeconds);
    const pageStart = performance.now();
    const stateElement = root.querySelector('#bhurunge-game-state');
    let state = JSON.parse(stateElement.textContent);
    let actionQueue = Promise.resolve();
    let timeoutSubmitted = false;
    let battleTimer = null;
    let finishSubmitted = false;

    const csrfToken = root.querySelector('[name=csrfmiddlewaretoken]')?.value;

    function postAction(payload) {
        const request = actionQueue.then(async () => {
            try {
                const response = await fetch(actionUrl, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'X-CSRFToken': csrfToken,
                    },
                    body: JSON.stringify(payload),
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || 'That selection could not be saved.');
                state = data.state;
                renderState();
                return data;
            } catch (error) {
                status.textContent = error.message;
                return null;
            }
        });
        actionQueue = request.then(() => undefined, () => undefined);
        return request;
    }

    function updateControlGroup(attribute, player, selectedValue) {
        root.querySelectorAll(`[data-${attribute}="${player}"]`).forEach((button) => {
            const selected = button.dataset.value === String(selectedValue);
            button.setAttribute('aria-pressed', String(selected));
            button.classList.toggle('is-selected', selected);
        });
    }

    function directionLabel(direction, angle) {
        if (!direction || angle === null || angle === undefined) return 'Choose one';
        return `${direction.toUpperCase()} · ${angle}°`;
    }

    function renderSelections() {
        for (const player of ['X', 'O']) {
            const selection = state.selections[player];
            updateControlGroup('multiplier', player, selection.multiplier);
            updateControlGroup('rotation', player, selection.rotation);
            updateControlGroup('direction', player, selection.direction);
            root.querySelector(`[data-angle-label="${player}"]`).textContent =
                directionLabel(selection.direction, selection.angle);
            const confirmed = selection.confirmed;
            const confirmation = root.querySelector(`[data-confirmation="${player}"]`);
            confirmation.textContent = confirmed ? 'Locked' : 'Choosing';
            confirmation.classList.toggle('is-confirmed', confirmed);
            const panel = root.querySelector(`[data-player-panel="${player}"]`);
            panel.classList.toggle('is-locked', confirmed);
            panel.querySelectorAll(`[data-multiplier="${player}"], [data-rotation="${player}"], [data-direction="${player}"]`).forEach((control) => {
                control.disabled = confirmed || state.phase !== 'selection';
            });
            const confirmButton = root.querySelector(`[data-confirm="${player}"]`);
            const complete = selection.multiplier !== null
                && selection.rotation !== null
                && selection.direction !== null;
            confirmButton.disabled = confirmed || !complete || state.phase !== 'selection';
            confirmButton.textContent = confirmed ? 'SELECTION LOCKED' : 'CONFIRM SELECTION';

            const multiplierHud = root.querySelector(`[data-hud-multiplier="${player}"]`);
            const rotationHud = root.querySelector(`[data-hud-rotation="${player}"]`);
            const angleHud = root.querySelector(`[data-hud-angle="${player}"]`);
            multiplierHud.textContent = selection.multiplier === null ? '—' : `${selection.multiplier}X`;
            rotationHud.textContent = selection.rotation
                ? (selection.rotation === 'clockwise' ? 'Clockwise ↻' : 'Anticlockwise ↺')
                : 'Rotation pending';
            angleHud.textContent = selection.direction === null
                ? 'Direction pending'
                : `${selection.direction.toUpperCase()} · ${selection.angle}°`;
        }
    }

    function elapsedSelectionSeconds() {
        return elapsedAtLoad + (performance.now() - pageStart) / 1000;
    }

    let selectionTimer = null;
    function tickSelection() {
        if (state.phase !== 'selection') return;
        const elapsed = Math.max(elapsedSelectionSeconds(), (Date.now() / 1000) - startTime);
        const remaining = Math.max(0, selectionSeconds - Math.floor(elapsed));
        timerValue.textContent = String(remaining);
        if (remaining === 0 && !timeoutSubmitted) {
            timeoutSubmitted = true;
            timerLabel.textContent = 'TIME UP · FINALIZING';
            status.textContent = 'Unselected values will receive the documented timeout defaults.';
            postAction({ kind: 'timeout' }).then((data) => {
                if (!data && state.phase === 'selection') {
                    timeoutSubmitted = false;
                    selectionTimer = window.setTimeout(tickSelection, 1000);
                }
            });
            return;
        }
        selectionTimer = window.setTimeout(tickSelection, Math.max(30, 250 - (elapsed % 1) * 250));
    }

    function beginLaunchCountdown() {
        if (!launchTimer) return;
        launchTimer.hidden = false;
        root.querySelectorAll('[data-confirm], [data-multiplier], [data-rotation], [data-direction]').forEach((control) => {
            control.disabled = true;
            control.setAttribute('aria-disabled', 'true');
        });
        timerLabel.textContent = 'LAUNCH IN';
        arenaStatus.textContent = 'Selections locked · both Bhurunges launch together.';
        status.textContent = 'Selections finalized. Simultaneous launch incoming.';
        const countdownStart = Number(state.launch_countdown_started_at);
        const tick = () => {
            const remaining = Math.max(0, launchSeconds - Math.floor(Date.now() / 1000 - countdownStart));
            launchTimer.textContent = String(remaining || 'GO!');
            timerValue.textContent = String(remaining);
            if (remaining <= 0) {
                launchTimer.textContent = 'GO!';
                postAction({ kind: 'launch' }).then((data) => {
                    if (!data && state.phase === 'launch_countdown') {
                        window.setTimeout(tick, 250);
                    }
                });
            } else {
                window.setTimeout(tick, 100);
            }
        };
        tick();
    }

    function launchTops() {
        if (state.phase !== 'battle') return;
        root.dataset.phase = 'battle';
        launchTimer.hidden = true;
        timerLabel.textContent = 'BATTLE';
        timerValue.textContent = 'LIVE';
        arenaStatus.textContent = 'Both tops are spinning. The longest spin wins.';
        status.textContent = 'The top that spins longest wins this round.';

        for (const player of ['X', 'O']) {
            const selection = state.selections[player];
            const wrap = root.querySelector(`[data-top-wrap="${player}"]`);
            const top = root.querySelector(`[data-top="${player}"]`);
            wrap.classList.remove('is-stopped');
            const clockwise = selection.rotation === 'clockwise';
            const sign = clockwise ? 1 : -1;
            top.style.setProperty('--spin-duration', `${Math.max(0.13, 0.52 - selection.multiplier * 0.065)}s`);
            top.style.setProperty('--spin-direction', clockwise ? 'normal' : 'reverse');
            wrap.style.setProperty('--aim-angle', `${selection.angle}deg`);
            const cos = Math.cos(selection.angle * Math.PI / 180);
            const sin = Math.sin(selection.angle * Math.PI / 180);
            const startX = player === 'X' ? 20 : 80;
            const startY = 50;
            const endX = Math.max(10, Math.min(90, startX + cos * 22));
            const endY = Math.max(14, Math.min(86, startY + sin * 26));
            wrap.style.left = `${endX}%`;
            wrap.style.top = `${endY}%`;
            wrap.classList.add('is-launched');
            top.style.setProperty('--spin-direction', sign > 0 ? 'normal' : 'reverse');
        }
        tickBattle();
    }

    function tickBattle() {
        if (state.phase !== 'battle') return;
        const elapsed = Math.max(0, Date.now() / 1000 - Number(state.battle_started_at));
        const spinDurations = state.spin_durations;
        let allStopped = true;

        for (const player of ['X', 'O']) {
            const duration = Number(spinDurations[player]);
            const remaining = Math.max(0, duration - elapsed);
            const wrap = root.querySelector(`[data-top-wrap="${player}"]`);
            const spinHud = root.querySelector(`[data-hud-spin="${player}"]`);
            if (remaining === 0) {
                wrap.classList.add('is-stopped');
                spinHud.textContent = `Stopped · ${duration}s`;
            } else {
                allStopped = false;
                spinHud.textContent = `Spinning · ${Math.ceil(remaining)}s`;
            }
        }

        if (allStopped) {
            finishBattle();
            return;
        }
        battleTimer = window.setTimeout(tickBattle, 100);
    }

    function finishBattle() {
        if (finishSubmitted || state.phase !== 'battle') return;
        finishSubmitted = true;
        postAction({ kind: 'finish' }).then((data) => {
            if (data) {
                window.location.assign(data.result_url || resultUrl);
                return;
            }
            finishSubmitted = false;
            battleTimer = window.setTimeout(tickBattle, 500);
        });
    }

    function renderState() {
        root.dataset.phase = state.phase;
        renderSelections();
        if (state.phase === 'selection') {
            timerLabel.textContent = 'SELECT IN';
            if (!selectionTimer) tickSelection();
            arenaStatus.textContent = 'Waiting for both players to confirm.';
            return;
        }
        if (state.phase === 'launch_countdown') {
            window.clearTimeout(selectionTimer);
            selectionTimer = null;
            beginLaunchCountdown();
            return;
        }
        if (state.phase === 'battle') {
            window.clearTimeout(selectionTimer);
            selectionTimer = null;
            launchTops();
            return;
        }
    }

    async function updateSelection(player, field, value) {
        const numeric = field === 'multiplier' || field === 'angle' ? Number(value) : value;
        const data = await postAction({ kind: 'update', player, field, value: numeric });
        if (data) {
            status.textContent = `Player ${player === 'X' ? '1' : '2'} selection saved.`;
        }
    }

    root.querySelectorAll('[data-multiplier]').forEach((button) => {
        button.addEventListener('click', () => updateSelection(button.dataset.multiplier, 'multiplier', button.dataset.value));
    });

    root.querySelectorAll('[data-rotation]').forEach((button) => {
        button.addEventListener('click', () => updateSelection(button.dataset.rotation, 'rotation', button.dataset.value));
    });

    root.querySelectorAll('[data-direction]').forEach((button) => {
        button.addEventListener('click', () => updateSelection(
            button.dataset.direction,
            'direction',
            button.dataset.value,
        ));
    });

    root.querySelectorAll('[data-confirm]').forEach((button) => {
        button.addEventListener('click', async () => {
            const player = button.dataset.confirm;
            const data = await postAction({ kind: 'confirm', player });
            if (data) {
                status.textContent = data.state.phase === 'launch_countdown'
                    ? 'Both players confirmed. Starting the simultaneous launch countdown.'
                    : `Player ${player === 'X' ? '1' : '2'} locked in. The other player can continue selecting.`;
            }
        });
    });

    if (Number.isFinite(startTime) && Number.isFinite(elapsedAtLoad)) {
        const initialSkew = (Date.now() / 1000 - startTime) - elapsedAtLoad;
        if (Math.abs(initialSkew) > 2) {
            status.textContent = 'Timer synchronized to the match start time.';
        }
    }

    renderState();
})();
