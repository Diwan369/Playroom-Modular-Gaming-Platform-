(() => {
    const preview = document.querySelector("[data-avatar-preview]");
    if (!preview) {
        return;
    }

    const previewEcho = document.querySelector("[data-avatar-preview-echo]");
    const avatarChoices = Array.from(
        document.querySelectorAll("[data-avatar-choice]")
    );
    const animationChoices = Array.from(
        document.querySelectorAll("[data-avatar-animation-choice]")
    );
    const uploadInput = document.querySelector("[data-avatar-upload]");
    const uploadStatus = document.querySelector("[data-avatar-upload-status]");
    const uploadTile = document.querySelector(".auth-avatar-upload-option");
    const uploadTilePreview = document.querySelector(
        "[data-avatar-upload-tile-preview]"
    );
    const uploadTilePlus = document.querySelector("[data-avatar-upload-plus]");
    const uploadTileName = uploadTile?.querySelector(".auth-avatar-option-name");
    const animationNames = ["idle", "run", "power"];
    const initialPreviewSrc = preview.src;
    const initialPreviewAlt = preview.alt;
    let previewObjectUrl = "";
    let lastSelectedAvatar = avatarChoices.find((choice) => choice.checked)
        || avatarChoices[0];

    const setStatus = (message) => {
        if (uploadStatus) {
            uploadStatus.textContent = message;
        }
    };

    const setAnimation = (animation) => {
        preview.classList.remove(
            ...animationNames.map((name) => `avatar-animation-${name}`)
        );
        preview.classList.add(
            `avatar-animation-${animation || "idle"}`
        );
    };

    const resetUploadTile = () => {
        if (uploadTilePreview) {
            uploadTilePreview.src = "";
            uploadTilePreview.hidden = true;
        }
        if (uploadTilePlus) {
            uploadTilePlus.hidden = false;
        }
        uploadTile?.classList.remove("is-selected");
        if (uploadTileName) {
            uploadTileName.textContent = "Add New Avatar";
        }
    };

    const releasePreviewObjectUrl = () => {
        if (previewObjectUrl) {
            URL.revokeObjectURL(previewObjectUrl);
            previewObjectUrl = "";
        }
    };

    const setPreviewImage = (source, alt) => {
        preview.src = source;
        preview.alt = alt;
        if (previewEcho) {
            previewEcho.src = source;
        }
    };

    const rejectUpload = (message, sourceUrl = "") => {
        if (sourceUrl) {
            URL.revokeObjectURL(sourceUrl);
        }
        uploadInput.value = "";
        resetUploadTile();
        releasePreviewObjectUrl();
        if (uploadTile && lastSelectedAvatar) {
            lastSelectedAvatar.checked = true;
            setPreviewImage(
                lastSelectedAvatar.dataset.avatarImage,
                `${lastSelectedAvatar.dataset.avatarName} avatar preview`
            );
        } else {
            setPreviewImage(initialPreviewSrc, initialPreviewAlt);
        }
        setStatus(message);
    };

    const showAvatarChoice = (choice) => {
        if (!choice.dataset.avatarImage || !choice.dataset.avatarName) {
            return;
        }

        if (uploadInput?.files.length) {
            uploadInput.value = "";
            resetUploadTile();
        }

        releasePreviewObjectUrl();
        lastSelectedAvatar = choice;
        setStatus("");

        setPreviewImage(
            choice.dataset.avatarImage,
            `${choice.dataset.avatarName} avatar preview`
        );
    };

    let carouselInterval = 0;
    const stopLoginCarousel = () => {
        if (carouselInterval) {
            window.clearInterval(carouselInterval);
            carouselInterval = 0;
        }
        avatarChoices.forEach((choice) => {
            choice.closest(".auth-avatar-option")?.classList.remove(
                "is-preview-active"
            );
        });
    };

    avatarChoices.forEach((choice) => {
        choice.addEventListener("change", () => {
            if (choice.checked) {
                stopLoginCarousel();
                showAvatarChoice(choice);
            }
        });
    });

    animationChoices.forEach((choice) => {
        choice.addEventListener("change", () => {
            if (choice.checked) {
                setAnimation(choice.value);
            }
        });
        if (choice.checked) {
            setAnimation(choice.value);
        }
    });

    const selectedAvatar = avatarChoices.find((choice) => choice.checked);
    if (selectedAvatar) {
        showAvatarChoice(selectedAvatar);
    }

    if (
        document.body.classList.contains("auth-page--login")
        && !selectedAvatar
        && avatarChoices.length > 1
        && !window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
        let currentIndex = 0;
        const showAutomaticChoice = () => {
            const choice = avatarChoices[currentIndex];
            avatarChoices.forEach((option) => {
                option.closest(".auth-avatar-option")?.classList.toggle(
                    "is-preview-active",
                    option === choice
                );
            });
            setPreviewImage(
                choice.dataset.avatarImage,
                `${choice.dataset.avatarName} avatar preview`
            );
        };
        showAutomaticChoice();
        carouselInterval = window.setInterval(() => {
            currentIndex = (currentIndex + 1) % avatarChoices.length;
            showAutomaticChoice();
        }, 6000);
    }

    if (!uploadInput) {
        return;
    }

    uploadInput.addEventListener("change", () => {
        const file = uploadInput.files?.[0];
        if (!file) {
            return;
        }

        if (file.size > 5 * 1024 * 1024) {
            rejectUpload("Choose an image that is 5 MB or smaller.");
            return;
        }

        if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
            rejectUpload("Choose a PNG, JPEG, or WebP image.");
            return;
        }

        const sourceUrl = URL.createObjectURL(file);
        const sourceImage = new Image();
        sourceImage.onload = () => {
            if (sourceImage.naturalWidth > 6000 || sourceImage.naturalHeight > 6000) {
                rejectUpload(
                    "Choose an image no larger than 6000 × 6000 pixels.",
                    sourceUrl
                );
                return;
            }

            const size = 320;
            const canvas = document.createElement("canvas");
            canvas.width = size;
            canvas.height = size;
            const context = canvas.getContext("2d", { willReadFrequently: true });
            if (!context) {
                rejectUpload(
                    "Your browser could not create the avatar preview.",
                    sourceUrl
                );
                return;
            }

            const cropSize = Math.min(
                sourceImage.naturalWidth,
                sourceImage.naturalHeight
            );
            context.drawImage(
                sourceImage,
                (sourceImage.naturalWidth - cropSize) / 2,
                (sourceImage.naturalHeight - cropSize) / 2,
                cropSize,
                cropSize,
                0,
                0,
                size,
                size
            );

            const imageData = context.getImageData(0, 0, size, size);
            const pixels = imageData.data;
            const luminance = new Uint8Array(size * size);
            for (let index = 0; index < luminance.length; index += 1) {
                const pixel = index * 4;
                luminance[index] = Math.round(
                    pixels[pixel] * 0.299
                    + pixels[pixel + 1] * 0.587
                    + pixels[pixel + 2] * 0.114
                );
            }

            const quantize = (channel) => Math.round(channel / 51) * 51;
            for (let y = 1; y < size - 1; y += 1) {
                for (let x = 1; x < size - 1; x += 1) {
                    const index = y * size + x;
                    const pixel = index * 4;
                    const topLeft = luminance[index - size - 1];
                    const top = luminance[index - size];
                    const topRight = luminance[index - size + 1];
                    const left = luminance[index - 1];
                    const right = luminance[index + 1];
                    const bottomLeft = luminance[index + size - 1];
                    const bottom = luminance[index + size];
                    const bottomRight = luminance[index + size + 1];
                    const horizontal = -topLeft + topRight - 2 * left
                        + 2 * right - bottomLeft + bottomRight;
                    const vertical = -topLeft - 2 * top - topRight
                        + bottomLeft + 2 * bottom + bottomRight;

                    if (Math.hypot(horizontal, vertical) > 420) {
                        pixels[pixel] = 28;
                        pixels[pixel + 1] = 25;
                        pixels[pixel + 2] = 37;
                    } else {
                        pixels[pixel] = quantize(pixels[pixel]);
                        pixels[pixel + 1] = quantize(pixels[pixel + 1]);
                        pixels[pixel + 2] = quantize(pixels[pixel + 2]);
                    }
                }
            }

            context.putImageData(imageData, 0, 0);
            URL.revokeObjectURL(sourceUrl);
            canvas.toBlob((blob) => {
                if (!blob) {
                    rejectUpload("The stylized avatar could not be created.");
                    return;
                }

                const stylizedAvatar = new File(
                    [blob],
                    "playroom-avatar.png",
                    { type: "image/png" }
                );
                const transfer = new DataTransfer();
                transfer.items.add(stylizedAvatar);
                uploadInput.files = transfer.files;

                avatarChoices.forEach((choice) => {
                    choice.checked = false;
                });
                releasePreviewObjectUrl();
                previewObjectUrl = URL.createObjectURL(stylizedAvatar);
                setPreviewImage(
                    previewObjectUrl,
                    "Custom comic-style avatar preview"
                );
                if (uploadTilePreview) {
                    uploadTilePreview.src = previewObjectUrl;
                    uploadTilePreview.hidden = false;
                }
                if (uploadTilePlus) {
                    uploadTilePlus.hidden = true;
                }
                uploadTile?.classList.add("is-selected");
                if (uploadTileName) {
                    uploadTileName.textContent = "Change photo";
                }
                setStatus("Comic-style preview ready. Save to use this avatar.");
            }, "image/png");
        };

        sourceImage.onerror = () => {
            rejectUpload(
                "This image could not be opened. Try a PNG, JPEG, or WebP.",
                sourceUrl
            );
        };
        sourceImage.src = sourceUrl;
    });
})();
