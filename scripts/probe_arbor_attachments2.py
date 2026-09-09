"""Probe creating Content / ContentTag / File for a staff absence."""
import base64
import json

from core.arbor import get_arbor_client

client, err = get_arbor_client()
if err:
    raise SystemExit(err)

# Minimal PDF bytes
pdf = b"%PDF-1.1\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
b64 = base64.b64encode(pdf).decode("ascii")

candidates = [
    (
        "contents",
        {
            "request": {
                "content": {
                    "contentName": "hrapp-test.pdf",
                    "description": "HRapp attachment probe",
                }
            }
        },
    ),
    (
        "contents",
        {
            "request": {
                "content": {
                    "contentName": "hrapp-test.pdf",
                    "fileData": b64,
                }
            }
        },
    ),
    (
        "files",
        {
            "request": {
                "file": {
                    "fileName": "hrapp-test.pdf",
                    "mimeType": "application/pdf",
                    "base64": b64,
                }
            }
        },
    ),
    (
        "content-tags",
        {
            "request": {
                "contentTag": {
                    "tagName": "ATTACHMENT",
                    "tagged": {
                        "entityType": "StaffAbsence",
                        "href": "/rest-v2/staff-absences/32161",
                    },
                }
            }
        },
    ),
]

for path, payload in candidates:
    resp = client.session.post(
        f"{client.rest_url}/{path}",
        json=payload,
        timeout=30,
    )
    print("===", path, resp.status_code)
    print(resp.text[:700].replace("\n", " "))
    print()

# Multipart upload guesses
print("=== multipart contents ===")
files = {
    "file": ("hrapp-test.pdf", pdf, "application/pdf"),
}
data = {
    "request": json.dumps(
        {
            "content": {
                "contentName": "hrapp-test.pdf",
                "description": "multipart probe",
            }
        }
    )
}
resp = client.session.post(
    f"{client.rest_url}/contents",
    data=data,
    files=files,
    timeout=30,
)
print(resp.status_code, resp.text[:700].replace("\n", " "))

# GraphQL: can we read Content at all?
try:
    data = client.graphql("{ Content { id contentName } }")
    print("GQL Content", str(data)[:300])
except Exception as exc:
    print("GQL Content ERR", exc)

try:
    data = client.graphql(
        '{ StaffAbsence(id_in: ["32160","32161"]) { id contents { id contentName downloadUrl } } }'
    )
    print("GQL absences+contents", json.dumps(data)[:800])
except Exception as exc:
    print("GQL abs+contents ERR", exc)
