# Arbor API permissions — HRapp

Reference for the **West Gate School** HR Portal partner app and what it needs from Arbor MIS.

Last updated: 3 Sep 2026

Related: [`TODOS.md`](TODOS.md) (follow-up work, including evidence attachments).

---

## Connection

| Item | Value |
|------|--------|
| School MIS base URL | `https://west-gate.uk.arbor.sc` |
| GraphQL endpoint | `{base}/graphql/query` |
| REST API | `{base}/rest-v2/...` |
| Auth | HTTP Basic — partner **app username** + **API key** (from Arbor developer portal) |
| Configured in HRapp | Settings → Arbor |
| Approval | Arbor MIS → **System → Partner Apps (API Users) → Approved Apps** |

If the app is not approved or credentials are wrong, you typically see **401 Unauthorized** on connection test.

---

## What HRapp uses Arbor for

| Feature | Direction | Purpose |
|---------|-----------|---------|
| Staff import | Read (GraphQL) | Link portal users to Arbor staff (`Stf_<id>` via Entra `employeeId`) |
| Staff absence categories | Read (GraphQL + REST) | Map portal absence types → Arbor categories |
| Staff contracts | Read (GraphQL) | Lookup only (not sent on create — Arbor rejects `staffContract` on create) |
| Staff absences (sickness poll) | Read (GraphQL) | Detect ended sickness → trigger return-to-work workflow |
| Staff absences (planned leave) | **Write** (REST POST) | Create absence when Head approves a time-off request |
| Evidence files on absences | **Write** (planned) | Upload portal attachments to the Arbor absence — **not permitted yet** |

---

## Permission checklist

Status as of Sep 2026 after live testing against West Gate.

### Granted / working

| Entity / endpoint | Access | Used by HRapp | Notes |
|-------------------|--------|---------------|--------|
| **Staff** | GraphQL read | Test connection, staff import | `id`, `displayName`, `person` names, `primaryEmailAddress` / `emailAddresses`, active/leaver flags |
| **StaffAbsenceCategory** | GraphQL read | Category mapping UI | `id`, `displayName` |
| **staff-absence-categories** | REST read | Category hrefs for write-back | e.g. `/rest-v2/staff-absence-categories/PAID_HOLIDAY` |
| **StaffContract** | GraphQL read | Contract lookup (optional) | Used in code but **not** included in absence create payload |
| **StaffAbsence** | GraphQL read | Sickness poll (`poll_arbor_absences`) | `startDatetime`, `endDatetime`, category, staff |
| **staff-absences** | REST **create** | Planned absence write-back | `POST /rest-v2/staff-absences` — verified working |

**Create payload notes (important for support):**

- Datetime format must be `YYYY-MM-DD HH:MM:SS` (school local time), not ISO `T` / offset.
- Do **not** send `staffContract` on create — Arbor returns **422** (“Unknown properties … staffContract”).
- Category must use REST **href** (often code-based, e.g. `PAID_HOLIDAY`), not numeric id alone.

### Not granted / blocked

| Entity / endpoint | Access needed | Error observed | HRapp impact |
|-------------------|---------------|----------------|--------------|
| **Content** | Read + write | `403` — “You do not have access to `Content` entity” / “no write access to `content` entity” | Cannot attach evidence files to absences |
| **File** | Read + write / upload | `403` / `401` — “You do not have access to `File` entity” / “You do not have access to file uploads” | Same — file upload path blocked |
| **ContentTag** | Write (likely) | `422` when probed (payload shape TBC) | May be needed to link uploaded content to `StaffAbsence` |
| **StaffAbsence** | REST delete | `403` — “no access to delete action on `staffabsence` entity” | Cannot remove test absences via API (delete in MIS UI) |

### Not used yet / optional future

| Entity | Possible use |
|--------|----------------|
| **StaffAbsence** | REST update (edit narrative, dates after create) |
| **SicknessCategory** | If writing sickness absences from portal (currently sickness is office/Arbor-only) |
| **Person** / nested email fields | Prefer **Staff.primaryEmailAddress** / **Staff.emailAddresses** (working). Nested `Person.emailAddresses` is not on the schema. |

---

## GraphQL fields in use

```
Staff {
  id displayName isActiveInSchool leavingDate
  primaryEmailAddress { emailAddress }
  emailAddresses { emailAddress emailAddressType }
  person { legalFirstName legalLastName preferredFirstName preferredLastName }
}

StaffAbsence(startDatetime_after: $since) { id startDatetime endDatetime narrative staff { id displayName } staffAbsenceCategory { id displayName } sicknessCategory { id displayName } }

StaffAbsenceCategory { id displayName }

StaffContract { id startDate endDate staff { id } }
```

---

## REST endpoints in use

| Method | Path | Status |
|--------|------|--------|
| GET | `/rest-v2/staff-absence-categories` | OK |
| POST | `/rest-v2/staff-absences` | OK (create) |
| DELETE | `/rest-v2/staff-absences/{id}` | Denied |
| GET/POST | `/rest-v2/contents` | Denied |
| GET/POST | `/rest-v2/files` | Denied (upload) |

---

## Requesting more permissions

When emailing Arbor support or updating the partner app in the developer portal, you can use wording like:

> Please grant our HR Portal partner application (**[app name / username]**) the following permissions on **West Gate School**:
>
> 1. **StaffAbsence** — REST create (already working — please retain).
> 2. **StaffAbsenceCategory** — read (already working — please retain).
> 3. **Staff** — GraphQL read (already working — please retain).
> 4. **Content** — read and write, including ability to attach files to **StaffAbsence** records.
> 5. **File** — upload / create (multipart or base64 as per Arbor API).
> 6. **ContentTag** (if required by Arbor to associate uploaded files with a Staff Absence).
>
> Use case: when staff submit planned absence evidence in our HR portal, we create the absence via API on approval and need to upload supporting documents (PDF/images) to the same absence record in Arbor.

After permissions change, re-test from Settings → Arbor → **Test connection**, then approve a request with an attachment and check Arbor MIS.

---

## Troubleshooting

| Symptom | Likely cause |
|---------|----------------|
| 401 on test connection | Wrong username/key, or app not in **Approved Apps** |
| 400 GraphQL “You do not have access to …” | Field/entity not permitted for this partner app |
| 422 on staff-absences create with `staffContract` | Remove contract from payload (HRapp already does) |
| 422 on staff-absences create with `startDatetime` | Wrong datetime format — use `YYYY-MM-DD HH:MM:SS` local |
| 422 “Unknown properties” | Extra fields Arbor does not accept on that entity |
| Write succeeds but no category | Check Settings → Arbor → **Absence category mapping** |

Probe scripts (for admins/dev): `scripts/probe_arbor_attachments.py`, `scripts/probe_arbor_attachments2.py` — run via `manage.py shell` on the server only; may create test data.

---

## Change log

| Date | Change |
|------|--------|
| Sep 2026 | Initial list; staff-absence create confirmed working; Content/File upload blocked |
| Sep 2026 | Documented datetime format and `staffContract` rejection |
