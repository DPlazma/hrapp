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
    const emailPlaceholderHelp = readJson(
        "wb-email-placeholder-help",
        "Placeholders: {{requester}}, {{period}}, {{type}}, {{category}}, {{payment}}, {{cover}}, {{reason}}, {{actor}}, {{decision}}, {{details}}, {{link}}"
    );
    const decisionEmailActions = ["approve", "decline", "close"];
    const emailPlaceholders = [
        ["requester", "Staff name"],
        ["period", "When / dates"],
        ["type", "Absence / request type"],
        ["category", "Arbor category"],
        ["payment", "Paid / unpaid"],
        ["cover", "Cover required"],
        ["reason", "Reason"],
        ["bm_comments", "BM comments"],
        ["head_comments", "Head comments"],
        ["actor", "Person who acted"],
        ["decision", "Decision (Approved / Declined…)"],
        ["status", "Status"],
        ["details", "Full details block"],
        ["arbor_status", "Arbor note (approvals)"],
        ["link", "Link to the request"],
    ];
    // Remember caret when leaving a body field so the placeholder dropdown can insert there.
    const bodyCaret = new WeakMap();
    const assigneeModes = readJson("wb-assignee-modes", [
        ["user", "Named person"],
        ["requester", "The staff member who started it"],
        ["choose_at_start", "Chosen when case starts"],
    ]);
    const waitUnits = readJson("wb-wait-units", [
        ["days", "Days"],
        ["weeks", "Weeks"],
        ["months", "Months"],
    ]);
    const waitFromModes = readJson("wb-wait-from-modes", [
        ["previous_step", "When the previous step finished"],
        ["case_start", "When the case started"],
    ]);
    const showPriorModes = readJson("wb-show-prior-modes", [
        ["off", "Don’t show"],
        ["all", "All previous forms & reviews"],
        ["selected", "Selected earlier steps…"],
    ]);
    const roleChoices = readJson("wb-role-choices", []);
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
            assignee_role: s.assignee_role || "",
            start_slot: s.start_slot || "",
            start_slot_label: s.start_slot_label || "",
            wait_months_key: s.wait_months_key || "",
            wait_months: s.wait_months != null ? s.wait_months : null,
            wait_amount: s.wait_amount != null ? s.wait_amount : (s.wait_months != null ? s.wait_months : null),
            wait_unit: s.wait_unit || (s.wait_months != null || s.wait_months_key ? "months" : ""),
            wait_from: s.wait_from || (s.wait_months != null || s.wait_months_key ? "case_start" : ""),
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
            action_emails: normalizeActionEmails(s.action_emails),
            notes: s.notes || "",
            show_prior: s.show_prior || (s.type === "review" ? "all" : "off"),
            show_prior_step_ids: Array.isArray(s.show_prior_step_ids) ? s.show_prior_step_ids : [],
            show_prior_answers: s.show_prior_answers !== false,
            show_prior_decisions: s.show_prior_decisions !== false,
            _idTouched: !!s.id,
        }));
    }

    function normalizeActionEmails(raw) {
        const out = {};
        if (!raw || typeof raw !== "object") return out;
        Object.keys(raw).forEach((action) => {
            const tpl = raw[action];
            if (!tpl || typeof tpl !== "object") return;
            out[action] = {
                enabled: tpl.enabled !== false,
                to_mode: tpl.to_mode || "requester",
                to_user_id: tpl.to_user_id || null,
                cc_user_id: tpl.cc_user_id || null,
                subject: tpl.subject || "",
                body: tpl.body || "",
                importance: tpl.importance || "normal",
                request_read_receipt: !!tpl.request_read_receipt,
            };
        });
        return out;
    }

    function defaultDecisionEmail(action) {
        const label = (action || "update").replace(/_/g, " ");
        return {
            enabled: true,
            to_mode: "requester",
            to_user_id: null,
            cc_user_id: null,
            subject: `Update on your HR request — ${label}`,
            body:
                "Hello {{requester}},\n\n" +
                "There is an update on your request in the HR portal.\n\n" +
                "Decision: {{decision}}\n" +
                "By: {{actor}}\n\n" +
                "{{details}}\n\n" +
                "View details: {{link}}\n",
            importance: "normal",
            request_read_receipt: false,
        };
    }

    function ensureDecisionEmails(step) {
        if (!step.action_emails || typeof step.action_emails !== "object") {
            step.action_emails = {};
        }
        (step.actions || []).forEach((action) => {
            if (!decisionEmailActions.includes(action)) return;
            if (!step.action_emails[action]) {
                step.action_emails[action] = defaultDecisionEmail(action);
            }
        });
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

    function roleLabel(key) {
        const found = roleChoices.find((r) => r.id === key);
        return found ? found.label : key || "—";
    }

    function assigneeSummary(step) {
        const mode = step.assignee_mode || "user";
        if (mode === "requester") return "Staff member who started it";
        if (mode === "choose_at_start") {
            const label = (step.start_slot_label || step.start_slot || "person").trim();
            return `Chosen at start (${label})`;
        }
        if (mode === "previous") return "Person from a previous step";
        if (mode === "line_manager") return "Subject's line manager";
        if (mode === "pathway_lead") return "Subject's pathway lead";
        if (mode === "role") return `Role: ${roleLabel(step.assignee_role)}`;
        let text = staffName(step.assignee_user_id);
        if (step.backup_user_id) text += ` (backup: ${staffName(step.backup_user_id)})`;
        return text;
    }

    function assigneeFieldsHtml(step) {
        const mode = step.assignee_mode || "user";
        let html = `
            <div class="row g-2 mb-2">
                <div class="col-md-6">
                    <label class="form-label small mb-1">Who does this?</label>
                    <select class="form-select form-select-sm wb-mode">
                        ${selectOptions(assigneeModes, mode)}
                    </select>
                </div>`;
        if (mode === "user") {
            html += `
                <div class="col-md-3">
                    <label class="form-label small mb-1">Primary</label>
                    <select class="form-select form-select-sm wb-assignee">${staffOptions(step.assignee_user_id)}</select>
                </div>
                <div class="col-md-3">
                    <label class="form-label small mb-1">Backup</label>
                    <select class="form-select form-select-sm wb-backup">${staffOptions(step.backup_user_id)}</select>
                </div>`;
        } else if (mode === "choose_at_start") {
            html += `
                <div class="col-md-3">
                    <label class="form-label small mb-1">Slot key</label>
                    <input type="text" class="form-control form-control-sm wb-start-slot"
                           value="${escapeAttr(step.start_slot || "")}"
                           placeholder="e.g. line_manager">
                </div>
                <div class="col-md-3">
                    <label class="form-label small mb-1">Label on start form</label>
                    <input type="text" class="form-control form-control-sm wb-start-slot-label"
                           value="${escapeAttr(step.start_slot_label || "")}"
                           placeholder="e.g. Line manager">
                </div>
                <div class="col-12">
                    <div class="form-text">HR picks this person when the case is started. Same slot key = same person on multiple steps.</div>
                </div>`;
        } else if (mode === "role") {
            html += `
                <div class="col-md-6">
                    <label class="form-label small mb-1">Portal role</label>
                    <select class="form-select form-select-sm wb-assignee-role">
                        <option value="">— Choose role —</option>
                        ${roleChoices.map((r) =>
                            `<option value="${escapeAttr(r.id)}" ${step.assignee_role === r.id ? "selected" : ""}>${escapeAttr(r.label)}</option>`
                        ).join("")}
                    </select>
                </div>`;
        } else if (mode === "line_manager" || mode === "pathway_lead") {
            html += `
                <div class="col-12">
                    <div class="form-text">Uses the matching field on the staff profile (also offered on the start form).</div>
                </div>`;
        }
        html += `</div>`;
        return html;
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
            assignee_role: "",
            start_slot: "",
            start_slot_label: "",
            wait_months_key: "",
            wait_months: null,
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
            show_prior: type === "review" ? "all" : "off",
            show_prior_step_ids: [],
            show_prior_answers: true,
            show_prior_decisions: true,
            _idTouched: false,
        };
        if (type === "wait") {
            step.wait_amount = 1;
            step.wait_unit = "days";
            step.wait_from = "previous_step";
            step.wait_months = null;
            step.wait_months_key = "";
            step.label = "Wait 1 day";
            step.id = uniqueId("wait_1_day");
        }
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
            if (s.assignee_mode === "role" && s.assignee_role) {
                out.assignee_role = s.assignee_role;
            }
            if (s.assignee_mode === "choose_at_start") {
                out.start_slot = (s.start_slot || "").trim() || slugify(s.label || s.id || "person");
                out.start_slot_label = (s.start_slot_label || "").trim() || s.label || out.start_slot;
            }
            if (s.type === "wait") {
                out.wait_amount = s.wait_amount != null ? parseInt(s.wait_amount, 10) : 0;
                out.wait_unit = s.wait_unit || "days";
                out.wait_from = s.wait_from || "previous_step";
            } else {
                if (s.wait_months_key) out.wait_months_key = s.wait_months_key;
                if (s.wait_amount != null) out.wait_amount = s.wait_amount;
                if (s.wait_unit) out.wait_unit = s.wait_unit;
                if (s.wait_from) out.wait_from = s.wait_from;
            }
            const priorMeta = stepTypes[s.type] || {};
            if (priorMeta.has_prior || s.type === "form" || s.type === "review") {
                out.show_prior = s.show_prior || (s.type === "review" ? "all" : "off");
                out.show_prior_answers = s.show_prior_answers !== false;
                out.show_prior_decisions = s.show_prior_decisions !== false;
                out.show_prior_step_ids = out.show_prior === "selected"
                    ? (s.show_prior_step_ids || [])
                    : [];
            }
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
                delete out.assignee_role;
                delete out.start_slot;
                delete out.start_slot_label;
            }
            if (stepTypes[s.type]?.has_actions) {
                const emails = {};
                (s.actions || []).forEach((action) => {
                    if (!decisionEmailActions.includes(action)) return;
                    const tpl = (s.action_emails || {})[action];
                    if (!tpl) return;
                    emails[action] = {
                        enabled: tpl.enabled !== false,
                        to_mode: tpl.to_mode || "requester",
                        to_user_id: tpl.to_user_id || null,
                        cc_user_id: tpl.cc_user_id || null,
                        subject: tpl.subject || "",
                        body: tpl.body || "",
                        importance: tpl.importance || "normal",
                        request_read_receipt: !!tpl.request_read_receipt,
                    };
                });
                if (Object.keys(emails).length) out.action_emails = emails;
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
                html += `<div class="small mt-1"><i class="bi bi-person me-1"></i>${escapeAttr(assigneeSummary(step))}</div>`;
            } else if (step.type === "wait" || meta.has_wait) {
                html += `<div class="small mt-1"><i class="bi bi-hourglass-split me-1"></i>${escapeAttr(waitSummary(step))}</div>`;
            }
            if ((meta.has_prior || step.type === "form" || step.type === "review") && step.show_prior && step.show_prior !== "off") {
                html += `<div class="small mt-1"><i class="bi bi-journal-text me-1"></i>${escapeAttr(priorSummary(step))}</div>`;
            }
            if ((step.actions || []).length) {
                html += `<div class="small text-muted mt-1">Actions: ${(step.actions || []).join(", ")}</div>`;
            }
            html += `</div>`;
        });
        html += `</div>`;
        preview.innerHTML = html;
    }

    function priorSummary(step) {
        const mode = step.show_prior || "off";
        if (mode === "off") return "";
        if (mode === "all") return "Shows all earlier forms & reviews";
        const n = (step.show_prior_step_ids || []).length;
        return n ? `Shows ${n} selected earlier step${n === 1 ? "" : "s"}` : "Selected earlier steps";
    }

    function priorFieldsHtml(step, index) {
        const mode = step.show_prior || (step.type === "review" ? "all" : "off");
        const earlier = steps.slice(0, index).filter((s) => s.type === "form" || s.type === "review");
        const selected = new Set(step.show_prior_step_ids || []);
        let stepChecks = "";
        if (!earlier.length) {
            stepChecks = `<div class="form-text">No earlier form/review steps yet — add some above this step.</div>`;
        } else {
            stepChecks = earlier.map((s) => `
                <div class="form-check">
                    <input type="checkbox" class="form-check-input wb-prior-step" data-id="${escapeAttr(s.id)}"
                           ${selected.has(s.id) ? "checked" : ""}>
                    <label class="form-check-label small">${escapeAttr(s.label || s.id)}</label>
                </div>`).join("");
        }
        return `
            <div class="border rounded p-3 mb-2 bg-light">
                <div class="fw-semibold small mb-2"><i class="bi bi-journal-text me-1"></i>Earlier answers</div>
                <div class="mb-2">
                    <label class="form-label small mb-1">Show on this step</label>
                    <select class="form-select form-select-sm wb-show-prior">
                        ${selectOptions(showPriorModes, mode)}
                    </select>
                </div>
                <div class="wb-prior-selected mb-2" style="${mode === "selected" ? "" : "display:none"}">
                    <label class="form-label small mb-1">Which earlier steps</label>
                    ${stepChecks}
                </div>
                <div class="wb-prior-include" style="${mode === "off" ? "display:none" : ""}">
                    <div class="form-check">
                        <input type="checkbox" class="form-check-input wb-prior-answers" ${step.show_prior_answers !== false ? "checked" : ""}>
                        <label class="form-check-label small">Form answers</label>
                    </div>
                    <div class="form-check">
                        <input type="checkbox" class="form-check-input wb-prior-decisions" ${step.show_prior_decisions !== false ? "checked" : ""}>
                        <label class="form-check-label small">Review decisions &amp; notes</label>
                    </div>
                </div>
            </div>`;
    }

    function waitSummary(step) {
        let amount = step.wait_amount;
        let unit = step.wait_unit || "";
        let fromWhen = step.wait_from || "";
        if (amount == null && step.wait_months != null) {
            amount = step.wait_months;
            unit = unit || "months";
            fromWhen = fromWhen || "case_start";
        }
        if (step.wait_months_key && amount == null) {
            return "Legacy probation track wait — re-save to convert";
        }
        const unitLabel = (waitUnits.find((u) => u[0] === unit) || [unit, unit])[1] || unit || "days";
        const fromLabel = (waitFromModes.find((f) => f[0] === fromWhen) || [fromWhen, fromWhen])[1]
            || "when previous step finished";
        const n = parseInt(amount, 10);
        if (!Number.isFinite(n)) return "Wait duration not set";
        const unitText = n === 1 && unitLabel.endsWith("s") ? unitLabel.slice(0, -1) : unitLabel.toLowerCase();
        return `Wait ${n} ${unitText} · ${fromLabel.toLowerCase()}`;
    }

    function waitFieldsHtml(step) {
        let amount = step.wait_amount;
        let unit = step.wait_unit || "days";
        let fromWhen = step.wait_from || "previous_step";
        if (amount == null && step.wait_months != null) {
            amount = step.wait_months;
            unit = "months";
            fromWhen = "case_start";
        }
        if (amount == null) amount = 1;
        return `
            <div class="border rounded p-3 mb-2 bg-light">
                <div class="fw-semibold small mb-2"><i class="bi bi-hourglass-split me-1"></i>When is this due?</div>
                <div class="row g-2 mb-2">
                    <div class="col-md-4">
                        <label class="form-label small mb-1">Wait</label>
                        <input type="number" min="0" step="1" class="form-control form-control-sm wb-wait-amount"
                               value="${escapeAttr(amount)}">
                    </div>
                    <div class="col-md-4">
                        <label class="form-label small mb-1">Unit</label>
                        <select class="form-select form-select-sm wb-wait-unit">
                            ${selectOptions(waitUnits, unit)}
                        </select>
                    </div>
                    <div class="col-md-4">
                        <label class="form-label small mb-1">Counted from</label>
                        <select class="form-select form-select-sm wb-wait-from">
                            ${selectOptions(waitFromModes, fromWhen)}
                        </select>
                    </div>
                </div>
                <div class="form-text mb-0">
                    Steps still run in order. “From case start” keeps a fixed calendar date
                    (e.g. probation at 6 months). “From previous step” slides if earlier steps run late.
                </div>
            </div>`;
    }

    function placeholderOptionsHtml() {
        return emailPlaceholders
            .map(
                ([key, label]) =>
                    `<option value="{{${key}}}">${escapeAttr(label)}</option>`
            )
            .join("");
    }

    function bodyFieldHtml(textareaClass, value, rows) {
        return `
            <div class="mb-2 wb-ph-wrap">
                <div class="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-1">
                    <label class="form-label small mb-0">Body</label>
                    <select class="form-select form-select-sm wb-ph-insert" style="width: auto; max-width: 18rem;"
                            aria-label="Insert placeholder into body">
                        <option value="">Insert placeholder…</option>
                        ${placeholderOptionsHtml()}
                    </select>
                </div>
                <textarea class="form-control form-control-sm ${textareaClass}" rows="${rows}">${escapeText(value || "")}</textarea>
                <div class="form-text">Place the cursor in the body, then choose a placeholder to insert.</div>
            </div>`;
    }

    function insertAtCaret(el, text) {
        if (!el) return;
        const stored = bodyCaret.get(el);
        const start =
            typeof el.selectionStart === "number"
                ? el.selectionStart
                : stored
                  ? stored.start
                  : (el.value || "").length;
        const end =
            typeof el.selectionEnd === "number"
                ? el.selectionEnd
                : stored
                  ? stored.end
                  : start;
        const useStored =
            document.activeElement !== el && stored && typeof stored.start === "number";
        const from = useStored ? stored.start : start;
        const to = useStored ? stored.end : end;
        const value = el.value || "";
        el.value = value.slice(0, from) + text + value.slice(to);
        const pos = from + text.length;
        el.focus();
        if (typeof el.setSelectionRange === "function") {
            el.setSelectionRange(pos, pos);
        }
        bodyCaret.set(el, { start: pos, end: pos });
        el.dispatchEvent(new Event("input", { bubbles: true }));
    }

    function bindPlaceholderInsert(root) {
        root.querySelectorAll(".wb-ph-wrap").forEach((wrap) => {
            const ta = wrap.querySelector("textarea");
            const sel = wrap.querySelector(".wb-ph-insert");
            if (!ta || !sel) return;
            const remember = () => {
                bodyCaret.set(ta, {
                    start: ta.selectionStart,
                    end: ta.selectionEnd,
                });
            };
            ta.addEventListener("keyup", remember);
            ta.addEventListener("click", remember);
            ta.addEventListener("select", remember);
            ta.addEventListener("blur", remember);
            sel.addEventListener("change", () => {
                const token = sel.value;
                if (!token) return;
                insertAtCaret(ta, token);
                sel.value = "";
            });
        });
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
                ${bodyFieldHtml("wb-email-body", step.email_body, 5)}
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

    function decisionEmailLabel(action) {
        for (const row of actions) {
            if (Array.isArray(row) && row[0] === action) return row[1];
        }
        return action.replace(/_/g, " ");
    }

    function decisionEmailsHtml(step) {
        ensureDecisionEmails(step);
        const chosen = (step.actions || []).filter((a) => decisionEmailActions.includes(a));
        if (!chosen.length) return "";

        let html = `<div class="border rounded p-3 mb-2">
            <div class="fw-semibold small mb-2"><i class="bi bi-envelope me-1"></i>Emails when a decision is made</div>`;
        chosen.forEach((action) => {
            const tpl = step.action_emails[action] || defaultDecisionEmail(action);
            const enabled = tpl.enabled !== false;
            html += `
            <div class="border rounded p-2 mb-2 bg-light wb-decision-email" data-action="${escapeAttr(action)}">
                <div class="form-check mb-2">
                    <input type="checkbox" class="form-check-input wb-dec-enabled" ${enabled ? "checked" : ""}>
                    <label class="form-check-label small fw-semibold">Email on “${escapeAttr(decisionEmailLabel(action))}”</label>
                </div>
                <div class="wb-dec-fields" style="${enabled ? "" : "display:none"}">
                    <div class="row g-2 mb-2">
                        <div class="col-md-6">
                            <label class="form-label small mb-1">Send to</label>
                            <select class="form-select form-select-sm wb-dec-to-mode">
                                ${selectOptions(emailToModes, tpl.to_mode || "requester")}
                            </select>
                        </div>
                        <div class="col-md-6 wb-dec-user-wrap" style="${(tpl.to_mode || "requester") === "requester" ? "display:none" : ""}">
                            <label class="form-label small mb-1">Recipient</label>
                            <select class="form-select form-select-sm wb-dec-to-user">
                                ${staffOptions(tpl.to_user_id, "— Choose person —")}
                            </select>
                        </div>
                    </div>
                    <div class="mb-2">
                        <label class="form-label small mb-1">CC (optional)</label>
                        <select class="form-select form-select-sm wb-dec-cc">
                            ${staffOptions(tpl.cc_user_id, "— None —")}
                        </select>
                    </div>
                    <div class="mb-2">
                        <label class="form-label small mb-1">Subject</label>
                        <input type="text" class="form-control form-control-sm wb-dec-subject" value="${escapeAttr(tpl.subject || "")}">
                    </div>
                    ${bodyFieldHtml("wb-dec-body", tpl.body || "", 6)}
                    <div class="row g-2">
                        <div class="col-md-6">
                            <label class="form-label small mb-1">Importance</label>
                            <select class="form-select form-select-sm wb-dec-importance">
                                ${selectOptions(emailImportance, tpl.importance || "normal")}
                            </select>
                        </div>
                        <div class="col-md-6">
                            <div class="form-check mt-4">
                                <input type="checkbox" class="form-check-input wb-dec-receipt" ${tpl.request_read_receipt ? "checked" : ""}>
                                <label class="form-check-label small">Request a read receipt</label>
                            </div>
                        </div>
                    </div>
                </div>
            </div>`;
        });
        html += `</div>`;
        return html;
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
                            ${meta.has_assignee ? assigneeFieldsHtml(step) : ""}
                            ${meta.has_wait || step.type === "wait" ? waitFieldsHtml(step) : ""}
                            ${meta.has_prior || step.type === "form" || step.type === "review" ? priorFieldsHtml(step, index) : ""}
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
                            </div>
                            ${decisionEmailsHtml(step)}` : ""}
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
                    if (step.assignee_mode === "choose_at_start" && !step.start_slot) {
                        step.start_slot = slugify(step.label || step.id || "person");
                        step.start_slot_label = step.label || "";
                    }
                    render();
                });
            }
            const waitAmount = card.querySelector(".wb-wait-amount");
            if (waitAmount) {
                waitAmount.addEventListener("input", (e) => {
                    const raw = e.target.value;
                    step.wait_amount = raw === "" ? null : parseInt(raw, 10);
                    step.wait_months = null;
                    step.wait_months_key = "";
                    refresh();
                });
            }
            const waitUnit = card.querySelector(".wb-wait-unit");
            if (waitUnit) {
                waitUnit.addEventListener("change", (e) => {
                    step.wait_unit = e.target.value;
                    step.wait_months_key = "";
                    refresh();
                });
            }
            const waitFrom = card.querySelector(".wb-wait-from");
            if (waitFrom) {
                waitFrom.addEventListener("change", (e) => {
                    step.wait_from = e.target.value;
                    refresh();
                });
            }
            const showPrior = card.querySelector(".wb-show-prior");
            if (showPrior) {
                showPrior.addEventListener("change", (e) => {
                    step.show_prior = e.target.value;
                    render();
                });
            }
            card.querySelectorAll(".wb-prior-step").forEach((el) => {
                el.addEventListener("change", () => {
                    step.show_prior_step_ids = Array.from(
                        card.querySelectorAll(".wb-prior-step:checked")
                    ).map((c) => c.getAttribute("data-id"));
                    refresh();
                });
            });
            const priorAnswers = card.querySelector(".wb-prior-answers");
            if (priorAnswers) {
                priorAnswers.addEventListener("change", (e) => {
                    step.show_prior_answers = e.target.checked;
                    refresh();
                });
            }
            const priorDecisions = card.querySelector(".wb-prior-decisions");
            if (priorDecisions) {
                priorDecisions.addEventListener("change", (e) => {
                    step.show_prior_decisions = e.target.checked;
                    refresh();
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
            const startSlot = card.querySelector(".wb-start-slot");
            if (startSlot) {
                startSlot.addEventListener("input", (e) => {
                    step.start_slot = e.target.value;
                    refresh();
                });
            }
            const startSlotLabel = card.querySelector(".wb-start-slot-label");
            if (startSlotLabel) {
                startSlotLabel.addEventListener("input", (e) => {
                    step.start_slot_label = e.target.value;
                    refresh();
                });
            }
            const assigneeRole = card.querySelector(".wb-assignee-role");
            if (assigneeRole) {
                assigneeRole.addEventListener("change", (e) => {
                    step.assignee_role = e.target.value;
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
                    ensureDecisionEmails(step);
                    render();
                });
            });
            card.querySelectorAll(".wb-decision-email").forEach((panel) => {
                const action = panel.getAttribute("data-action");
                if (!action) return;
                if (!step.action_emails[action]) {
                    step.action_emails[action] = defaultDecisionEmail(action);
                }
                const tpl = step.action_emails[action];
                const enabled = panel.querySelector(".wb-dec-enabled");
                const fields = panel.querySelector(".wb-dec-fields");
                if (enabled) {
                    enabled.addEventListener("change", () => {
                        tpl.enabled = enabled.checked;
                        if (fields) fields.style.display = enabled.checked ? "" : "none";
                        syncHidden();
                    });
                }
                const toMode = panel.querySelector(".wb-dec-to-mode");
                if (toMode) {
                    toMode.addEventListener("change", () => {
                        tpl.to_mode = toMode.value;
                        render();
                    });
                }
                const toUser = panel.querySelector(".wb-dec-to-user");
                if (toUser) {
                    toUser.addEventListener("change", () => {
                        tpl.to_user_id = toUser.value ? parseInt(toUser.value, 10) : null;
                        syncHidden();
                    });
                }
                const cc = panel.querySelector(".wb-dec-cc");
                if (cc) {
                    cc.addEventListener("change", () => {
                        tpl.cc_user_id = cc.value ? parseInt(cc.value, 10) : null;
                        syncHidden();
                    });
                }
                const subject = panel.querySelector(".wb-dec-subject");
                if (subject) {
                    subject.addEventListener("input", () => {
                        tpl.subject = subject.value;
                        syncHidden();
                    });
                }
                const body = panel.querySelector(".wb-dec-body");
                if (body) {
                    body.addEventListener("input", () => {
                        tpl.body = body.value;
                        syncHidden();
                    });
                }
                const importance = panel.querySelector(".wb-dec-importance");
                if (importance) {
                    importance.addEventListener("change", () => {
                        tpl.importance = importance.value;
                        syncHidden();
                    });
                }
                const receipt = panel.querySelector(".wb-dec-receipt");
                if (receipt) {
                    receipt.addEventListener("change", () => {
                        tpl.request_read_receipt = receipt.checked;
                        syncHidden();
                    });
                }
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

            bindPlaceholderInsert(card);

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
