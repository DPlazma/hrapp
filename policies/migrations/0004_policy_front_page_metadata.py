import datetime

from django.db import migrations, models


DATE_FIELDS = (
    "approved_date",
    "ratified_date",
    "review_date",
    "next_review_date",
)

FREQUENCY_MAP = {
    "annual": "annual",
    "annually": "annual",
    "biannual": "biannual",
    "biannually": "biannual",
    "every 2 years": "biannual",
    "triennial": "triennial",
    "every 3 years": "triennial",
    "termly": "termly",
    "live": "live",
    "live document": "live",
    "live document (no fixed review)": "live",
}


def _parse_loose_date(raw):
    text = (raw or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y", "%B %Y", "%Y"):
        try:
            parsed = datetime.datetime.strptime(text, fmt)
            if fmt in ("%B %Y", "%Y"):
                return datetime.date(parsed.year, parsed.month, 1)
            return parsed.date()
        except ValueError:
            continue
    return None


def forwards_copy_dates(apps, schema_editor):
    Policy = apps.get_model("policies", "Policy")
    for policy in Policy.objects.all():
        changed = False
        for field in DATE_FIELDS:
            old = getattr(policy, field)
            parsed = _parse_loose_date(old)
            setattr(policy, f"{field}_new", parsed)
            changed = True
        freq = (policy.review_frequency or "").strip().lower()
        policy.review_frequency = FREQUENCY_MAP.get(freq, "annual")
        if not policy.approver:
            policy.approver = "Headteacher"
        if not policy.ratified_by:
            policy.ratified_by = "Approved by Governors"
        if not policy.on_website:
            policy.on_website = "Yes"
        if not policy.document_status:
            policy.document_status = "Statutory"
        if changed:
            policy.save()


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("policies", "0003_policy_and_template_simplify"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="policytemplate",
            name="default_review_months",
        ),
        migrations.AddField(
            model_name="policy",
            name="approved_date_new",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="policy",
            name="ratified_date_new",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="policy",
            name="review_date_new",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="policy",
            name="next_review_date_new",
            field=models.DateField(
                blank=True,
                help_text="Usually calculated from review date + frequency.",
                null=True,
            ),
        ),
        migrations.RunPython(forwards_copy_dates, noop_reverse),
        migrations.RemoveField(model_name="policy", name="approved_date"),
        migrations.RemoveField(model_name="policy", name="ratified_date"),
        migrations.RemoveField(model_name="policy", name="review_date"),
        migrations.RemoveField(model_name="policy", name="next_review_date"),
        migrations.RenameField(
            model_name="policy",
            old_name="approved_date_new",
            new_name="approved_date",
        ),
        migrations.RenameField(
            model_name="policy",
            old_name="ratified_date_new",
            new_name="ratified_date",
        ),
        migrations.RenameField(
            model_name="policy",
            old_name="review_date_new",
            new_name="review_date",
        ),
        migrations.RenameField(
            model_name="policy",
            old_name="next_review_date_new",
            new_name="next_review_date",
        ),
        migrations.AlterField(
            model_name="policy",
            name="approver",
            field=models.CharField(blank=True, default="Headteacher", max_length=120),
        ),
        migrations.AlterField(
            model_name="policy",
            name="ratified_by",
            field=models.CharField(
                blank=True, default="Approved by Governors", max_length=120
            ),
        ),
        migrations.AlterField(
            model_name="policy",
            name="review_frequency",
            field=models.CharField(
                choices=[
                    ("annual", "Annually"),
                    ("biannual", "Every 2 years"),
                    ("triennial", "Every 3 years"),
                    ("termly", "Termly"),
                    ("live", "Live document (no fixed review)"),
                ],
                default="annual",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="policy",
            name="document_status",
            field=models.CharField(
                blank=True,
                choices=[
                    ("Statutory", "Statutory"),
                    ("Recommended", "Recommended"),
                    ("School", "School"),
                    ("Other", "Other"),
                ],
                default="Statutory",
                help_text="Shown on the front-page details table (e.g. Statutory).",
                max_length=60,
            ),
        ),
        migrations.AlterField(
            model_name="policy",
            name="on_website",
            field=models.CharField(
                blank=True,
                choices=[("Yes", "Yes"), ("No", "No")],
                default="Yes",
                max_length=20,
            ),
        ),
    ]
