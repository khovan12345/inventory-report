"""
Scheduled report generation and delivery.

This script demonstrates how to automate the generation of an inventory
report, optionally upload it to Google Drive and send it via Gmail.  It
leverages the same service account credentials used to read the inventory
spreadsheet.  Before running, configure the following environment variables or
adjust the constants below:

* ``DRIVE_FOLDER_ID`` – ID of the Google Drive folder where reports should be saved.  Leave empty to skip upload.
* ``REPORT_RECIPIENTS`` – Comma‑separated list of email addresses to send the report to.  Leave empty to skip email.
* ``SENDER_EMAIL`` – Email address on behalf of which the report will be sent.  Only required if using Gmail API with delegated user.
* ``REPORT_FILENAME_TEMPLATE`` – Template for the report filename (default: ``inventory_report_{date}.html``).  ``{date}`` will be replaced with ``YYYYMMDD``.

Usage:

```bash
python3 run_report.py --frequency daily
```

The frequency argument is optional and can be used to customise the report name or subject.  You might call this script from cron for daily, weekly and monthly schedules.
"""

from __future__ import annotations

import argparse
import base64
import os
from datetime import datetime
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from report_generator import (
    create_summary_data,
    generate_html_report,
    get_inventory_dataframe,
    _get_credentials,
)


# Environment / configuration
DRIVE_FOLDER_ID = os.getenv("DRIVE_FOLDER_ID", "")
REPORT_RECIPIENTS = os.getenv("REPORT_RECIPIENTS", "").split(",") if os.getenv("REPORT_RECIPIENTS") else []
SENDER_EMAIL = os.getenv("SENDER_EMAIL", os.getenv("DELEGATED_USER_EMAIL", ""))
REPORT_FILENAME_TEMPLATE = os.getenv(
    "REPORT_FILENAME_TEMPLATE", "inventory_report_{date}.html"
)


def generate_and_save_report(filename: str) -> str:
    """Generate the HTML report and save it to disk.

    Parameters
    ----------
    filename : str
        Path to save the report file.

    Returns
    -------
    str
        The path to the saved report file.
    """
    df = get_inventory_dataframe()
    summary = create_summary_data(df)
    html_content = generate_html_report(df, summary)
    with open(filename, "w", encoding="utf-8") as f:
        f.write(html_content)
    return filename


def upload_report_to_drive(file_path: str, folder_id: str) -> dict:
    """Upload a report file to Google Drive.

    Parameters
    ----------
    file_path : str
        Local path to the file.
    folder_id : str
        ID of the Google Drive folder to upload into.

    Returns
    -------
    dict
        Metadata of the uploaded file including its ID and webViewLink.
    """
    creds = _get_credentials()
    drive_service = build("drive", "v3", credentials=creds)
    file_name = os.path.basename(file_path)
    file_metadata = {"name": file_name}
    if folder_id:
        file_metadata["parents"] = [folder_id]
    media = MediaFileUpload(file_path, mimetype="text/html")
    uploaded = (
        drive_service.files()
        .create(body=file_metadata, media_body=media, fields="id, webViewLink")
        .execute()
    )
    return uploaded


def send_report_via_email(
    subject: str, html_content: str, recipients: list[str], sender: str, attachments: list[str] | None = None
) -> dict:
    """Send an email with optional attachments via Gmail API.

    Parameters
    ----------
    subject : str
        Email subject.
    html_content : str
        HTML body of the email.
    recipients : list[str]
        Recipients of the email.  Multiple addresses can be specified.
    sender : str
        The sender email address.  If using delegated credentials, this
        should match the delegated user.
    attachments : list[str], optional
        List of file paths to attach.  If None, no attachments are sent.

    Returns
    -------
    dict
        The API response from Gmail.
    """
    if not recipients:
        raise ValueError("No recipients specified for email")
    creds = _get_credentials()
    gmail_service = build("gmail", "v1", credentials=creds)

    message = MIMEMultipart()
    message["To"] = ", ".join(recipients)
    message["From"] = sender if sender else recipients[0]
    message["Subject"] = subject
    message.attach(MIMEText(html_content, "html", "utf-8"))

    for attachment_path in attachments or []:
        filename = os.path.basename(attachment_path)
        part = MIMEBase("application", "octet-stream")
        with open(attachment_path, "rb") as f:
            part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition", f"attachment; filename=\"{filename}\""
        )
        message.attach(part)

    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    sent = (
        gmail_service.users()
        .messages()
        .send(userId="me", body={"raw": raw})
        .execute()
    )
    return sent


def main():
    parser = argparse.ArgumentParser(description="Generate and distribute inventory report")
    parser.add_argument(
        "--frequency",
        choices=["daily", "weekly", "monthly", "custom"],
        default="daily",
        help="Frequency label used in the report filename and email subject",
    )
    parser.add_argument(
        "--no-upload", action="store_true", help="Do not upload the report to Drive"
    )
    parser.add_argument(
        "--no-email", action="store_true", help="Do not send the report via email"
    )
    args = parser.parse_args()

    date_tag = datetime.now().strftime("%Y%m%d")
    filename = REPORT_FILENAME_TEMPLATE.format(date=date_tag)
    file_path = os.path.join(os.getcwd(), filename)
    generate_and_save_report(file_path)

    # Upload to Drive if requested and folder ID provided
    uploaded_info = None
    if not args.no_upload and DRIVE_FOLDER_ID:
        uploaded_info = upload_report_to_drive(file_path, DRIVE_FOLDER_ID)
        print(f"Uploaded report to Drive: {uploaded_info}")

    # Send email if requested and recipients provided
    if not args.no_email and REPORT_RECIPIENTS:
        with open(file_path, "r", encoding="utf-8") as f:
            html_content = f.read()
        subject = f"Báo cáo tồn kho ({args.frequency.capitalize()}) – {date_tag}"
        attachments = [file_path]  # attach the HTML report
        sent = send_report_via_email(
            subject=subject,
            html_content=html_content,
            recipients=REPORT_RECIPIENTS,
            sender=SENDER_EMAIL,
            attachments=attachments,
        )
        print(f"Sent email: {sent}")

    print(f"Report saved locally at {file_path}")


if __name__ == "__main__":
    main()