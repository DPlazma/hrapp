(function () {
    "use strict";

    const root = document.getElementById("workflow-builder");
    if (!root) return;

    function readJson(id, fallback) {
        const el = document.getElementById(id);
        if (!el) return fallback;
        try {
            return JSON.parse(el.textContent);
        } catch (e) {
            return fallback;
        }
    }

    const stepTypes = readJson("wb-step-types", {});
    const triggers = readJson("wb-triggers", {});
    const actions = readJson("wb-actions", []);
    const captures = readJson("wb-captures", []);
    const emailToModes = readJson("wb-email-to-modes", []);
    const emailImportance = readJson("wb-email-importance", []);
    const staffUsers = readJson("wb-staff", []);
    const forms = readJson("wb-forms", []);
    const initial = readJson("wb-initial", {});

    const stepsList = document.getElementById("wb-steps");
    const stepsInput = document.getElementById("wb-steps-json");
    const preview = document.getElementById("wb-preview");
    const addType = document.getElementById("wb-add-type");
    const triggerSelect = document.getElementById("wb-trigger");
    const formSelect = document.getElementById("wb-form-key");
    const triggerHelp = document.getElementById("wb-trigger-help");

    let steps = normalize(initial.steps || []);
    let dragIndex = null;

    function normalize(list) {
        return (list || []).map((s) => ({
            id: s.id || "",
            type: s.type || "review",
            label: s.label || "",
            assignee_mode: s.assignee_mode || "user",
            assignee_user_id: s.assignee_user_id || null,
            backup_user_id: s.backup_user_id || null,
            form_key: s.form_key || "",
            actions: s.actions || [],
            capture: s.capture || [],
            email_to_mode: s.email_to_mode || "requester",
            email_to_user_id: s.email_to_user_id || null,
            email_cc_user_id: s.email_cc_user_id || null,
            email_subject: s.email_subject || "",
            email_body: s.email_body || "",
            email_importance: s.email_importance || "normal",
            email_request_read_receipt: !!s.email_request_read_receipt,
            notes: s.notes || "",
            _idTouched: !!s.id,
        }));
    }

    function slugify(text) {
        return (text || "")
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "_")
            .replace(/^_+|_+$/g, "")
            .slice(0, 40) || "step";
    }

    function uniqueId(base) {
        let candidate = base;
        let n = 2;
        const used = new Set(steps.map((s) => s.id).filter(Boolean));
        while (used.has(candidate)) {
            candidate = `${base}_${n}`;
            n += 1;
        }
        return candidate;
    }

    function staffName(id) {
        if (!id) return "— not assigned —";
        const u = staffUsers.find((s) => s.id === id);
        return u ? u.name : `User #${id}`;
    }

    function formLabel(key) {
        if (!key) return "—";
        const f = forms.find((x) => x.key === key);
        return f ? f.label : key;
    }

    function emailToLabel(step) {
        if (step.email_to_mode === "requester") {
            return "the staff member who started it";
        }
        return staffName(step.email_to_user_id);
    }

    function defaultStep(type) {
        const meta = stepTypes[type] || {};
        const label = meta.label || "New step";
        const step = {
            id: uniqueId(slugify(label)),
            type,
            label,
            assignee_mode: meta.has_assignee ? (type === "form" ? "requester" : "user") : "user",
            assignee_user_id: null,
            backup_user_id: null,
            form_key: meta.has_form ? (formSelect.value || "") : "",
            actions: meta.has_actions ? ["forward"] : [],
            capture: meta.has_capture ? ["comments"] : [],
            email_to_mode: "requester",
            email_to_user_id: null,
            email_cc_user_id: null,
            email_subject: "",
            email_body: "",
            email_importance: "normal",
            email_request_read_receipt: false,
            notes: "",
            _idTouched: false,
        };
        if (meta.has_email) {
            step.label = "Email notification";
            step.id = uniqueId("email_notification");
            step.email_subject = "Update on your HR request";
            step.email_body =
                "Hello,\n\nThere is an update on your request in the HR portal.\n\nPlease sign in to view the details.\n\nThanks";
        }
        return step;
    }

    function serialize() {
        return steps.map((s) => {
            const out = {
                id: s.id,
                type: s.type,
                label: s.label,
                assignee_mode: s.assignee_mode,
                assignee_user_id: s.assignee_user_id || null,
                backup_user_id: s.backup_user_id || null,
                form_key: s.form_key || "",
                actions: s.actions || [],
                capture: s.capture || [],
                notes: s.notes || "",
            };
            if (s.type === "notify" || stepTypes[s.type]?.has_email) {
                out.email_to_mode = s.email_to_mode || "requester";
                out.email_to_user_id = s.email_to_user_id || null;
                out.email_cc_user_id = s.email_cc_user_id || null;
                out.email_subject = s.email_subject || "";
                out.email_body = s.email_body || "";
                out.email_importance = s.email_importance || "normal";
                out.email_request_read_receipt = !!s.email_request_read_receipt;
                // Clear assignee fields — notify is not a "who does this" step
                out.assignee_mode = "user";
                out.assignee_user_id = null;
                out.backup_user_id = null;
            }
            return out;
        });
    }

    function syncHidden() {
        stepsInput.value = JSON.stringify(serialize());
    }

    function escapeAttr(v) {
        return String(v)
            .replace(/&/g, "&amp;")
            .replace(/"/g, "&quot;")
            .replace(/</g, "&lt;");
    }

    function escapeText(v) {
        return String(v)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;");
    }

    function staffOptions(selected, blankLabel) {
        let html = `<option value="">${escapeAttr(blankLabel || "— Not assigned —")}</option>`;
        staffUsers.forEach((u) => {
            html += `<option value="${u.id}" ${String(selected) === String(u.id) ? "selected" : ""}>${escapeAttr(u.name)}</option>`;
        });
        return html;
    }

    function formOptions(selected) {
        let html = '<option value="">— Use workflow form —</option>';
        forms.forEach((f) => {
            html += `<option value="${escapeAttr(f.key)}" ${selected === f.key ? "selected" : ""}>${escapeAttr(f.label)}</option>`;
        });
        return html;
    }

    function selectOptions(choices, selected) {
        return choices
            .map(([value, label]) => {
                return `<option value="${escapeAttr(value)}" ${selected === value ? "selected" : ""}>${escapeAttr(label)}</option>`;
            })
            .join("");
    }

    function checkboxGroup(choices, selected, cls) {
        return choices
            .map(([value, label]) => {
                const checked = (selected || []).includes(value) ? "checked" : "";
                return `<div class="form-check">
                    <input type="checkbox" class="form-check-input ${cls}" data-value="${escapeAttr(value)}" ${checked}>
                    <label class="form-check-label small">${escapeAttr(label)}</label>
                </div>`;
            })
            .join("");
    }

    function renderPreview() {
        const trigger = triggers[triggerSelect.value] || {};
        let html = `<div class="wb-flow">`;
        html += `<div class="wb-node wb-trigger">
            <div class="small text-uppercase text-muted fw-semibold">Starts when</div>
            <div class="fw-semibold">${escapeAttr(trigger.label || triggerSelect.value)}</div>
            ${formSelect.value ? `<div class="small text-muted mt-1">Form: ${escapeAttr(formLabel(formSelect.value))}</div>` : ""}
        </div>`;

        steps.forEach((step, i) => {
            const meta = stepTypes[step.type] || {};
            html += `<div class="wb-arrow"><i class="bi bi-arrow-down"></i></div>`;
            html += `<div class="wb-node">
                <div class="d-flex justify-content-between gap-2">
                    <span class="badge text-bg-light border">${escapeAttr(meta.label || step.type)}</span>
                    <span class="small text-muted">#${i + 1}</span>
                </div>
                <div class="fw-semibold mt-1">${escapeAttr(step.label || "Untitled")}</div>`;
            if (meta.has_email) {
                html += `<div class="small mt-1"><i class="bi bi-envelope me-1"></i>To: ${escapeAttr(emailToLabel(step))}</div>`;
                if (step.email_subject) {
                    html += `<div class="small text-muted">Subject: ${escapeAttr(step.email_subject)}</div>`;
                }
                if (step.email_importance && step.email_importance !== "normal") {
                    html += `<div class="small text-muted">Importance: ${escapeAttr(step.email_importance)}</div>`;
                }
            } else if (meta.has_assignee) {
                if (step.assignee_mode === "requester") {
                    html += `<div class="small mt-1"><i class="bi bi-person me-1"></i>Staff member who started it</div>`;
                } else {
                    html += `<div class="small mt-1"><i class="bi bi-person-check me-1"></i>${escapeAttr(staffName(step.assignee_user_id))}</div>`;
                    if (step.backup_user_id) {
                        html += `<div class="small text-muted">Backup: ${escapeAttr(staffName(step.backup_user_id))}</div>`;
                    }
                }
            }
            if ((step.actions || []).length) {
                html += `<div class="small text-muted mt-1">Actions: ${(step.actions || []).join(", ")}</div>`;
            }
            html += `</div>`;
        });
        html += `</div>`;
        preview.innerHTML = html;
    }

    function emailFieldsHtml(step) {
        return `
            <div class="border rounded p-3 mb-2 bg-light">
                <div class="fw-semibold small mb-2"><i class="bi bi-envelope me-1"></i>Email</div>
                <div class="row g-2 mb-2">
                    <div class="col-md-6">
                        <label class="form-label small mb-1">Send to</label>
                        <select class="form-select form-select-sm wb-email-to-mode">
                            ${selectOptions(emailToModes, step.email_to_mode || "requester")}
                        </select>
                    </div>
                    <div class="col-md-6 wb-email-user-wrap" style="${(step.email_to_mode || "requester") === "requester" ? "display:none" : ""}">
                        <label class="form-label small mb-1">Recipient</label>
                        <select class="form-select form-select-sm wb-email-to-user">
                            ${staffOptions(step.email_to_user_id, "— Choose person —")}
                        </select>
                    </div>
                </div>
                <div class="mb-2">
                    <label class="form-label small mb-1">CC (optional)</label>
                    <select class="form-select form-select-sm wb-email-cc">
                        ${staffOptions(step.email_cc_user_id, "— None —")}
                    </select>
                </div>
                <div class="mb-2">
                    <label class="form-label small mb-1">Subject</label>
                    <input type="text" class="form-control form-control-sm wb-email-subject" value="${escapeAttr(step.email_subject)}">
                </div>
                <div class="mb-2">
                    <label class="form-label small mb-1">Body</label>
                    <textarea class="form-control form-control-sm wb-email-body" rows="5">${escapeText(step.email_body)}</textarea>
                    <div class="form-text">Plain text for now. Placeholders like requester name can come later.</div>
                </div>
                <div class="row g-2 align-items-end">
                    <div class="col-md-6">
                        <label class="form-label small mb-1">Importance</label>
                        <select class="form-select form-select-sm wb-email-importance">
                            ${selectOptions(emailImportance, step.email_importance || "normal")}
                        </select>
                    </div>
                    <div class="col-md-6">
                        <div class="form-check mb-1">
                            <input type="checkbox" class="form-check-input wb-email-receipt" ${step.email_request_read_receipt ? "checked" : ""}>
                            <label class="form-check-label small">Request a read receipt</label>
                        </div>
                    </div>
                </div>
            </div>`;
    }

    function render() {
        stepsList.innerHTML = "";
        steps.forEach((step, index) => {
            const meta = stepTypes[step.type] || {};
            const card = document.createElement("div");
            card.className = "card mb-2 wb-step-card";
            card.draggable = true;
            card.dataset.index = String(index);

            card.innerHTML = `
                <div class="card-body py-3">
                    <div class="d-flex align-items-start gap-2">
                        <div class="text-muted pt-1" title="Drag to reorder"><i class="bi bi-grip-vertical"></i></div>
                        <div class="flex-grow-1">
                            <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
                                <span class="badge text-bg-light border">${escapeAttr(meta.label || step.type)}</span>
                                <div class="btn-group btn-group-sm ms-auto">
                                    <button type="button" class="btn btn-outline-secondary wb-up" ${index === 0 ? "disabled" : ""}><i class="bi bi-arrow-up"></i></button>
                                    <button type="button" class="btn btn-outline-secondary wb-down" ${index === steps.length - 1 ? "disabled" : ""}><i class="bi bi-arrow-down"></i></button>
                                    <button type="button" class="btn btn-outline-danger wb-del"><i class="bi bi-trash"></i></button>
                                </div>
                            </div>
                            <div class="mb-2">
                                <label class="form-label small mb-1">Step name</label>
                                <input type="text" class="form-control form-control-sm wb-label" value="${escapeAttr(step.label)}">
                            </div>
                            ${meta.has_assignee ? `
                            <div class="row g-2 mb-2">
                                <div class="col-md-4">
                                    <label class="form-label small mb-1">Who does this?</label>
                                    <select class="form-select form-select-sm wb-mode">
                                        <option value="user" ${step.assignee_mode === "user" ? "selected" : ""}>Named person</option>
                                        <option value="requester" ${step.assignee_mode === "requester" ? "selected" : ""}>The staff member who started it</option>
                                    </select>
                                </div>
                                <div class="col-md-4 wb-user-fields" style="${step.assignee_mode === "requester" ? "display:none" : ""}">
                                    <label class="form-label small mb-1">Primary</label>
                                    <select class="form-select form-select-sm wb-assignee">${staffOptions(step.assignee_user_id)}</select>
                                </div>
                                <div class="col-md-4 wb-user-fields" style="${step.assignee_mode === "requester" ? "display:none" : ""}">
                                    <label class="form-label small mb-1">Backup</label>
                                    <select class="form-select form-select-sm wb-backup">${staffOptions(step.backup_user_id)}</select>
                                </div>
                            </div>` : ""}
                            ${meta.has_email ? emailFieldsHtml(step) : ""}
                            ${meta.has_form ? `
                            <div class="mb-2">
                                <label class="form-label small mb-1">Form</label>
                                <select class="form-select form-select-sm wb-form">${formOptions(step.form_key)}</select>
                            </div>` : ""}
                            ${meta.has_actions ? `
                            <div class="mb-2">
                                <label class="form-label small mb-1">Allowed actions</label>
                                ${checkboxGroup(actions, step.actions, "wb-action")}
                            </div>` : ""}
                            ${meta.has_capture ? `
                            <div class="mb-2">
                                <label class="form-label small mb-1">Capture on this step</label>
                                ${checkboxGroup(captures, step.capture, "wb-capture")}
                            </div>` : ""}
                            <div class="mb-0">
                                <label class="form-label small mb-1 text-muted">Notes (optional)</label>
                                <input type="text" class="form-control form-control-sm wb-notes" value="${escapeAttr(step.notes)}" placeholder="Guidance for admins…">
                            </div>
                        </div>
                    </div>
                </div>`;

            card.querySelector(".wb-label").addEventListener("input", (e) => {
                step.label = e.target.value;
                if (!step._idTouched) {
                    step.id = uniqueId(slugify(step.label));
                }
                refresh();
            });

            const mode = card.querySelector(".wb-mode");
            if (mode) {
                mode.addEventListener("change", (e) => {
                    step.assignee_mode = e.target.value;
                    render();
                });
            }
            const assignee = card.querySelector(".wb-assignee");
            if (assignee) {
                assignee.addEventListener("change", (e) => {
                    step.assignee_user_id = e.target.value ? parseInt(e.target.value, 10) : null;
                    refresh();
                });
            }
            const backup = card.querySelector(".wb-backup");
            if (backup) {
                backup.addEventListener("change", (e) => {
                    step.backup_user_id = e.target.value ? parseInt(e.target.value, 10) : null;
                    refresh();
                });
            }

            const emailToMode = card.querySelector(".wb-email-to-mode");
            if (emailToMode) {
                emailToMode.addEventListener("change", (e) => {
                    step.email_to_mode = e.target.value;
                    render();
                });
            }
            const emailToUser = card.querySelector(".wb-email-to-user");
            if (emailToUser) {
                emailToUser.addEventListener("change", (e) => {
                    step.email_to_user_id = e.target.value ? parseInt(e.target.value, 10) : null;
                    refresh();
                });
            }
            const emailCc = card.querySelector(".wb-email-cc");
            if (emailCc) {
                emailCc.addEventListener("change", (e) => {
                    step.email_cc_user_id = e.target.value ? parseInt(e.target.value, 10) : null;
                    refresh();
                });
            }
            const emailSubject = card.querySelector(".wb-email-subject");
            if (emailSubject) {
                emailSubject.addEventListener("input", (e) => {
                    step.email_subject = e.target.value;
                    refresh();
                });
            }
            const emailBody = card.querySelector(".wb-email-body");
            if (emailBody) {
                emailBody.addEventListener("input", (e) => {
                    step.email_body = e.target.value;
                    syncHidden();
                });
            }
            const emailImportance = card.querySelector(".wb-email-importance");
            if (emailImportance) {
                emailImportance.addEventListener("change", (e) => {
                    step.email_importance = e.target.value;
                    refresh();
                });
            }
            const emailReceipt = card.querySelector(".wb-email-receipt");
            if (emailReceipt) {
                emailReceipt.addEventListener("change", (e) => {
                    step.email_request_read_receipt = e.target.checked;
                    syncHidden();
                });
            }

            const form = card.querySelector(".wb-form");
            if (form) {
                form.addEventListener("change", (e) => {
                    step.form_key = e.target.value;
                    refresh();
                });
            }
            card.querySelectorAll(".wb-action").forEach((cb) => {
                cb.addEventListener("change", () => {
                    step.actions = Array.from(card.querySelectorAll(".wb-action:checked")).map((x) => x.dataset.value);
                    refresh();
                });
            });
            card.querySelectorAll(".wb-capture").forEach((cb) => {
                cb.addEventListener("change", () => {
                    step.capture = Array.from(card.querySelectorAll(".wb-capture:checked")).map((x) => x.dataset.value);
                    refresh();
                });
            });
            card.querySelector(".wb-notes").addEventListener("input", (e) => {
                step.notes = e.target.value;
                syncHidden();
            });

            card.querySelector(".wb-del").addEventListener("click", () => {
                steps.splice(index, 1);
                render();
            });
            card.querySelector(".wb-up").addEventListener("click", () => {
                if (index > 0) {
                    [steps[index - 1], steps[index]] = [steps[index], steps[index - 1]];
                    render();
                }
            });
            card.querySelector(".wb-down").addEventListener("click", () => {
                if (index < steps.length - 1) {
                    [steps[index + 1], steps[index]] = [steps[index], steps[index + 1]];
                    render();
                }
            });

            card.addEventListener("dragstart", () => {
                dragIndex = index;
                card.classList.add("opacity-50");
            });
            card.addEventListener("dragend", () => {
                dragIndex = null;
                card.classList.remove("opacity-50");
            });
            card.addEventListener("dragover", (e) => e.preventDefault());
            card.addEventListener("drop", (e) => {
                e.preventDefault();
                if (dragIndex === null || dragIndex === index) return;
                const moved = steps.splice(dragIndex, 1)[0];
                steps.splice(index, 0, moved);
                render();
            });

            stepsList.appendChild(card);
        });

        syncHidden();
        renderPreview();
        updateTriggerHelp();
    }

    function refresh() {
        syncHidden();
        renderPreview();
    }

    function updateTriggerHelp() {
        const t = triggers[triggerSelect.value];
        triggerHelp.textContent = t ? t.description : "";
        const needsForm = t && t.needs_form;
        formSelect.closest(".wb-form-wrap").style.display = needsForm ? "" : "none";
    }

    document.getElementById("wb-add-btn").addEventListener("click", () => {
        steps.push(defaultStep(addType.value));
        render();
        stepsList.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });

    triggerSelect.addEventListener("change", () => {
        updateTriggerHelp();
        refresh();
    });
    formSelect.addEventListener("change", refresh);

    document.getElementById("workflow-builder-form").addEventListener("submit", () => {
        syncHidden();
    });

    render();
})();
