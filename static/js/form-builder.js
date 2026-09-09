(function () {
    "use strict";

    const root = document.getElementById("form-builder");
    if (!root) return;

    function readJsonScript(id, fallback) {
        const el = document.getElementById(id);
        if (!el) return fallback;
        try {
            return JSON.parse(el.textContent);
        } catch (err) {
            return fallback;
        }
    }

    const fieldTypes = readJsonScript("fb-field-types", {});
    const initialSchema = readJsonScript("fb-initial-schema", []);

    const fieldsList = document.getElementById("fb-fields");
    const previewStaff = document.getElementById("fb-preview-staff");
    const previewReviewer = document.getElementById("fb-preview-reviewer");
    const schemaInput = document.getElementById("fb-schema-json");
    const addFieldSelect = document.getElementById("fb-add-type");
    const advancedJson = document.getElementById("fb-advanced-json");

    let fields = normalizeSchema(initialSchema);
    let dragIndex = null;

    function slugify(text) {
        return (text || "")
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "_")
            .replace(/^_+|_+$/g, "")
            .slice(0, 48) || "field";
    }

    function uniqueId(base) {
        let candidate = base;
        let n = 2;
        const used = new Set(fields.map((f) => f.id).filter(Boolean));
        while (used.has(candidate)) {
            candidate = `${base}_${n}`;
            n += 1;
        }
        return candidate;
    }

    function defaultField(type) {
        const meta = fieldTypes[type] || {};
        const field = { type, label: meta.label || "New field" };
        if (meta.has_filled_by) {
            field.filled_by = "staff";
        }
        if (meta.has_required) {
            field.required = false;
        }
        if (meta.has_options) {
            field.options = ["Option 1", "Option 2"];
        }
        if (type !== "section_heading" && type !== "help_text") {
            field.id = uniqueId(slugify(field.label));
        }
        return field;
    }

    function normalizeSchema(schema) {
        return (schema || []).map((field) => {
            const copy = { ...field };
            if (copy.options && !Array.isArray(copy.options)) {
                copy.options = [];
            }
            return copy;
        });
    }

    function serialize() {
        return fields.map((field) => {
            const out = { type: field.type, label: field.label };
            if (field.id) out.id = field.id;
            if (field.filled_by) out.filled_by = field.filled_by;
            if (fieldTypes[field.type]?.has_required) {
                out.required = !!field.required;
            }
            if (fieldTypes[field.type]?.has_options) {
                out.options = (field.options || []).filter((o) => o.trim());
            }
            return out;
        });
    }

    function syncHiddenInput() {
        const json = JSON.stringify(serialize(), null, 2);
        schemaInput.value = json;
        if (advancedJson) advancedJson.value = json;
    }

    function renderPreview(container, filledBy) {
        container.innerHTML = "";
        const visible = fields.filter((f) => {
            const meta = fieldTypes[f.type];
            if (!meta) return false;
            if (!meta.has_filled_by) return true;
            return f.filled_by === filledBy;
        });

        if (!visible.length) {
            container.innerHTML = '<p class="text-muted small mb-0">No fields for this view.</p>';
            return;
        }

        visible.forEach((field) => {
            if (field.type === "section_heading") {
                const h = document.createElement("h6");
                h.className = "mt-3 mb-2 fw-semibold";
                h.textContent = field.label || "Section";
                container.appendChild(h);
                return;
            }
            if (field.type === "help_text") {
                const p = document.createElement("p");
                p.className = "text-muted small";
                p.textContent = field.label || "";
                container.appendChild(p);
                return;
            }

            const wrap = document.createElement("div");
            wrap.className = "mb-3";

            const label = document.createElement("label");
            label.className = "form-label";
            label.textContent = field.label || field.id;
            if (field.required) {
                const req = document.createElement("span");
                req.className = "text-danger";
                req.textContent = " *";
                label.appendChild(req);
            }
            wrap.appendChild(label);

            let input;
            if (field.type === "long_text") {
                input = document.createElement("textarea");
                input.className = "form-control";
                input.rows = 3;
                input.disabled = true;
            } else if (field.type === "yes_no") {
                ["Yes", "No"].forEach((text, i) => {
                    const div = document.createElement("div");
                    div.className = "form-check";
                    const radio = document.createElement("input");
                    radio.type = "radio";
                    radio.className = "form-check-input";
                    radio.name = `preview_${field.id}`;
                    radio.disabled = true;
                    const lbl = document.createElement("label");
                    lbl.className = "form-check-label";
                    lbl.textContent = text;
                    div.appendChild(radio);
                    div.appendChild(lbl);
                    wrap.appendChild(div);
                });
                container.appendChild(wrap);
                return;
            } else if (field.type === "single_choice") {
                input = document.createElement("select");
                input.className = "form-select";
                const blank = document.createElement("option");
                blank.textContent = "Choose…";
                input.appendChild(blank);
                (field.options || []).forEach((opt) => {
                    const o = document.createElement("option");
                    o.textContent = opt;
                    input.appendChild(o);
                });
                input.disabled = true;
            } else if (field.type === "multiple_choice") {
                (field.options || []).forEach((opt) => {
                    const div = document.createElement("div");
                    div.className = "form-check";
                    const cb = document.createElement("input");
                    cb.type = "checkbox";
                    cb.className = "form-check-input";
                    cb.disabled = true;
                    const lbl = document.createElement("label");
                    lbl.className = "form-check-label";
                    lbl.textContent = opt;
                    div.appendChild(cb);
                    div.appendChild(lbl);
                    wrap.appendChild(div);
                });
                container.appendChild(wrap);
                return;
            } else if (field.type === "date") {
                input = document.createElement("input");
                input.type = "date";
                input.className = "form-control";
                input.disabled = true;
            } else if (field.type === "number") {
                input = document.createElement("input");
                input.type = "number";
                input.className = "form-control";
                input.disabled = true;
            } else {
                input = document.createElement("input");
                input.type = "text";
                input.className = "form-control";
                input.disabled = true;
            }

            wrap.appendChild(input);
            container.appendChild(wrap);
        });
    }

    function render() {
        fieldsList.innerHTML = "";
        fields.forEach((field, index) => {
            const meta = fieldTypes[field.type] || {};
            const card = document.createElement("div");
            card.className = "card mb-2 fb-field-card";
            card.draggable = true;
            card.dataset.index = String(index);

            card.innerHTML = `
                <div class="card-body py-3">
                    <div class="d-flex align-items-start gap-2">
                        <div class="text-muted pt-1 fb-drag-handle" title="Drag to reorder">
                            <i class="bi bi-grip-vertical"></i>
                        </div>
                        <div class="flex-grow-1">
                            <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
                                <span class="badge text-bg-light border">${meta.label || field.type}</span>
                                <div class="btn-group btn-group-sm ms-auto">
                                    <button type="button" class="btn btn-outline-secondary fb-move-up" title="Move up" ${index === 0 ? "disabled" : ""}>
                                        <i class="bi bi-arrow-up"></i>
                                    </button>
                                    <button type="button" class="btn btn-outline-secondary fb-move-down" title="Move down" ${index === fields.length - 1 ? "disabled" : ""}>
                                        <i class="bi bi-arrow-down"></i>
                                    </button>
                                    <button type="button" class="btn btn-outline-danger fb-delete" title="Remove">
                                        <i class="bi bi-trash"></i>
                                    </button>
                                </div>
                            </div>
                            <div class="mb-2">
                                <label class="form-label small mb-1">${field.type === "help_text" ? "Help text" : field.type === "section_heading" ? "Heading" : "Question label"}</label>
                                <input type="text" class="form-control form-control-sm fb-label" value="${escapeAttr(field.label || "")}">
                            </div>
                            ${meta.has_filled_by ? `
                            <div class="row g-2 mb-2">
                                <div class="col-md-6">
                                    <label class="form-label small mb-1">Filled in by</label>
                                    <select class="form-select form-select-sm fb-filled-by">
                                        <option value="staff" ${field.filled_by === "staff" ? "selected" : ""}>Staff member</option>
                                        <option value="reviewer" ${field.filled_by === "reviewer" ? "selected" : ""}>Reviewer (PA / HR)</option>
                                    </select>
                                </div>
                                <div class="col-md-6 d-flex align-items-end">
                                    <div class="form-check mb-2">
                                        <input type="checkbox" class="form-check-input fb-required" ${field.required ? "checked" : ""}>
                                        <label class="form-check-label small">Required</label>
                                    </div>
                                </div>
                            </div>` : ""}
                            ${field.id !== undefined ? `
                            <div class="mb-2">
                                <label class="form-label small mb-1 text-muted">Field ID <span class="fw-normal">(for records — usually leave as-is)</span></label>
                                <input type="text" class="form-control form-control-sm font-monospace fb-id" value="${escapeAttr(field.id || "")}">
                            </div>` : ""}
                            ${meta.has_options ? `
                            <div class="mb-0">
                                <label class="form-label small mb-1">Choices <span class="fw-normal">(one per line)</span></label>
                                <textarea class="form-control form-control-sm fb-options" rows="3">${escapeText((field.options || []).join("\n"))}</textarea>
                            </div>` : ""}
                        </div>
                    </div>
                </div>
            `;

            card.querySelector(".fb-label").addEventListener("input", (e) => {
                field.label = e.target.value;
                if (field.id !== undefined && !field._idTouched) {
                    field.id = uniqueId(slugify(field.label));
                    card.querySelector(".fb-id").value = field.id;
                }
                refresh();
            });

            const idInput = card.querySelector(".fb-id");
            if (idInput) {
                idInput.addEventListener("input", (e) => {
                    field._idTouched = true;
                    field.id = slugify(e.target.value.replace(/-/g, "_"));
                    e.target.value = field.id;
                    refresh();
                });
            }

            const filledBy = card.querySelector(".fb-filled-by");
            if (filledBy) {
                filledBy.addEventListener("change", (e) => {
                    field.filled_by = e.target.value;
                    refresh();
                });
            }

            const required = card.querySelector(".fb-required");
            if (required) {
                required.addEventListener("change", (e) => {
                    field.required = e.target.checked;
                    refresh();
                });
            }

            const options = card.querySelector(".fb-options");
            if (options) {
                options.addEventListener("input", (e) => {
                    field.options = e.target.value.split("\n").map((s) => s.trim()).filter(Boolean);
                    refresh();
                });
            }

            card.querySelector(".fb-delete").addEventListener("click", () => {
                fields.splice(index, 1);
                render();
            });

            card.querySelector(".fb-move-up").addEventListener("click", () => {
                if (index > 0) {
                    [fields[index - 1], fields[index]] = [fields[index], fields[index - 1]];
                    render();
                }
            });

            card.querySelector(".fb-move-down").addEventListener("click", () => {
                if (index < fields.length - 1) {
                    [fields[index + 1], fields[index]] = [fields[index], fields[index + 1]];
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
            card.addEventListener("dragover", (e) => {
                e.preventDefault();
            });
            card.addEventListener("drop", (e) => {
                e.preventDefault();
                if (dragIndex === null || dragIndex === index) return;
                const moved = fields.splice(dragIndex, 1)[0];
                fields.splice(index, 0, moved);
                render();
            });

            fieldsList.appendChild(card);
        });

        renderPreview(previewStaff, "staff");
        renderPreview(previewReviewer, "reviewer");
        syncHiddenInput();
    }

    function refresh() {
        renderPreview(previewStaff, "staff");
        renderPreview(previewReviewer, "reviewer");
        syncHiddenInput();
    }

    function escapeAttr(value) {
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/"/g, "&quot;")
            .replace(/</g, "&lt;");
    }

    function escapeText(value) {
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;");
    }

    document.getElementById("fb-add-btn").addEventListener("click", () => {
        const type = addFieldSelect.value;
        if (!type) return;
        fields.push(defaultField(type));
        render();
        fieldsList.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });

    if (advancedJson) {
        advancedJson.addEventListener("change", () => {
            try {
                fields = normalizeSchema(JSON.parse(advancedJson.value || "[]"));
                render();
            } catch (err) {
                alert("Invalid JSON — changes not applied.");
            }
        });
    }

    document.getElementById("form-builder-form").addEventListener("submit", () => {
        syncHiddenInput();
    });

    render();
})();
