(() => {
    const characters = Array.from(document.querySelectorAll(".login-mascot"));
    if (characters.length === 0) {
        return;
    }

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const finePointer = window.matchMedia("(hover: hover) and (pointer: fine)");
    const maxOffset = 10;
    const maxRotation = 1.4;
    let pointerX = 0;
    let pointerY = 0;
    let animationFrame = 0;

    const resetPointerMotion = () => {
        if (animationFrame) {
            window.cancelAnimationFrame(animationFrame);
            animationFrame = 0;
        }

        characters.forEach((character) => {
            character.style.setProperty("--pointer-x", "0px");
            character.style.setProperty("--pointer-y", "0px");
            character.style.setProperty("--pointer-rotation", "0deg");
        });
    };

    const updatePointerMotion = () => {
        animationFrame = 0;
        if (reducedMotion.matches || !finePointer.matches) {
            resetPointerMotion();
            return;
        }

        const x = (pointerX / window.innerWidth - 0.5) * 2;
        const y = (pointerY / window.innerHeight - 0.5) * 2;

        characters.forEach((character) => {
            if (window.getComputedStyle(character).display === "none") {
                return;
            }

            const direction = character.classList.contains("login-mascot--right") ? -1 : 1;
            character.style.setProperty("--pointer-x", `${x * maxOffset * direction}px`);
            character.style.setProperty("--pointer-y", `${y * maxOffset * direction}px`);
            character.style.setProperty("--pointer-rotation", `${x * maxRotation * direction}deg`);
        });
    };

    document.addEventListener("pointermove", (event) => {
        if (event.pointerType !== "mouse" || reducedMotion.matches || !finePointer.matches) {
            return;
        }

        pointerX = event.clientX;
        pointerY = event.clientY;
        if (!animationFrame) {
            animationFrame = window.requestAnimationFrame(updatePointerMotion);
        }
    });

    document.addEventListener("pointerleave", resetPointerMotion);
    window.addEventListener("blur", resetPointerMotion);

    characters.forEach((character) => {
        const clickTarget = character.querySelector(".login-character-click");
        if (!clickTarget) {
            return;
        }

        character.addEventListener("click", () => {
            if (reducedMotion.matches) {
                return;
            }

            clickTarget.classList.remove("is-bouncing");
            void clickTarget.offsetWidth;
            clickTarget.classList.add("is-bouncing");
        });

        clickTarget.addEventListener("animationend", (event) => {
            if (event.animationName === "login-character-bounce") {
                clickTarget.classList.remove("is-bouncing");
            }
        });
    });

    const handleMotionPreferenceChange = () => {
        if (reducedMotion.matches || !finePointer.matches) {
            resetPointerMotion();
        }
    };

    reducedMotion.addEventListener("change", handleMotionPreferenceChange);
    finePointer.addEventListener("change", handleMotionPreferenceChange);
})();
