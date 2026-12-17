(() => {
    const root = document.querySelector('[data-sudoku-game]');
    if (!root) return;

    const actionUrl = root.dataset.actionUrl;
    const resultUrl = root.dataset.resultUrl;
    const cells = [...root.querySelectorAll('[data-cell]')];
    const feedback = root.querySelector('[data-feedback]');
    const timer = root.querySelector('[data-timer]');
    const csrfToken = root.querySelector('#sudoku-csrf input[name="csrfmiddlewaretoken"]').value;
    const undoButton = root.querySelector('[data-undo]');
    const redoButton = root.querySelector('[data-redo]');
    const notesButton = root.querySelector('[data-notes]');
    const pauseButton = root.querySelector('[data-pause]');
    const notes = new Map();
    const undoStack = [];
    const redoStack = [];
    let selectedIndex = 0;
    let pencilMode = false;
    let baseElapsed = Number(timer.textContent);
    let receivedAt = Date.now();
    let paused = root.dataset.paused === 'true';
    let completed = root.dataset.completed === 'true';
    let resultRedirecting = false;
    let busy = false;
    let boardValues = cells.map((cell) => Number(cell.dataset.value));
    let clueCells = cells.map((cell) => cell.dataset.locked === 'true');

    const formatTime = (seconds) => {
        const minutes = Math.floor(seconds / 60);
        const remainder = seconds % 60;
        return `${String(minutes).padStart(2, '0')}:${String(remainder).padStart(2, '0')}`;
    };

    const announce = (message, isError = false) => {
        feedback.textContent = message;
        feedback.classList.toggle('sudoku-feedback--error', isError);
    };

    const send = async (payload) => {
        const response = await fetch(actionUrl, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': csrfToken,
            },
            body: JSON.stringify(payload),
            credentials: 'same-origin',
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'The Sudoku action could not be completed.');
        return result;
    };

    const duplicateCells = () => {
        const duplicates = new Set();
        for (let index = 0; index < boardValues.length; index += 1) {
            const value = boardValues[index];
            if (!value) continue;
            const row = Math.floor(index / 9);
            const column = index % 9;
            const peers = new Set();
            for (let offset = 0; offset < 9; offset += 1) {
                peers.add(row * 9 + offset);
                peers.add(offset * 9 + column);
            }
            const boxRow = Math.floor(row / 3) * 3;
            const boxColumn = Math.floor(column / 3) * 3;
            for (let rowOffset = 0; rowOffset < 3; rowOffset += 1) {
                for (let columnOffset = 0; columnOffset < 3; columnOffset += 1) {
                    peers.add((boxRow + rowOffset) * 9 + boxColumn + columnOffset);
                }
            }
            for (const peer of peers) {
                if (peer !== index && boardValues[peer] === value) {
                    duplicates.add(peer);
                    duplicates.add(index);
                }
            }
        }
        return duplicates;
    };

    const render = (state) => {
        if (state) {
            boardValues = state.cells;
            clueCells = state.clues;
            root.querySelector('[data-filled]').textContent = state.filled;
            root.querySelector('[data-mistakes]').textContent = state.mistakes;
            root.querySelector('[data-hints]').textContent = state.hints;
            root.querySelector('[data-mistake-checking]').checked = state.mistake_checking;
            paused = state.paused;
            completed = state.completed;
            baseElapsed = state.elapsed;
            receivedAt = Date.now();
            pauseButton.textContent = paused ? 'Resume' : 'Pause';
        }
        const duplicates = duplicateCells();
        const selectedValue = boardValues[selectedIndex];
        cells.forEach((cell, index) => {
            cell.dataset.value = boardValues[index] || '';
            cell.classList.toggle('sudoku-cell--given', clueCells[index]);
            cell.classList.toggle('sudoku-cell--selected', index === selectedIndex);
            cell.classList.toggle('sudoku-cell--matching', Boolean(selectedValue) && boardValues[index] === selectedValue);
            cell.classList.toggle('sudoku-cell--invalid', duplicates.has(index));
            cell.disabled = paused || completed;
            cell.setAttribute('aria-readonly', clueCells[index] ? 'true' : 'false');
            cell.setAttribute(
                'aria-label',
                `Row ${Math.floor(index / 9) + 1}, column ${(index % 9) + 1}${boardValues[index] ? `, ${boardValues[index]}` : ''}${clueCells[index] ? ', original clue' : ''}${duplicates.has(index) ? ', conflicting number' : ''}`,
            );
            cell.tabIndex = index === selectedIndex ? 0 : -1;
            const cellNotes = notes.get(index);
            if (!boardValues[index] && cellNotes && cellNotes.size) {
                cell.innerHTML = `<span class="sudoku-cell-notes">${Array.from({ length: 9 }, (_, noteIndex) => {
                    const number = noteIndex + 1;
                    return `<span>${cellNotes.has(number) ? number : ''}</span>`;
                }).join('')}</span>`;
            } else {
                cell.textContent = boardValues[index] || '';
            }
        });
        root.querySelectorAll('[data-number], [data-erase], [data-hint], [data-restart]').forEach((button) => {
            button.disabled = paused || completed || busy;
        });
        undoButton.disabled = paused || completed || busy || undoStack.length === 0;
        redoButton.disabled = paused || completed || busy || redoStack.length === 0;
        root.querySelector('[data-hint]').disabled = paused || completed || busy || Number(root.querySelector('[data-hints]').textContent) >= 3;
        root.querySelector('[data-restart]').disabled = busy;
        pauseButton.disabled = completed || busy;
        if (completed && !resultRedirecting) {
            resultRedirecting = true;
            window.location.assign(resultUrl);
        }
    };

    const update = async (payload, onSuccess) => {
        if (busy) return null;
        busy = true;
        render();
        try {
            const state = await send(payload);
            if (onSuccess) onSuccess(state);
            render(state);
            announce(state.message || '');
            return state;
        } catch (error) {
            announce(error.message, true);
            return null;
        } finally {
            busy = false;
            render();
        }
    };

    const setValue = async (index, value, historyAction = null) => {
        if (paused || completed || clueCells[index] || busy) {
            if (clueCells[index]) announce('Original puzzle numbers cannot be changed.');
            return null;
        }
        const oldValue = boardValues[index];
        if (value === oldValue) return null;
        const result = await update({ action: 'move', index, value: value || null }, (state) => {
            if (state.cells[index] !== oldValue) {
                if (historyAction === 'undo') {
                    redoStack.push({ index, from: value, to: oldValue });
                } else if (historyAction === 'redo') {
                    undoStack.push({ index, from: oldValue, to: value });
                } else {
                    undoStack.push({ index, from: oldValue, to: value });
                    redoStack.length = 0;
                }
            }
        });
        if (result && result.message) announce(result.message, result.message.includes('does not match'));
        return result;
    };

    const enterNumber = (number) => {
        if (selectedIndex === null || paused || completed) return;
        if (pencilMode) {
            if (clueCells[selectedIndex] || boardValues[selectedIndex]) return;
            const cellNotes = notes.get(selectedIndex) || new Set();
            if (cellNotes.has(number)) cellNotes.delete(number);
            else cellNotes.add(number);
            notes.set(selectedIndex, cellNotes);
            render();
            return;
        }
        setValue(selectedIndex, number);
    };

    cells.forEach((cell, index) => {
        cell.addEventListener('click', () => {
            selectedIndex = index;
            render();
        });
    });

    root.querySelectorAll('[data-number]').forEach((button) => {
        button.addEventListener('click', () => enterNumber(Number(button.dataset.number)));
    });
    root.querySelector('[data-erase]').addEventListener('click', () => setValue(selectedIndex, 0));
    notesButton.addEventListener('click', () => {
        pencilMode = !pencilMode;
        notesButton.textContent = `Notes: ${pencilMode ? 'On' : 'Off'}`;
        notesButton.setAttribute('aria-pressed', String(pencilMode));
    });
    undoButton.addEventListener('click', async () => {
        const entry = undoStack.pop();
        if (!entry) return;
        const result = await setValue(entry.index, entry.from, 'undo');
        if (!result) undoStack.push(entry);
    });
    redoButton.addEventListener('click', async () => {
        const entry = redoStack.pop();
        if (!entry) return;
        const result = await setValue(entry.index, entry.to, 'redo');
        if (!result) redoStack.push(entry);
    });
    root.querySelector('[data-hint]').addEventListener('click', () => update({ action: 'hint' }));
    root.querySelector('[data-restart]').addEventListener('click', async () => {
        if (!window.confirm('Restart this puzzle? Your progress, hints, and mistakes will be cleared.')) return;
        const state = await update({ action: 'restart' });
        if (state) {
            undoStack.length = 0;
            redoStack.length = 0;
            notes.clear();
        }
    });
    root.querySelector('[data-mistake-checking]').addEventListener('change', (event) => {
        update({ action: 'mistake_checking', enabled: event.target.checked });
    });
    pauseButton.addEventListener('click', () => update({ action: paused ? 'resume' : 'pause' }));

    root.querySelector('.sudoku-board').addEventListener('keydown', (event) => {
        const row = Math.floor(selectedIndex / 9);
        const column = selectedIndex % 9;
        const nextByArrow = {
            ArrowUp: [Math.max(0, row - 1), column],
            ArrowDown: [Math.min(8, row + 1), column],
            ArrowLeft: [row, Math.max(0, column - 1)],
            ArrowRight: [row, Math.min(8, column + 1)],
        }[event.key];
        if (nextByArrow) {
            event.preventDefault();
            selectedIndex = nextByArrow[0] * 9 + nextByArrow[1];
            render();
            cells[selectedIndex].focus();
            return;
        }
        if (/^[1-9]$/.test(event.key)) {
            event.preventDefault();
            enterNumber(Number(event.key));
        } else if (event.key === 'Backspace' || event.key === 'Delete') {
            event.preventDefault();
            setValue(selectedIndex, 0);
        }
    });

    window.setInterval(() => {
        if (!paused && !completed) timer.textContent = formatTime(baseElapsed + Math.floor((Date.now() - receivedAt) / 1000));
        else timer.textContent = formatTime(baseElapsed);
    }, 1000);

    const initialCells = cells.map((cell) => ({
        locked: cell.dataset.locked === 'true',
        value: Number(cell.dataset.value),
    }));
    clueCells = initialCells.map((cell) => cell.locked);
    render({
        cells: initialCells.map((cell) => cell.value),
        clues: clueCells,
        filled: Number(root.querySelector('[data-filled]').textContent),
        elapsed: baseElapsed,
        mistakes: Number(root.querySelector('[data-mistakes]').textContent),
        hints: Number(root.querySelector('[data-hints]').textContent),
        mistake_checking: root.querySelector('[data-mistake-checking]').checked,
        paused,
        completed,
    });
})();
