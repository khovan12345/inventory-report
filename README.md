# Inventory Report Project

This project provides an automated solution for generating inventory reports from a Google Sheet, presenting them through a React web interface and optionally emailing/uploading them on a schedule.  It uses a **Python backend** to fetch and summarise inventory data from Google Sheets via a **Google service account**, a **React frontend** built with Vite to display charts and tables, and integration with **Google Drive/Gmail** for report distribution.

## Project structure

```
inventory_project/
├── backend/
│   ├── main.py             # Flask application exposing API endpoints
│   ├── report_generator.py # Core logic for reading data, summarising and building HTML reports
│   ├── requirements.txt    # Python dependencies
│   ├── run_report.py       # Example script for scheduled report generation and delivery
│   └── service_account.json.example # Template for your Google service account credentials
├── inventory-frontend/
│   ├── ...                 # React application created with Vite
│   ├── index.html
│   ├── src/
│   │   ├── App.jsx         # Main React component
│   │   ├── api.js         # Helper for calling backend APIs
│   │   ├── components/     # Example components for charts and tables
│   │   └── ...
│   └── package.json
└── README.md              # This file
```

### Backend

The backend is a simple Flask application.  It reads inventory data from a Google Sheet via a service account, computes aggregate statistics (total products, total inventory, negative quantities, etc.) and returns both raw and summary data through REST endpoints.  It also contains helper functions to generate an HTML report similar to the notebook in the original analysis and can be extended to send the report via email and upload it to Google Drive.

**To configure the backend:**

1. Copy `backend/service_account.json.example` to `backend/service_account.json` and replace its contents with your own service account credentials downloaded from Google Cloud Console.
2. In `backend/report_generator.py`, set the `SHEET_ID` and `SHEET_RANGE` variables to match the Google Sheet that holds your inventory.  Make sure the service account has at least read access to the sheet and write access to the Drive folder where you will upload reports.
3. Create a Python virtual environment (optional) and install dependencies:

   ```bash
   cd inventory_project/backend
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

4. Run the Flask app for development:

   ```bash
   FLASK_APP=main.py flask run --port 8000
   ```

   This will start the API server on `http://localhost:8000`.  The frontend will call this server to retrieve data and reports.

5. To generate and send reports on a schedule, adjust `run_report.py` and use a scheduler such as `cron` or the `schedule` library.  The provided script demonstrates how to call the report generator and send an email/upload to Drive.  You will need to fill in your email addresses and Drive folder ID.

### Frontend

The frontend is a standard Vite + React application scaffold.  It fetches data from the backend APIs and renders charts and tables.  The default template uses simple CSS and Chart.js, but you can substitute any chart library.  To start the frontend in development mode:

```bash
cd inventory_project/inventory-frontend
npm install    # only required the first time
npm run dev    # starts the Vite dev server on http://localhost:5173
```

When deploying, build the static files with `npm run build` and serve them from your preferred hosting platform (Vercel, Netlify, or a static web server).  In production you may also want to proxy API calls to the backend.

### Deployment via Git

This repository is initialised as a Git repository.  After you have committed your changes and added the correct service account credentials, you can push it to any Git hosting provider (GitHub, GitLab, Bitbucket, etc.).  For example:

```bash
cd inventory_project
git init
git add .
git commit -m "Initial project structure with backend and frontend"
git remote add origin https://github.com/your_username/inventory-report.git
git push -u origin main
```

Ensure that you **do not commit** your real `service_account.json` to a public repository.  The provided example file shows how to exclude it from Git by listing it in `.gitignore` (already included).

### Scheduling reports

The provided `run_report.py` script demonstrates how to programmatically create a report, send it via email through Gmail API and upload it to Drive.  You can run this script manually, or schedule it with `cron`:

```bash
# Example: run every day at 8 am
0 8 * * * cd /path/to/inventory_project/backend && /usr/bin/python3 run_report.py --frequency daily
```

Similarly, you can create separate cron entries for weekly or monthly reports.  The script uses the same service account credentials; ensure the account has delegated permission to send mail on behalf of the sender (if using Gmail API) and access to the Drive folder.

---

We hope this starter kit helps you automate your inventory reporting workflow.  Feel free to customise the code to suit your specific data structure, styling preferences and business logic.