document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-async-document-upload]");
    if (!form) return;

    event.preventDefault();
    const submitButton = event.submitter || form.querySelector('[type="submit"]');
    const originalText = submitButton ? submitButton.textContent : "";
    const feedback = document.getElementById(form.dataset.feedbackTarget);

    if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = "Subiendo...";
    }
    if (feedback) {
        feedback.hidden = true;
        feedback.textContent = "";
    }

    try {
        const response = await fetch(form.action, {
            method: "POST",
            body: new FormData(form),
            headers: {
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "application/json",
            },
            credentials: "same-origin",
        });
        const contentType = response.headers.get("content-type") || "";
        const result = contentType.includes("application/json")
            ? await response.json()
            : null;
        if (!response.ok || !result || !result.success) {
            const message = result && result.message
                ? result.message
                : "No se pudo completar la carga. Verifica tu sesión e inténtalo nuevamente.";
            throw new Error(message);
        }

        document.dispatchEvent(new CustomEvent("banders:document-uploaded", {
            detail: {
                listId: form.dataset.listTarget,
                document: result.document,
            },
        }));

        form.reset();
        const modal = form.closest(".modal");
        if (modal && window.bootstrap) {
            window.bootstrap.Modal.getOrCreateInstance(modal).hide();
        }
        if (feedback) {
            feedback.className = "alert alert-success";
            feedback.textContent = "Documento subido correctamente.";
            feedback.hidden = false;
        }
    } catch (error) {
        if (feedback) {
            feedback.className = "alert alert-danger";
            feedback.textContent = error.message || "No se pudo completar la carga.";
            feedback.hidden = false;
        }
    } finally {
        if (submitButton) {
            submitButton.disabled = false;
            submitButton.textContent = originalText;
        }
    }
});

document.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-async-document-delete]");
    if (!button) return;

    event.preventDefault();
    if (!window.confirm(button.dataset.confirmMessage || "¿Eliminar este archivo?")) return;

    const feedback = document.getElementById(button.dataset.feedbackTarget);
    const csrfInput = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (!csrfInput) {
        if (feedback) {
            feedback.className = "alert alert-danger";
            feedback.textContent = "No se pudo validar la solicitud. Recarga la página e inténtalo nuevamente.";
            feedback.hidden = false;
        }
        return;
    }

    button.disabled = true;
    try {
        const formData = new FormData();
        formData.append("csrfmiddlewaretoken", csrfInput.value);
        const response = await fetch(button.dataset.deleteUrl, {
            method: "POST",
            body: formData,
            headers: {
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "application/json",
            },
            credentials: "same-origin",
        });
        const contentType = response.headers.get("content-type") || "";
        const result = contentType.includes("application/json")
            ? await response.json()
            : null;
        if (!response.ok || !result || !result.success) {
            throw new Error(result && result.message ? result.message : "No se pudo eliminar el archivo.");
        }

        const row = document.getElementById(button.dataset.removeTarget);
        if (row) row.remove();
        if (feedback) {
            feedback.className = "alert alert-success";
            feedback.textContent = "Archivo eliminado correctamente.";
            feedback.hidden = false;
        }
    } catch (error) {
        if (feedback) {
            feedback.className = "alert alert-danger";
            feedback.textContent = error.message || "No se pudo eliminar el archivo.";
            feedback.hidden = false;
        }
    } finally {
        if (button.isConnected) button.disabled = false;
    }
});
