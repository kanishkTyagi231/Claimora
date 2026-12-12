# Claimora

Claimora is a web application for managing product warranties in one place. The idea behind this project was to make it easier to keep track of purchase invoices, warranty expiry dates and manufacturer claim links instead of searching for old bills whenever a product needs service.

It was developed as a college minor project using Python and Flask. It also includes an optional Chrome extension that helps fill warranty registration forms.

## Features

- User signup and login with hashed passwords.
- Invoice upload in PDF, JPG, PNG and WebP formats (8 MB request limit).
- Automatic extraction of available invoice details using PDF text extraction and OCR.
- A review page to correct extracted details and enter missing information.
- Automatic warranty expiry calculation based on purchase date and warranty duration.
- A dashboard showing active, expiring and expired warranties, with access to saved invoices.
- Manufacturer registration and claim links for mapped brands.
- An optional Chrome extension for filling matching fields on supported registration forms.

## How it works

```text
Upload invoice -> Extract details -> Review and confirm -> Save warranty
                                                            |
                                                            v
                                                   Warranty dashboard
                                                            |
                                          Registration / claim assistance
```

Digital PDFs are read using PyMuPDF. Scanned invoices and images use Tesseract OCR when it is installed. Extracted text is processed using regular expressions and simple rules. Users can correct the information before it is saved in SQLite.

## Tech stack

- Python, Flask, Flask-SQLAlchemy and SQLite
- HTML, CSS, JavaScript and Jinja templates
- PyMuPDF, Pillow and Tesseract OCR (pytesseract)
- Chrome Extension API (Manifest V3)

## Project structure

```text
claimora/
├── app.py                 # Flask routes, authentication and database models
├── services/              # Invoice extraction and manufacturer links
├── templates/             # HTML pages
├── static/                # CSS and JavaScript
├── claimora-autofill/     # Optional Chrome extension
├── tests/                 # Python and JavaScript tests
├── instance/              # Local database (created at runtime)
├── uploads/               # Local invoices (not tracked by Git)
├── requirements.txt
└── README.md
```

## Running locally

Install Python 3.11 or newer and open a terminal in the project folder.

```bash
python -m pip install -r requirements.txt
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser and create an account. The application creates its SQLite database on startup.

If the `python` command is unavailable on Windows, try `py` instead.

### OCR setup (optional for digital PDFs)

Install the Tesseract OCR application separately. Make sure `tesseract.exe` is on your PATH, or specify its actual location in PowerShell before starting Flask:

```powershell
$env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
```

Change this path if Tesseract is installed elsewhere. Digital PDFs with selectable text do not normally need OCR. For image-only PDFs, OCR processes the first three pages when the extracted text is insufficient.

For persistent login sessions across restarts, set a random secret in PowerShell:

```powershell
$env:CLAIMORA_SECRET_KEY = (python -c "import secrets; print(secrets.token_hex(32))")
```

Use the same secret on future starts if you want sessions to survive restarts. Do not commit your secret to Git. Without this setting, the app generates a new key at startup.

## Chrome extension

The extension is optional; the main web app works without it.

1. Start the Flask application and open `http://127.0.0.1:5000`.
2. Open `chrome://extensions` in Chrome and enable Developer mode.
3. Choose **Load unpacked** and select the `claimora-autofill` folder.
4. Sign in, upload an invoice and save a warranty using sample details.
5. Click **Test Autofill** on the dashboard to try the local demo first.
6. For an available manufacturer registration link, use **Register Warranty** and review the extension's prompts and filled fields.

The extension requests access to HTTPS sites to support different manufacturers. Selected warranty information is held in tab-specific session storage for up to ten minutes. Different domains and embedded registration forms may require explicit approval. Only approve sites you trust. The extension does not submit forms or upload invoice files automatically.

## Testing

Run the Python tests after installing the requirements (OCR tests need Tesseract):

```bash
python -m unittest discover -s tests -v
```

With Node.js installed, run the extension service-worker tests:

```bash
node tests/test_extension_background.js
```

The extension should also be tested manually in Chrome using the local demo before trying a manufacturer website.

## Limitations and future improvements

Invoice formats vary, so the extraction is not always accurate. Some details may need to be entered manually. Manufacturer links and form layouts can change, and not every website supports autofill. Warranty registration and claim approval are handled by the manufacturer, not by Claimora.

The app includes CSRF tokens for form POSTs, password hashing, login rate limiting and per-user warranty access checks. It is intended for local use as an academic project, not production deployment. A public deployment would need additional security testing, HTTPS, secure configuration and an invoice retention and cleanup policy.

Future improvements include better invoice field extraction, expiry reminders and support for more manufacturer registration forms.

## Privacy

The database, login-attempt records and uploaded invoices are kept locally and excluded from the repository. Use synthetic invoices and sample user details for demos and screenshots.
