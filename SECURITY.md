# Security policy

## Reporting a vulnerability

Use [private vulnerability reporting](https://github.com/code-by-alef/requisito-cv/security/advisories/new). Include the revision, expected behavior and minimal reproduction steps using synthetic files. Remove personal data, local paths, employer links, tokens and logs. Keep sensitive reports out of public issues. The maintained code line is the current default branch after the initial review is merged.

## Local operation

- Only run the launcher from a trusted checkout or archive. Keep the app bound to loopback. Use a local Ollama model, disable cloud features on an existing server and restrict access to the machine.
- Importing a job link makes an outbound request to the portal. The résumé and analysis are processed locally. Pasting text avoids fetching the vacancy. Obtaining the software and model requires separate downloads.
- Use files and templates from trusted sources. File size, relationship and field checks reduce risk but cannot guarantee a safe document. Keep Python dependencies and LibreOffice current. Verify that personal data, comments and metadata from custom templates are suitable for sharing.
- The browser holds the current session and stores the theme preference. PDF conversion uses temporary work files. Clear the tab after use and manage downloaded documents separately.
- Treat recommendations as drafts. Verify dates, employment, credentials, levels, numbers, skills and generated text before sharing. The app does not submit applications.
