# DASHS SCI class — School Management Portal

## Features
- Admin and teacher sign-in with password hashing
- Student records: add, search, edit; admin-only deletion
- Daily attendance: Present, Absent, Late
- Attendance history and PDF export
- School resource inventory with low-stock warnings
- Admin account creation for teachers and other admins
- SQLite database created automatically

## Run locally (Windows, macOS or Linux)
1. Install Python 3.10 or newer.
2. Extract this ZIP and open a terminal in the extracted `dashs_school_management` folder.
3. Create a virtual environment:
   - Windows: `py -m venv .venv` then `.venv\\Scripts\\activate`
   - macOS/Linux: `python3 -m venv .venv` then `source .venv/bin/activate`
4. Install packages: `pip install -r requirements.txt`
5. Start the website: `python app.py`
6. Open `http://127.0.0.1:5000` in your browser.

## First login
- Username: `admin`
- Password: `ChangeMe123!`

Change this password immediately. Create teacher accounts from the **Users** page.

## Important before real school use
- This is a starter project, not a fully audited school information system.
- Set a long random `SECRET_KEY` and `ADMIN_PASSWORD` environment variable before first launch.
- Do not publish the development server (`debug=True`) to the internet. Use a production WSGI server and HTTPS.
- Use only sample data while testing. Before storing real student/guardian details, get school approval, restrict access, create backups, and follow applicable Ghanaian privacy/data-protection requirements.
- Student photos, fees, grades, parent portals, WhatsApp integration, and cloud backups are not included in this starter version.
