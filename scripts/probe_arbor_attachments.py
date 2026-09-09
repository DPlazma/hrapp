"""Probe Arbor for staff-absence attachment / content APIs."""
import json

from core.arbor import get_arbor_client

client, err = get_arbor_client()
if err:
    raise SystemExit(err)


def type_fields(name):
    data = client.graphql(
        '{ __type(name: "%s") { name fields { name type { name kind ofType { name kind ofType { name } } } } } }'
        % name
    )
    t = data.get("__type") or {}
    print("TYPE", name, "OK" if t else "MISSING")
    for f in t.get("fields") or []:
        ty = f["type"]
        depth = 0
        while ty.get("ofType") and depth < 5:
            ty = ty["ofType"]
            depth += 1
        print(" ", f["name"], "->", ty.get("name") or ty.get("kind"))


data = client.graphql('{ StaffAbsence(id: "32161") { id startDatetime contents { id } } }')
print("absence contents:", json.dumps(data)[:1200])

data = client.graphql("{ __schema { types { name } } }")
names = sorted(
    t["name"]
    for t in data["__schema"]["types"]
    if any(
        x in t["name"]
        for x in ("Content", "File", "Attach", "Upload", "Binary", "Document", "Media")
    )
)
print("interesting types:", names)

for name in names:
    try:
        type_fields(name)
    except Exception as exc:
        print("TYPE", name, "ERR", exc)

for p in ["contents", "content", "files"]:
    resp = client.session.get(f"{client.rest_url}/{p}", timeout=20)
    print("REST", p, resp.status_code, resp.text[:300].replace("\n", " "))

# Create-content mutation / REST create shape guesses
print("--- POST contents probe ---")
for payload in [
    {"request": {"content": {"fileName": "test.pdf"}}},
    {"request": {"contents": {"fileName": "test.pdf"}}},
]:
    resp = client.session.post(f"{client.rest_url}/contents", json=payload, timeout=20)
    print(resp.status_code, resp.text[:400].replace("\n", " "))
