"""Arbor MIS API client — GraphQL reads, REST writes."""

import logging
from datetime import datetime, timedelta

import requests
from requests.auth import HTTPBasicAuth

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30


class ArborAPIError(Exception):
    pass


class ArborClient:
    def __init__(self, base_url, app_username, api_key):
        base = base_url.rstrip("/")
        self.rest_url = f"{base}/rest-v2"
        self.graphql_url = f"{base}/graphql/query"
        self.auth = HTTPBasicAuth(app_username, api_key)
        self.session = requests.Session()
        self.session.auth = self.auth
        self.session.headers.update({"Accept": "application/json"})

    def graphql(self, query, variables=None):
        import time

        payload = {"query": query}
        if variables:
            payload["variables"] = variables

        for attempt in range(3):
            resp = self.session.post(
                self.graphql_url,
                json=payload,
                timeout=DEFAULT_TIMEOUT,
            )
            if resp.status_code == 429:
                wait = 10 * (attempt + 1)
                logger.info("GraphQL 429, waiting %ds…", wait)
                time.sleep(wait)
                continue
            if not resp.ok:
                detail = resp.text[:500]
                raise ArborAPIError(
                    f"GraphQL request failed ({resp.status_code}): {detail}"
                )
            body = resp.json()
            if "errors" in body:
                raise ArborAPIError(f"GraphQL errors: {body['errors']}")
            return body.get("data", {})

        resp.raise_for_status()
        return {}

    def rest_get(self, path, params=None):
        url = f"{self.rest_url}/{path.lstrip('/')}"
        resp = self.session.get(url, params=params, timeout=DEFAULT_TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    def rest_post(self, path, data):
        url = f"{self.rest_url}/{path.lstrip('/')}"
        resp = self.session.post(url, json=data, timeout=DEFAULT_TIMEOUT)
        if not resp.ok:
            detail = resp.text[:1000]
            logger.error("Arbor REST POST %s failed (%s): %s", path, resp.status_code, detail)
            raise ArborAPIError(
                f"Arbor rejected the absence ({resp.status_code}): {detail}"
            )
        return resp.json()

    def test_connection(self):
        try:
            data = self.graphql("{ Staff { id displayName isActiveInSchool leavingDate } }")
            staff = data.get("Staff", [])
            active = [
                s for s in staff
                if s.get("isActiveInSchool") and not s.get("leavingDate")
            ]
            return True, (
                f"Connected — {len(active)} active staff members "
                f"({len(staff)} total including leavers)."
            )
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 401:
                return False, (
                    "Arbor rejected the credentials (401 Unauthorized). "
                    "Check the app username and API key from the developer portal, "
                    "and confirm the app is approved under Arbor MIS → "
                    "System → Partner Apps (API Users) → Approved Apps."
                )
            return False, str(exc)
        except Exception as exc:
            return False, str(exc)

    def fetch_staff(self, include_inactive=False):
        data = self.graphql("""
            { Staff {
                id displayName leavingDate isActiveInSchool
                primaryEmailAddress { emailAddress }
                emailAddresses { emailAddress emailAddressType }
                person {
                    legalFirstName legalLastName
                    preferredFirstName preferredLastName
                }
            } }
        """)
        staff = data.get("Staff", [])
        if include_inactive:
            return staff
        return [s for s in staff if _is_current_staff(s)]

    def fetch_staff_absences(self, since_days=400, page_size=250):
        """Fetch staff absences starting after a cutoff (for sickness poll).

        Arbor's GraphQL DateTime scalar rejects variables, so the cutoff is
        inlined as a literal in ``Y-m-d H:i:s`` form.

        Unpaged queries stop at 3000 rows, which drops newer absences once the
        lookback window is larger than that. Page until a short page comes back.

        Default lookback (~13 months) supports 12-month sickness stats on
        staff profiles and RTW review.
        """
        since = (datetime.utcnow() - timedelta(days=since_days)).strftime(
            "%Y-%m-%d 00:00:00"
        )
        fields = """
                id
                startDatetime
                endDatetime
                narrative
                workingDays
                workingHours
                calculatedWorkingDays
                calculatedWorkingHours
                actualWorkingDays
                actualWorkingHours
                staff { id displayName }
                staffAbsenceCategory { id displayName }
                sicknessCategory { id displayName }
        """
        absences = []
        page_size = max(1, int(page_size))
        for page_num in range(80):
            data = self.graphql(
                f"""
                {{
                  StaffAbsence(
                    startDatetime_after: "{since}",
                    page_num: {page_num},
                    page_size: {page_size}
                  ) {{
                    {fields}
                  }}
                }}
                """
            )
            rows = data.get("StaffAbsence") or []
            absences.extend(rows)
            if len(rows) < page_size:
                break
        else:
            logger.warning(
                "StaffAbsence pagination stopped at %s pages (%s rows)",
                80,
                len(absences),
            )
        return absences

    def fetch_staff_absence_categories(self):
        """Return categories with GraphQL id/name plus REST href when available."""
        data = self.graphql("{ StaffAbsenceCategory { id displayName } }")
        categories = data.get("StaffAbsenceCategory", [])
        href_by_id = {}
        try:
            rest = self.rest_get("staff-absence-categories")
            for item in rest.get("staffAbsenceCategories") or []:
                href_by_id[str(item.get("id"))] = item.get("href") or ""
        except Exception:
            pass
        for cat in categories:
            cat["href"] = href_by_id.get(str(cat.get("id"))) or self.staff_absence_category_href(
                cat.get("id")
            )
        return categories

    def fetch_absences_for_staff(self, staff_id, since_days=120, page_size=100):
        """Absences for one staff member (GraphQL ``staff__id`` filter)."""
        since = (datetime.utcnow() - timedelta(days=since_days)).strftime(
            "%Y-%m-%d 00:00:00"
        )
        staff_id = str(staff_id).strip()
        fields = """
                id
                startDatetime
                endDatetime
                narrative
                staff { id displayName }
                staffAbsenceCategory { id displayName }
                sicknessCategory { id displayName }
        """
        absences = []
        page_size = max(1, int(page_size))
        for page_num in range(40):
            data = self.graphql(
                f"""
                {{
                  StaffAbsence(
                    staff__id: "{staff_id}",
                    startDatetime_after: "{since}",
                    page_num: {page_num},
                    page_size: {page_size}
                  ) {{
                    {fields}
                  }}
                }}
                """
            )
            rows = data.get("StaffAbsence") or []
            absences.extend(rows)
            if len(rows) < page_size:
                break
        return absences

    def update_staff_absence(self, absence_id, absence_fields):
        """Update an existing StaffAbsence via REST PUT."""
        payload = {"request": {"staffAbsence": absence_fields}}
        url = f"{self.rest_url}/staff-absences/{absence_id}"
        resp = self.session.put(url, json=payload, timeout=60)
        if resp.status_code >= 400:
            raise RuntimeError(
                f"Arbor update failed ({resp.status_code}): {(resp.text or '')[:500]}"
            )
        try:
            return resp.json()
        except Exception:
            return {"raw": resp.text}

    def fetch_active_staff_contract(self, staff_id):
        """Return the best active StaffContract for a staff member, or None."""
        from datetime import date

        contracts = []
        try:
            data = self.graphql(
                """
                query($staffId: ID!) {
                  StaffContract(staff_id: $staffId) {
                    id
                    startDate
                    endDate
                    staff { id }
                  }
                }
                """,
                variables={"staffId": str(staff_id)},
            )
            contracts = data.get("StaffContract") or []
        except Exception:
            contracts = []

        if not contracts:
            data = self.graphql(
                "{ StaffContract { id startDate endDate staff { id } } }"
            )
            contracts = [
                c
                for c in (data.get("StaffContract") or [])
                if str((c.get("staff") or {}).get("id")) == str(staff_id)
            ]

        today = date.today().isoformat()
        active = []
        for c in contracts:
            end = c.get("endDate")
            if end and end < today:
                continue
            active.append(c)

        if not active:
            return None

        active.sort(key=lambda c: c.get("startDate") or "", reverse=True)
        return active[0]

    def staff_href(self, staff_id):
        return f"/rest-v2/staffs/{staff_id}"

    def staff_absence_category_href(self, category_id):
        return f"/rest-v2/staff-absence-categories/{category_id}"

    def category_href_for_id(self, category_id):
        for cat in self.fetch_staff_absence_categories():
            if str(cat.get("id")) == str(category_id):
                return cat.get("href") or self.staff_absence_category_href(category_id)
        return self.staff_absence_category_href(category_id)

    @staticmethod
    def format_datetime(dt):
        """Arbor REST expects 'YYYY-MM-DD HH:MM:SS' in local school time (no T / offset)."""
        from django.utils import timezone as dj_tz

        if not dt:
            return None
        if dj_tz.is_naive(dt):
            dt = dj_tz.make_aware(dt, dj_tz.get_current_timezone())
        local = dj_tz.localtime(dt)
        return local.strftime("%Y-%m-%d %H:%M:%S")

    def push_staff_absence(
        self,
        staff_href,
        start_datetime,
        end_datetime=None,
        absence_category_href=None,
        sickness_category_href=None,
        narrative="",
        staff_contract_href=None,  # ignored — not accepted on StaffAbsence create
        approved_by_staff_href=None,
        approved_datetime=None,
    ):
        absence = {
            "staff": {"entityType": "Staff", "href": staff_href},
            "startDatetime": start_datetime,
            "staffAbsenceCategory": {
                "entityType": "StaffAbsenceCategory",
                "href": absence_category_href,
            },
        }
        if end_datetime:
            absence["endDatetime"] = end_datetime
        if sickness_category_href:
            absence["sicknessCategory"] = {
                "entityType": "SicknessCategory",
                "href": sickness_category_href,
            }
        if narrative:
            absence["narrative"] = narrative
        if approved_by_staff_href:
            absence["approvedByStaff"] = {
                "entityType": "Staff",
                "href": approved_by_staff_href,
            }
        if approved_datetime:
            absence["approvedDatetime"] = approved_datetime

        payload = {"request": {"staffAbsence": absence}}
        return self.rest_post("staff-absences", payload)


def _is_current_staff(member, today=None):
    """Active in school, and not past their leaving date (future leaving dates OK)."""
    if not member.get("isActiveInSchool"):
        return False
    leaving = member.get("leavingDate")
    if not leaving:
        return True
    today = today or datetime.utcnow().date()
    raw = str(leaving).strip()[:10]
    try:
        leave_date = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return True
    return leave_date >= today


def staff_email_from_arbor(member):
    """Best work email from a Staff GraphQL payload."""
    primary = ((member or {}).get("primaryEmailAddress") or {}).get("emailAddress") or ""
    if str(primary).strip():
        return str(primary).strip()
    work = personal = ""
    for ea in (member or {}).get("emailAddresses") or []:
        addr = str((ea or {}).get("emailAddress") or "").strip()
        if not addr:
            continue
        etype = str((ea or {}).get("emailAddressType") or "").upper()
        if etype == "WORK" and not work:
            work = addr
        elif not personal:
            personal = addr
    return work or personal


def get_arbor_client():
    from core.models import ArborSettings

    cfg = ArborSettings.load()
    if not cfg.enabled:
        return None, "Arbor integration is disabled."
    if not cfg.base_url or not cfg.app_username or not cfg.api_key:
        return None, "Arbor credentials are incomplete."

    return ArborClient(
        base_url=cfg.base_url,
        app_username=cfg.app_username,
        api_key=cfg.api_key,
    ), None
