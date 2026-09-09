# HRapp — follow-ups / TODOs

Living list of work to come back to. Update as items are done or priorities change.

Last updated: 3 Sep 2026

---

## High value / next up

- [ ] **Arbor evidence attachments on write-back**  
  Push portal evidence files onto the Staff Absence in Arbor when Head approves.  
  **Blocked today:** partner app has no write access to `Content` / file uploads (`403` / “no access to file uploads”).  
  **Next step:** ask Arbor (or Partner Apps admin) to grant Content + file upload on the HRapp API user, then implement upload-after-create (Content/File + link to absence).  
  Until then, evidence remains in the HR Portal only.

- [x] **Email notifications**  
  SMTP from Settings → Email; transactional emails on submit, forward, evidence, decline, approve, RTW escalate. Workflow **notify** steps between steps also run. Test button on email settings page.

- [x] **Smarter “next step” labels on review actions**  
  Forward / Escalate / Approve buttons use the **next workflow step’s label** from the builder.

---

## Workflow builder ↔ runtime

- [x] Review **actions** and **capture** fields driven by workflow builder (BM / Head / RTW).  
- [x] Unified **My tasks** inbox (all steps the user can act on).  
- [ ] Drive more of the runtime from the builder (step order, notify steps, RTW BM follow-up step, status transitions not hard-coded to BM→Head).  
- [ ] Optional: add **request evidence** defaults / docs in the builder so admins know it controls the evidence panel.

---

## Arbor

- [x] Planned absence create (REST) with correct datetime format and without `staffContract`.  
- [x] Category mapping UI (portal type → Arbor category).  
- [ ] **Retry / dry-run** Arbor write test from Settings (safe probe without approving a real request).  
- [ ] Clean up any leftover diagnostic absences in Arbor if still present (e.g. short test rows from API probing).  
- [ ] Confirm partner-app permission checklist documented (see [`ARBOR_PERMISSIONS.md`](ARBOR_PERMISSIONS.md)).

---

## Product polish

- [ ] Notify staff (in-app banner exists for evidence; email now sent on evidence request / decision).  
- [ ] Dashboard / My requests: clearer badges for cancelled, declined, sync failed, synced (+ Arbor ID link if useful).  
- [ ] Ensure cancelled / declined requests stay out of reviewer queues (mostly done; re-check edge cases).  
- [ ] RTW path: staff form → PA/HR review → BM meeting step fully exercised end-to-end.

---

## Access / ops

- [ ] Promote day-to-day admin users as needed (Users & access); keep bootstrap admin password rotated.  
- [ ] Document Cloudflare tunnel + deploy cheat sheet (rsync, migrate, `docker compose … restart web`) for handoff.

---

## Done recently (reference)

- Planned absence request with datetime + attachments (portal).  
- BM decline; cancel own request before Arbor write.  
- Workflow builder actions/capture honouring on review screens.  
- My tasks unified inbox.  
- Arbor write-back working for approved absences.
