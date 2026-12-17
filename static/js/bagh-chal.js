(() => {
    const root = document.querySelector('[data-bagh-game]');
    if (!root) return;

    const moveUrl = root.dataset.moveUrl;
    const mode = root.dataset.mode;
    const humanSide = root.dataset.humanSide;
    const csrfToken = root.querySelector('#bagh-csrf input[name="csrfmiddlewaretoken"]').value;
    const feedback = root.querySelector('[data-bagh-feedback]');
    const points = [...root.querySelectorAll('[data-point]')];
    const gridLines = root.querySelector('[data-bagh-grid-lines]');

    let board = JSON.parse(document.querySelector('#bagh-board').textContent);
    let legalMoves = JSON.parse(document.querySelector('#bagh-legal-moves').textContent);
    let turn = root.dataset.turn;
    let phase = root.dataset.phase;
    let selected = null;
    let busy = false;

    const formatPosition = (position) => ({
        x: 10 + (position % 5) * 20,
        y: 10 + Math.floor(position / 5) * 20,
    });

    const addLine = (from, to) => {
        const a = formatPosition(from);
        const b = formatPosition(to);
        gridLines.insertAdjacentHTML(
            'beforeend',
            `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" />`,
        );
    };

    for (let row = 0; row < 5; row += 1) {
        for (let column = 0; column < 5; column += 1) {
            const position = row * 5 + column;
            if (column < 4) addLine(position, position + 1);
            if (row < 4) addLine(position, position + 5);
        }
    }

    // Traditional diagonals: the even-parity points carry diagonal links,
    // producing the characteristic diamond and central crossings.
    for (let row = 0; row < 5; row += 1) {
        for (let column = 0; column < 5; column += 1) {
            if ((row + column) % 2 !== 0) continue;
            const position = row * 5 + column;
            for (const [rowDelta, columnDelta] of [[-1, -1], [-1, 1], [1, -1], [1, 1]]) {
                const nextRow = row + rowDelta;
                const nextColumn = column + columnDelta;
                if (nextRow >= 0 && nextRow < 5 && nextColumn >= 0 && nextColumn < 5) {
                    addLine(position, nextRow * 5 + nextColumn);
                }
            }
        }
    }

    const canMoveNow = () => {
        if (busy) return false;
        if (mode === 'pvp') return true;
        return turn === humanSide;
    };

    const matchingDestinations = () => {
        if (!canMoveNow()) return new Set();
        if (phase === 'placement' && turn === 'G') {
            return new Set(
                legalMoves
                    .filter((move) => move.kind === 'place')
                    .map((move) => move.to),
            );
        }
        if (selected === null) return new Set();
        return new Set(
            legalMoves
                .filter((move) => move.kind !== 'place' && move.from === selected)
                .map((move) => move.to),
        );
    };

    const announce = (message, isError = false) => {
        feedback.textContent = message;
        feedback.classList.toggle('bagh-feedback--error', isError);
    };

    const render = () => {
        const destinations = matchingDestinations();
        points.forEach((point, position) => {
            const pieceSlot = point.querySelector('.bagh-piece-slot');
            pieceSlot.className = 'bagh-piece-slot';
            pieceSlot.textContent = '';
            point.classList.remove(
                'bagh-point--legal',
                'bagh-point--selected',
                'bagh-point--capture',
                'bagh-point--occupied',
            );

            const piece = board[position];
            if (piece === 'T') {
                pieceSlot.className = 'bagh-piece-slot bagh-piece--tiger';
                pieceSlot.textContent = 'T';
                point.classList.add('bagh-point--occupied');
            } else if (piece === 'G') {
                pieceSlot.className = 'bagh-piece-slot bagh-piece--goat';
                pieceSlot.textContent = 'G';
                point.classList.add('bagh-point--occupied');
            }

            if (destinations.has(position)) {
                point.classList.add('bagh-point--legal');
                if (legalMoves.some((move) => move.kind === 'capture' && move.to === position)) {
                    point.classList.add('bagh-point--capture');
                }
            }
            if (position === selected) point.classList.add('bagh-point--selected');
            point.disabled = busy;
            point.setAttribute(
                'aria-label',
                `Intersection row ${Math.floor(position / 5) + 1}, column ${(position % 5) + 1}${piece === 'T' ? ', Tiger' : piece === 'G' ? ', Goat' : ', empty'}${destinations.has(position) ? ', legal destination' : ''}`,
            );
        });

        root.querySelector('[data-goats-placed]').textContent =
            `${root.dataset.goatsPlaced || 0} / 20`;
        root.querySelector('[data-goats-captured]').textContent =
            `${root.dataset.goatsCaptured || 0} / 5`;
    };

    const sendMove = async (move) => {
        if (!canMoveNow()) return;
        busy = true;
        render();
        try {
            const response = await fetch(moveUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                },
                body: JSON.stringify(move),
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || 'Illegal Bagh-Chal move.');

            board = result.state.board;
            turn = result.state.turn;
            phase = result.state.phase;
            selected = null;
            legalMoves = result.legal_destinations || [];
            root.dataset.turn = turn;
            root.dataset.phase = phase;
            root.dataset.goatsPlaced = result.state.goats_placed;
            root.dataset.goatsCaptured = result.state.goats_captured;

            root.querySelector('[data-bagh-turn]').textContent =
                turn === 'T' ? 'Tigers' : 'Goats';
            root.querySelector('[data-bagh-phase]').textContent =
                phase === 'placement' ? 'Goat Placement' : 'Movement';
            root.querySelector('[data-goats-placed]').textContent =
                `${result.state.goats_placed} / 20`;
            root.querySelector('[data-goats-remaining]').textContent =
                `${20 - result.state.goats_placed}`;
            root.querySelector('[data-goats-captured]').textContent =
                `${result.state.goats_captured} / 5`;
            root.querySelector('[data-bagh-turn-message]').textContent =
                mode === 'pvp'
                    ? (turn === 'T' ? 'Tigers’ turn' : 'Goats’ turn')
                    : (turn === humanSide ? 'Your move' : 'Waiting for the AI');

            announce(
                move.kind === 'capture'
                    ? 'Tiger captured a goat.'
                    : move.kind === 'place'
                        ? 'Goat placed.'
                        : 'Piece moved.',
            );
            if (result.redirect) {
                window.location.assign(result.redirect);
                return;
            }
        } catch (error) {
            announce(error.message, true);
        } finally {
            busy = false;
            render();
        }
    };

    points.forEach((point) => {
        point.addEventListener('click', () => {
            if (!canMoveNow()) {
                announce('Wait for your turn.', true);
                return;
            }

            const position = Number(point.dataset.index);
            if (phase === 'placement' && turn === 'G') {
                if (board[position] !== null) {
                    announce('Goats can only be placed on empty intersections.', true);
                    return;
                }
                const legal = legalMoves.some((move) => move.kind === 'place' && move.to === position);
                if (!legal) {
                    announce('Choose a highlighted empty intersection.', true);
                    return;
                }
                sendMove({ kind: 'place', to: position });
                return;
            }

            const destinations = matchingDestinations();
            if (destinations.has(position) && selected !== null) {
                const matchingMove = legalMoves.find(
                    (move) =>
                        move.kind !== 'place'
                        && move.from === selected
                        && move.to === position,
                );
                if (matchingMove) sendMove({
                    kind: matchingMove.kind,
                    from: selected,
                    to: position,
                });
                return;
            }

            if (board[position] === turn) {
                selected = position;
                render();
                announce('Select a highlighted destination.');
            } else if (board[position] !== null) {
                announce('This piece belongs to the other side.', true);
            } else {
                announce('Select one of your pieces first.', true);
            }
        });
    });

    root.dataset.goatsCaptured = root.dataset.goatsCaptured || '0';
    render();
})();
