Claimora Autofill — Chrome Manifest V3 (v1.4.0)

1. Start Flask: python app.py
2. Chrome -> chrome://extensions -> Developer mode.
3. REMOVE the old Claimora Autofill extension (do not keep two copies).
4. Load unpacked -> select this claimora-autofill folder.
5. Refresh the Claimora dashboard, log in, and save a warranty.
6. Use Test Autofill for the local demonstration, or select Register Warranty.
7. On the registration page, click Fill matching fields in the bottom-right panel.
8. If prompted, confirm that the external embedded form is trustworthy.
9. Check every field, upload the invoice yourself, and submit manually.

Portronics-specific support:
- https://www.portronics.com/pages/warranty-registration embeds a separate
  registration form from https://portronics.net/warranty/index.php.
- After you click Fill matching fields, the extension asks before allowing
  selected warranty information into the portronics.net embedded frame.
- Matches first/last name, email, phone, product name and invoice date
  (DD/MM/YYYY) where inputs are editable.
- File inputs cannot be filled programmatically by the extension: manually
  upload your invoice (Portronics specifies PDF/JPEG/PNG, under 2 MB).
- If the manufacturer changes its website, labels or embed structure,
  the form may need another targeted update.

Security: tab-specific session data expires after ten minutes. Cross-origin
embedded frames are approved only after you click and confirm, and only if
Chrome sees the requested HTTPS frame in the opened tab. No form submission,
CAPTCHA bypass, or silent invoice upload is performed.

Developer tests:
  node tests/test_extension_background.js
