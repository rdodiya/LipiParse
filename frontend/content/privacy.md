---
title: Privacy
description: What LipiParse does with your files, in plain words. Your file and everything read from it are stored encrypted, and files are kept for 30 days.
---

Last updated: 1 January 2027.

This page says what LipiParse keeps, for how long, and who else is involved. If something here is unclear, write to [info@rajdodiya.site](mailto:info@rajdodiya.site).

## Signing in

You sign in with your Google account. With each request, your browser sends us a credential that Google issued to you. We verify it with Google's public keys and use your Google email address only to decide whether the account may use LipiParse. We do not store your email address, your name or your picture. We store the ID that Google gives your account, so your jobs can be tied to you.

Your browser keeps the credential for the current tab only, and drops it when you sign out or close the tab.

If your sign-in runs out while you have edits you have not saved, the page holds those edits in its memory, not on disk, so they are there when you sign in again with the same Google account. They are dropped when you sign out, sign in with another account, or reload or close the tab.

## Stored encrypted

Your file, and everything read from it, is stored encrypted on our server: the rows, the text above and below the table, your edits and the search text.

When you upload a file, we keep:

- the file itself, as you uploaded it (a PDF, a photo or a Word file are all stored the same way);
- for a locked PDF, a copy opened with the password you gave, so that it can be read;
- the rows and the details read from it, the pictures taken from it, and every revision you save;
- the file name, and the party and template you chose;
- search text made from the rows and the file name, so that you can search your history.

Your jobs, parties and templates belong to your account. Other people who sign in cannot see them.

Your documents are read on our own server. They are not sent to any outside service to be read.

## How long files are kept

Files, extracted results and search data are kept for 30 days, then deleted. The clean-up runs once each night, so a job can stay up to a day longer than that.

## Turning history off

Switch history off in Settings and your finished jobs are deleted 7 days later. A job you upload after switching history off is deleted 7 days after you upload it. Switch history on again within those 7 days to cancel the deletion.

## Delete a job now

Open [History](/workspace/history/) and delete any job at once. Its file, the opened copy of a locked PDF, its rows, every revision, its pictures and its search text are removed from our server. You do not have to wait for the 30 days.

We keep a short record that the job was deleted: its ID, the time, and whether you deleted it or the 30-day clean-up did. It holds no file name and no content.

Files you have already downloaded are on your own device and are not affected.

## Passwords on locked PDFs

A password you type for a locked PDF is used once, to open that file. It is not stored.

## Parties and templates

Party names and saved templates are not removed when a job is deleted. They stay until you delete them. You can delete a template from Templates. A party name cannot be deleted in the app yet: write to us and we will remove it.

## Free trial limits and IP addresses

The free trial has limits on scans and pages. To apply them, for each scan we record your account ID, the IP address the upload came from, the date and time, and, when the job finishes, how many pages it used. IP addresses are cleared after the UTC day ends; the scan and page counts stay to enforce the trial limit.

## Logs

Our web server keeps an access log of each request: the time, your IP address, the address of the page or file asked for (without anything after a question mark), and the status and size of the answer. It does not record your Google credential, cookies, or the content of your files. Old entries are removed automatically as the log grows.

Our own logs record technical events, such as a job being finished or failing, by job ID. They do not contain document content.

## Cookies, tracking and fonts

LipiParse sets no cookies and has no advertising. We use **Cloudflare Web Analytics** for aggregate page-view and performance counts; it is cookie-free and does not store IP addresses or personal profiles. Your browser stores your light or dark choice, whether the sidebar is collapsed and how you view a job, so that they are there next time.

The fonts are served from this site. Your browser makes no request to a font service.

## Other companies

- **Google** runs the sign-in. The sign-in page loads Google's sign-in button from Google, and your Google picture, if you have one, is shown in the workspace and loaded from Google by your browser. Google's own privacy policy applies to what Google handles.
- **GitHub** serves the pages of this website (GitHub Pages), so GitHub handles those page requests under its own privacy statement.
- **Cloudflare** serves the API proxy and runs cookie-free Web Analytics (`cloudflareinsights.com`) under Cloudflare's privacy policy.

## Your own Google Drive

Saving to your own Google Drive is planned and is not available yet. LipiParse does not connect to your Google Drive today.

## The contact form

The contact form for firms does not send anything to a server. When you press the button it opens your own email program with a message ready to send to us. Nothing reaches us until you send that email yourself.

## Changes and questions

If this page changes, the date at the top changes with it. To ask a question, or to ask us to delete something, write to [info@rajdodiya.site](mailto:info@rajdodiya.site).
