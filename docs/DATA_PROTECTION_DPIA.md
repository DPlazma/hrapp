# HR Portal — Data protection briefing & draft DPIA

**Status:** Draft for DPO / Data Protection Officer review — not a signed DPIA  
**System:** West Gate School HR Portal (`hrapp.westgate.leicester.sch.uk`)  
**Controller:** West Gate School (as employer / data controller)  
**Last updated:** 17 Nov 2026  
**Prepared by:** Technical / HR portal owner (for DPO completion)

Use this document to:

1. Screen whether a full DPIA is required (recommended: **yes**).
2. Complete the school’s formal DPIA template with accurate system facts.
3. Update the Record of Processing Activities (RoPA) and staff privacy notice.

Store the **signed** DPIA in the school’s usual DPO / compliance location (e.g. GDPR SharePoint / DPO register). Keep this file in the app repo as the living technical annex; update it when features change.

---

## 1. Screening — is a DPIA required?

| Screening question (ICO-style) | Applies here? | Notes |
|---|---|---|
| Special category data (e.g. health)? | **Yes** | Sickness absences, sickness categories, RTW forms, absence evidence |
| Large scale (workforce-wide)? | **Likely yes** | All staff who use the portal; Arbor poll covers school staff absences |
| Systematic evaluation / significant decisions about people? | **Partly** | Absence approval, RTW follow-up, probation workflows — human decisions, not fully automated |
| Innovative tech / AI making decisions? | No | No AI decisioning in current build |
| Invisible processing (data from elsewhere without staff knowing)? | **Partly** | Sickness pulled from Arbor; staff are told to phone the office and that RTW comes from Arbor |

**Screening conclusion (technical view):** Complete a **full DPIA** and seek DPO advice before relying on this as BAU HR processing. Even if the DPO classifies residual risk as manageable, the DPIA is the right accountability record for a staff health / HR workflow system.

---

## 2. Description of processing

### 2.1 What the system is

A school-hosted web application for:

- Planned absence / time-off requests and approvals  
- Return-to-work (RTW) forms after sickness ends in Arbor  
- Policy library, acknowledgement, and reminders  
- Probation / configurable workflow cases  
- Staff directory views and sickness reporting for authorised roles  
- Email notifications for workflow steps  

It integrates with **Arbor MIS** (read absences / staff; write approved planned absences) and **Microsoft Entra ID** (SSO sign-in).

### 2.2 Whose data

| Data subject | Typical data |
|---|---|
| Employees / workers | Name, work email, Arbor staff ID, Entra identity, line manager / pathway lead links |
| Same — health / absence | Sickness dates, Arbor absence & sickness categories, RTW answers, evidence files, reviewer comments |
| Same — employment process | Planned leave type/reason, cover flags, approval comments, probation case steps |
| Reviewers / admins | Names on workflow steps, audit of who approved / dismissed / reminded |

Pupils are **not** the primary subjects of this system (staff HR focus). Pupil data should not be stored here except if accidentally included in free-text or uploads — DPIA should treat that as a risk to control.

### 2.3 Data sources and flows

```
Staff → Microsoft Entra SSO → HR Portal
Staff / HR → forms, uploads, decisions → HR Portal database + media volume
Arbor MIS ←→ HR Portal (GraphQL read absences/staff; REST write planned absences)
HR Portal → email (configured SMTP / school mail) → staff & reviewers
Backups → local snapshot store (DB + media); optional off-site rsync
```

### 2.4 Purposes

| Purpose | Examples |
|---|---|
| Manage planned leave | Request, evidence, BM/Head approval, write to Arbor |
| Manage return after sickness | Detect ended sickness in Arbor; RTW form; PA/HR/BM follow-up |
| Policy compliance | Assign, read, acknowledge policies |
| Probation / HR cases | Timed workflow steps, HR inbox suggestions from contracts |
| Operational reporting | Authorised sickness aggregates / staff reports |
| System administration | Access switches, workflow assignment, Arbor settings |

### 2.5 Lawful basis (draft — DPO to confirm)

These are **suggested** bases for discussion, not legal advice.

| Processing | Art. 6 (draft) | Art. 9 special category (draft) |
|---|---|---|
| Core employment HR workflows | Contract and/or legitimate interests / legal obligation (employment) | Employment / social protection (Schedule 1) and/or assessment of working capacity / occupational health–related condition where health data is necessary |
| Sickness & RTW | As above | Health data — needs explicit Art. 9 condition + Appropriate Policy Document if using Schedule 1 |
| SSO identity | Legitimate interests / contract | N/A (unless special category appears in profile fields — avoid) |
| Policy acknowledgements | Legitimate interests / legal obligation (safeguarding / policy compliance) | Only if content captures special category — minimise |

**DPO to:** pick exact Art. 6 + Art. 9 + Schedule 1 wording; confirm whether an **Appropriate Policy Document (APD)** is required; record that in the formal DPIA.

### 2.6 Recipients / processors (roles)

