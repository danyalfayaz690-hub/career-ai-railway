DOCUMENTS FOLDER — VERIFIED EDUCATIONAL & UNIVERSITY RESOURCES
==============================================================

Place verified educational guides, career references, or officially approved
university PDFs, Markdown (.md), or Text (.txt) files in this folder.

How it works:
- The FastAPI backend automatically scans .pdf, .md, and .txt files here
  (ignoring README files) when a user asks a matching question.
- Relevant excerpts are passed to the AI Career Counsellor along with their
  file name so responses stay grounded in verified material.

Important Policy Reminder:
- Only place official, approved university policy documents here before
  campus-wide deployment.
- Do not add unverified fee schedules, admission cutoffs, or deadlines.

IMAGES AND SCANNED NOTICES (added 2026-11-26)
---------------------------------------------
The text pipeline cannot read image files (.jpg, .jpeg, .png, .webp, .gif).
An advertisement or poster is only searchable when a plain-text transcript with
the SAME file name stem sits next to it, for example:

    p53hd72810836.jpg   <- the image (kept for reference)
    p53hd72810836.md    <- verified transcript written from the image

The backend logs a warning listing every image that has no transcript. Write the
transcript only from text you have actually read in the image, and record the
source URL and the date you checked it in the transcript's header.
