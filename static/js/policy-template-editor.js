(function () {
    "use strict";

    const form = document.getElementById("policy-template-form");
    if (!form) return;

    const sectionsRoot = document.getElementById("pt-sections");
    const previewRoot = document.getElementById("pt-preview");
    const hiddenInput = document.getElementById("pt-sections-json");
    const addBtn = document.getElementById("pt-add-section");
    const addType = document.getElementById("pt-add-type");

    function readJsonScript(id, fallback) {
        const el = document.getElementById(id);
        if (!el) return fallback;
        try {
            return JSON.parse(el.textContent);
        } catch (err) {
            return fallback;
        }
    }

    function newId() {
        return Math.random().toString(16).slice(2, 14);
    }

    const sectionTypes = readJsonScript("pt-section-types", {
        heading_text: { label: "Text with heading" },
        table: { label: "Table" },
        image: { label: "Image" },
    });

    function typeLabel(type) {
        return (sectionTypes[type] && sectionTypes[type].label) || type;
    }

    function normalizeSection(s) {
        const type = (s && s.type && sectionTypes[s.type]) ? s.type : "heading_text";
        return {
            id: (s && s.id) || newId(),
            type,
            title: (s && s.title) || (type === "heading_text" ? "Section" : typeLabel(type)),
            help_text: (s && s.help_text) || "",
            required: !!(s && s.required),
        };
    }

    let sections = readJsonScript("pt-initial-sections", []);
    if (!Array.isArray(sections)) sections = [];
    sections = sections.map(normalizeSection);

    let dragIndex = null;

    function escapeText(value) {
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;");
    }

    function escapeAttr(value) {
        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/"/g, "&quot;")
            .replace(/</g, "&lt;");
    }

    function syncHidden() {
        hiddenInput.value = JSON.stringify(sections);
    }

    function fieldValue(id) {
        const el = document.getElementById(id);
        return el ? el.value : "";
    }

    function logoUrl() {
        const clear = document.getElementById("pt-clear-logo");
        if (clear && clear.checked) return "";
        const img = document.getElementById("pt-logo-preview-img");
        if (img && img.src && !img.src.endsWith("/") && img.style.display !== "none") {
            // Prefer object URL / data URL from live file pick, else saved URL
            if (img.dataset.objectUrl) return img.dataset.objectUrl;
            if (img.getAttribute("data-logo-url")) return img.getAttribute("data-logo-url");
            if (img.getAttribute("src")) return img.getAttribute("src");
        }
        return "";
    }

    function renderPreview() {
        if (!previewRoot) return;
        const org = fieldValue("pt-org") || "West Gate School";
        const tagline = fieldValue("pt-header");
        const footer = fieldValue("pt-footer");
        const responsibility = fieldValue("pt-responsibility");
        const logo = logoUrl();

        let html = `<div class="border rounded p-3 bg-white small">`;

        // Front page — centred brand like school PDF
        html += `<div class="mb-4 pb-3 border-bottom">`;
        html += `<div class="text-uppercase text-muted mb-2" style="letter-spacing:.08em;font-size:.7rem;">Front page (A4)</div>`;
        html += `<div class="text-center mb-3">`;
        if (logo) {
            html += `<img src="${escapeAttr(logo)}" alt="" class="mb-2" style="max-height:4.5rem;max-width:11rem;object-fit:contain;">`;
        }
        if (tagline) {
            html += `<div class="d-inline-block px-3 py-1 mb-2 text-white small fw-semibold text-uppercase" style="background:#1e3a5f;letter-spacing:.12em;">${escapeText(tagline)}</div>`;
        }
        if (!logo) {
            html += `<div class="text-muted small">${escapeText(org)}</div>`;
        }
        html += `</div>`;
        html += `<div class="text-center fw-semibold mb-1">Sample Policy Title</div>`;
        html += `<div class="text-center text-muted mb-3">Guidelines and procedures for promoting high standards</div>`;

        html += `<div class="fw-semibold mb-2">Document details</div>`;
        html += `<table class="table table-sm table-bordered mb-3"><tbody>`;
        html += `<tr><td colspan="4" class="small" style="background:#d6e6f5;">This Policy was approved as follows:</td></tr>`;
        [
            ["Approver", "Headteacher", "Date", "—"],
            ["Ratified by", "Approved by Governors", "Date", "—"],
            ["Reviewer", "—", "Version", "1.0"],
            ["Review Date", "—", "Review Frequency", "Annually"],
            ["Status", "Statutory", "Next Review Date", "—"],
            ["Website", "Yes", "", ""],
        ].forEach((cells) => {
            html += `<tr>`;
            html += `<th class="w-25" style="background:#f0f0f0;">${escapeText(cells[0])}</th><td>${escapeText(cells[1])}</td>`;
            html += `<th class="w-25" style="background:#f0f0f0;">${escapeText(cells[2])}</th><td>${escapeText(cells[3])}</td>`;
            html += `</tr>`;
        });
        html += `</tbody></table>`;

        if (responsibility) {
            responsibility.split(/\n+/).forEach((para) => {
                if (para.trim()) {
                    html += `<p class="text-muted mb-2">${escapeText(para.trim())}</p>`;
                }
            });
        }
        html += `</div>`;

        // Contents
        html += `<div class="mb-4 pb-3 border-bottom">`;
        html += `<div class="text-uppercase text-muted mb-2" style="letter-spacing:.08em;font-size:.7rem;">Contents (automatic)</div>`;
        html += `<ol class="mb-0 ps-3">`;
        const tocItems = sections.filter((s) => s.type === "heading_text" && s.title);
        if (tocItems.length) {
            tocItems.forEach((s) => {
                html += `<li>${escapeText(s.title)}</li>`;
            });
        } else {
            html += `<li class="text-muted">Headings from text blocks appear here</li>`;
        }
        html += `<li>Document history</li>`;
        html += `</ol></div>`;

        // Body
        html += `<div class="mb-4 pb-3 border-bottom">`;
        html += `<div class="text-uppercase text-muted mb-2" style="letter-spacing:.08em;font-size:.7rem;">Body</div>`;
        if (!sections.length) {
            html += `<p class="text-muted mb-0">No body blocks yet.</p>`;
        }
        sections.forEach((section) => {
            html += `<div class="mb-3">`;
            if (section.type === "heading_text") {
                html += `<div class="fw-semibold">${escapeText(section.title || "Section")}`;
                if (section.required) html += ` <span class="text-danger">*</span>`;
                html += `</div>`;
                if (section.help_text) {
                    html += `<div class="text-muted mb-1">${escapeText(section.help_text)}</div>`;
                }
                html += `<div class="border rounded bg-light px-2 py-3 text-muted">Author writes text here…</div>`;
            } else if (section.type === "table") {
                html += `<div class="fw-semibold">${escapeText(section.title || "Table")}`;
                if (section.required) html += ` <span class="text-danger">*</span>`;
                html += ` <span class="badge text-bg-light border">Table</span></div>`;
                if (section.help_text) {
                    html += `<div class="text-muted mb-1">${escapeText(section.help_text)}</div>`;
                }
                html += `<table class="table table-sm table-bordered mb-0"><thead><tr><th>Column A</th><th>Column B</th></tr></thead>`;
                html += `<tbody><tr><td class="text-muted">…</td><td class="text-muted">…</td></tr></tbody></table>`;
            } else if (section.type === "image") {
                html += `<div class="fw-semibold">${escapeText(section.title || "Image")}`;
                if (section.required) html += ` <span class="text-danger">*</span>`;
                html += ` <span class="badge text-bg-light border">Image</span></div>`;
                if (section.help_text) {
                    html += `<div class="text-muted mb-1">${escapeText(section.help_text)}</div>`;
                }
                html += `<div class="border rounded bg-light text-center text-muted py-4"><i class="bi bi-image"></i> Image placeholder</div>`;
            }
            html += `</div>`;
        });
        html += `</div>`;

        // Document history
        html += `<div class="mb-2">`;
        html += `<div class="text-uppercase text-muted mb-2" style="letter-spacing:.08em;font-size:.7rem;">Document history (automatic)</div>`;
        html += `<div class="fw-semibold mb-2">Document history</div>`;
        html += `<table class="table table-sm table-bordered mb-0"><thead><tr><th>Version</th><th>Date</th><th>Summary</th></tr></thead>`;
        html += `<tbody><tr><td>1.0</td><td class="text-muted">—</td><td class="text-muted">Built from version history</td></tr></tbody></table>`;
        html += `</div>`;

        if (footer) {
            html += `<div class="small text-muted border-top pt-2 mt-3">${escapeText(footer)}</div>`;
        }
        html += `</div>`;
        previewRoot.innerHTML = html;
    }

    function render() {
        sectionsRoot.innerHTML = "";
        if (!sections.length) {
            sectionsRoot.innerHTML = `<p class="text-muted small mb-0">No body blocks yet — add text, a table, or an image.</p>`;
        }
        sections.forEach((section, index) => {
            const card = document.createElement("div");
            card.className = "card mb-2";
            card.draggable = true;
            card.dataset.index = String(index);
            card.innerHTML = `
                <div class="card-body py-3">
                    <div class="d-flex align-items-start gap-2">
                        <div class="text-muted pt-1" title="Drag to reorder"><i class="bi bi-grip-vertical"></i></div>
                        <div class="flex-grow-1">
                            <div class="d-flex flex-wrap align-items-center gap-2 mb-2">
                                <span class="badge text-bg-light border">${escapeText(typeLabel(section.type))}</span>
                                <div class="form-check ms-1">
                                    <input type="checkbox" class="form-check-input pt-required" ${section.required ? "checked" : ""}>
                                    <label class="form-check-label small">Required</label>
                                </div>
                                <button type="button" class="btn btn-sm btn-outline-danger ms-auto pt-delete" title="Remove">
                                    <i class="bi bi-trash"></i>
                                </button>
                            </div>
                            <div class="mb-2">
                                <input type="text" class="form-control form-control-sm pt-title"
                                       value="${escapeAttr(section.title)}"
                                       placeholder="${section.type === "heading_text" ? "Heading" : "Label"}">
                            </div>
                            <input type="text" class="form-control form-control-sm pt-help"
                                   value="${escapeAttr(section.help_text)}"
                                   placeholder="Help text for authors (optional)">
                        </div>
                    </div>
                </div>
            `;

            card.querySelector(".pt-title").addEventListener("input", (e) => {
                section.title = e.target.value;
                renderPreview();
                syncHidden();
            });
            card.querySelector(".pt-help").addEventListener("input", (e) => {
                section.help_text = e.target.value;
                renderPreview();
                syncHidden();
            });
            card.querySelector(".pt-required").addEventListener("change", (e) => {
                section.required = e.target.checked;
                renderPreview();
                syncHidden();
            });
            card.querySelector(".pt-delete").addEventListener("click", () => {
                sections.splice(index, 1);
                render();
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
                const moved = sections.splice(dragIndex, 1)[0];
                sections.splice(index, 0, moved);
                render();
            });

            sectionsRoot.appendChild(card);
        });
        renderPreview();
        syncHidden();
    }

    addBtn.addEventListener("click", () => {
        const type = (addType && addType.value) || "heading_text";
        const defaults = {
            heading_text: { title: "New section", required: false },
            table: { title: "Table", required: false },
            image: { title: "Image", required: false },
        };
        const base = defaults[type] || defaults.heading_text;
        sections.push(normalizeSection({ type, ...base, id: newId() }));
        render();
        sectionsRoot.lastElementChild?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });

    ["pt-org", "pt-header", "pt-footer", "pt-responsibility"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("input", renderPreview);
    });
    const clearLogo = document.getElementById("pt-clear-logo");
    if (clearLogo) {
        clearLogo.addEventListener("change", () => {
            const wrap = document.getElementById("pt-logo-preview-wrap");
            const img = document.getElementById("pt-logo-preview-img");
            if (clearLogo.checked) {
                if (wrap) wrap.style.display = "none";
            } else if (img && (img.dataset.logoUrl || img.dataset.objectUrl)) {
                if (wrap) wrap.style.display = "";
                img.src = img.dataset.objectUrl || img.dataset.logoUrl;
            }
            renderPreview();
        });
    }

    const logoInput = document.getElementById("pt-logo");
    if (logoInput) {
        logoInput.addEventListener("change", () => {
            const file = logoInput.files && logoInput.files[0];
            const wrap = document.getElementById("pt-logo-preview-wrap");
            const img = document.getElementById("pt-logo-preview-img");
            if (!file || !img) {
                renderPreview();
                return;
            }
            if (img.dataset.objectUrl) {
                URL.revokeObjectURL(img.dataset.objectUrl);
            }
            const url = URL.createObjectURL(file);
            img.dataset.objectUrl = url;
            img.src = url;
            if (wrap) wrap.style.display = "";
            if (clearLogo) clearLogo.checked = false;
            renderPreview();
        });
    }

    form.addEventListener("submit", () => syncHidden());
    render();
})();