| Party | Role (typical) | What they see |
|---|---|---|
| West Gate School | **Controller** | All portal purposes |
| Hosting server / IT (on-prem assessapp host) | Processor or internal IT under controller | Infrastructure, backups, logs |
| Microsoft (Entra ID / mail if used) | Processor / identity provider | Authentication; email delivery if O365 SMTP |
| Arbor Education | Separate controller/processor per Arbor agreement — portal **reads/writes** absence/staff APIs | Staff absences, categories, approved leave write-back |
| Named workflow reviewers | Internal recipients under controller | Only what access model allows |

Confirm each relationship against existing contracts / DPAs.

---

## 3. Necessity, proportionality & minimisation

**Already built into the product (mitigations to cite in DPIA):**

- Feature switches: Absence / RTW / Probation / Staff / Author — portal admin ≠ full HR access  
- Workflow: act on requests only if **named on the step** (or matching workflow role); Absence switch is **view-only** for others’ requests  
- RTW opened for ended sickness from **academic year start (22 Aug 2026)** only — not indefinite historic backfill  
- Chase list hides dismissed / completed RTWs  
- Sickness call-in stays via office phone; portal does not invent sickness records  
- Uploads limited to absence evidence / policy assets (authenticated download)  

**Still for school policy / DPO:**

- Document retention periods per record type (align with school HR retention schedule)  
- Clarify who may see sickness **category/detail** vs cover/dates only  
- Staff privacy notice section for this portal  
- Process for SARs including portal DB + media + relevant emails  

---

## 4. Risks and mitigations (draft)

| Risk | Likelihood / impact (draft) | Mitigations |
|---|---|---|
| Unauthorised staff see health/absence detail | Med / High | Role switches; named assignees; review access lists; SSO; no shared passwords |
| Over-retention of sickness/RTW/evidence | Med / High | Academic-year RTW policy; dismiss completed items; agree deletion schedule; backup retention (currently ~30 days local) |
| Evidence files contain excess sensitive data | Med / High | Guidance to upload only what’s needed; restrict who can open requests |
| Arbor sync error creates wrong absence | Low / Med | Human approval before write-back; category mapping; sync error status |
| Backup / media volume exposure | Low / High | Restrict filesystem permissions; trusted backup targets only; no secrets in backup zips |
| Email misdirection | Med / Med | Send to resolved work emails; importance flags; avoid putting full medical narrative in subject lines |
| SAR incomplete | Med / Med | Document where data lives (Postgres, media, Arbor, mailbox) |

Residual risk after mitigations: **to be scored by DPO**. If high risk cannot be reduced, ICO prior consultation may be required (unlikely if access + retention are controlled).

---

## 5. Retention (to complete with HR / DPO)

| Record type | Proposed approach | Owner to confirm |
|---|---|---|
| Planned absence requests + evidence | Keep for current employment + period required by HR schedule; then delete/anonymise | HR + DPO |
| RTW records | Keep while meaningful for absence management; dismiss from chase list when not required; hard-delete per schedule | HR + DPO |
| Arbor absence snapshots | Needed for 12-month sickness stats; longer only if RoPA says so | HR + DPO |
| Policy acknowledgements | Retention aligned with policy/version compliance needs | HR + DPO |
| Backups | Local ~30 days (`BACKUP_RETENTION_DAYS`); off-site if configured | IT |
| Audit / email logs | As short as operationally needed | IT + DPO |

---

## 6. Individual rights

| Right | How the school will meet it (draft) |
|---|---|
| Informed | Staff privacy notice + this portal description |
| Access (SAR) | Export/list from portal admin/IT + Arbor + mail as needed |
| Rectification | Correct in portal / Arbor as source of truth |
| Erasure | Where applicable; employment exemptions may apply — DPO |
| Restriction / objection | DPO case-by-case |
| Automated decision-making | None significant without human involvement in current design |

---

## 7. Consultation

| Who | When |
|---|---|
| DPO | Before treating portal as sole BAU path for RTW/absence; on major feature changes (e.g. personnel file vault) |
| HR / Head | Purposes, retention, who may see health detail |
| IT | Hosting, backups, Entra, mail |
| Staff / unions (if required) | If DPO advises consultation on health-data processing |

---

## 8. Sign-off checklist (for formal DPIA pack)

- [ ] DPO reviewed this annex and completed school DPIA template  
- [ ] Art. 6 + Art. 9 (+ Schedule 1 / APD if needed) recorded  
- [ ] RoPA updated  
- [ ] Staff privacy notice updated and published  
- [ ] Processor / Arbor / Microsoft arrangements checked  
- [ ] Retention schedule agreed and operational owners named  
- [ ] Access model (Users & access + workflow names) reviewed termly  
- [ ] DPIA review date set (e.g. annually of next major release or annually)

**DPO name:** _________________  
**Date:** _________________  
**Decision:** Proceed / Proceed with conditions / Do not proceed  
**Conditions / review date:** _________________

---

## 9. Where this lives

| Copy | Location |
|---|---|
| Technical annex (this file) | App repo: `docs/DATA_PROTECTION_DPIA.md` |
| Signed DPIA + RoPA + privacy notice | School DPO / GDPR compliance store (authoritative) |
| Related ops | `docs/BACKUP_RESTORE.md` (backup contents include personal data) |

When features change (especially staff document vaults, new health fields, or wider access), update this annex and re-open the DPIA with the DPO.
