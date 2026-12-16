# Official Prospectus Extraction & Document Inventory — UoT Nowshera

- **Date Retrieved:** 2026-11-24
- **Discovered Official Prospectus Files & Downloads:**
  1. **Undergraduate Prospectus 2024–25:** `https://uotnowshera.edu.pk/wp-content/uploads/2024/07/propectus-2024.pdf` *(Latest indexed prospectus PDF)*
  2. **Prospectus 2022 (Updated 16-11-2022):** Listed on `https://uotnowshera.edu.pk/prospectus-download/`
  3. **UoT Prospectus (2018):** `http://uotnowshera.edu.pk/wp-content/uploads/2018/07/UoT-Prospectus.pdf` *(Historical; extensively indexed in search text)*
  4. **NTC/NCRC Energy Engineering Technology Scheme of Studies PDF:** `https://uotnowshera.edu.pk/wp-content/uploads/2024/03/Semester-wise-Scheme-of-Studies-ENT-1.pdf`
  5. **Civil Engineering Technology Scheme of Studies (2021):** `http://uotnowshera.edu.pk/wp-content/uploads/2021/06/Scheme-of-Studies-and-Course-Curriculum_21.pdf`
  6. **Academic Calendar 2026–27 PDF:** `https://uotnowshera.edu.pk/wp-content/uploads/2026/09/Academic-Calendar-2026-27.pdf`
  7. **Admissions Fall 2026 PDF:** `https://uotnowshera.edu.pk/wp-content/uploads/2026/06/1st-Admission-along-with-MS-1-1-v2.pdf`
  8. **Admissions Spring 2026 PDF:** `https://uotnowshera.edu.pk/wp-content/uploads/2025/12/2nd-Final-Admission-along-with-MS.pdf`
  9. **Entrance Test Composition 2024 PDF:** `https://uotnowshera.edu.pk/wp-content/uploads/2024/07/Entrance-Test-composition-2024.pdf`
  10. **Hostel Admission Form PDF (2022):** `http://uotnowshera.edu.pk/wp-content/uploads/2022/10/Hostel-Admission-Form_22.pdf`

---

## Transparency Notice on Prospectus Inspection Coverage
In this cloud research environment, binary PDF files could not be downloaded directly for page-by-page OCR parsing; extraction below reflects all **officially indexed text** from `propectus-2024.pdf`, `UoT-Prospectus.pdf` (2018), `Semester-wise-Scheme-of-Studies-ENT-1.pdf`, `Academic-Calendar-2026-27.pdf`, and the 2025–2026 Admission PDFs.

To ingest 100% of remaining pages and tables from `propectus-2024.pdf` locally into your AI Career Counselling Agent, run the included **`download_official_docs.ps1`** script on your Windows PC—it downloads the official PDFs directly into `original_documents/` where your FastAPI `career_agent.py` (using `pypdf`) can read them automatically.

---

## 1. Extracted Content from Undergraduate Prospectus 2024–25 (`propectus-2024.pdf`)
- **Title:** Shuhada-e-APS University of Technology, Nowshera — Undergraduate Prospectus 2024–25 (includes *Wall of Honor* tribute section).
- **Programs Highlighted:** Four-year undergraduate programs in **Computer Science** and **six Engineering Technologies**: Civil, Electrical, Electronics, Energy, Information, and Mechanical. *(Note: BS Computer Engineering and BS Robotics & Intelligent Systems were added/expanded in 2025–2026 admissions.)*
- **Facilities Verified in Prospectus 2024–25:** Boys Hostel; Section 4.8 **Well-equipped Library**; Departmental laboratories and missions (e.g., Civil Engineering Technology department mission).
- **Unextracted Pages:** Full semester-by-semester curriculum tables for Civil, Electrical, Electronics, Information, Mechanical, and BSCS inside `propectus-2024.pdf` were not fully indexed in search snippets and should be extracted locally via `download_official_docs.ps1`.

---

## 2. Extracted Content from NTC/NCRC Scheme of Studies — B.Sc. Energy Engineering Technology (`Semester-wise-Scheme-of-Studies-ENT-1.pdf`)
- **Total Duration & Credits:** 4 Years, 8 Semesters, **133 Credit Hours**.
- **Theory vs. Practical Contact Hours Ratio:**
  - *Track A (SIT in both 7th & 8th Semesters):* 70 Theory + 63 Practical Cr. Hrs. = **133 Cr. Hrs.** (259 contact hrs: **27.03% Theory / 72.97% Practical**).
  - *Track B (Optional courses in 7th, SIT in 8th Semester):* 82 Theory + 51 Practical Cr. Hrs. = **133 Cr. Hrs.** (235 contact hrs: **34.89% Theory / 65.11% Practical**).
- **Verified Courses Extracted from Official Table:**
  - `ENT-212` Electrical Circuit Analysis (2+1), `ENT-213` Electronic Devices and Circuits (2+1), `ENT-214` Applied Thermodynamics (2+1), `ENT-215` Mechanics of Materials (2+1), `ENH-211` Professional Ethics (3+0)
  - `ENT-221` Electrical Machines (2+1) & Instrumentation and Control (2+1), `ENE-221` Technical Report Writing (3+0), `ENM-221` Project Management (3+0), `ENT-222` Health Safety and Environment (1+0), `ENT-223` Fluid Mechanics & Hydraulic Machinery (2+1), `ENT-224` Power Transmission & Distribution (2+1), `ENI-221` Micro-Controller Systems (1+1)
  - `ENT-311` Solar Energy Technology (2+1), `ENT-312` Power Plant Technology (2+1), `ENT-313` Fuel Processing Technology (2+1), `ENT-314` Power Electronics (2+1), `ENT-315` Wind Energy Technology (2+1), `ENT-316` Project Part-I (0+3)
  - `ENT-321` HVAC Systems (2+1), `ENT-322` Energy Audit and Management (2+1), `ENT-323` Biomass Energy Technology (2+1), `ENI-321` Power System Analysis & Protection (1+1), `ENT-324` Project Part-II (0+3)
  - `ENT-421` Supervised Industrial Training — Compulsory (0+16 Cr. Hrs., 40 Contact Hrs/Week)

---

## 3. Extracted Rules & Policies from UoT Official Prospectus (`UoT-Prospectus.pdf`, Historical 2018 Baseline)
- **Seat Quotas (Historical Baseline):** 70% seats per technology for KP/FATA domicile; 30% open merit/nomination seats from Pakistan, Gilgit-Baltistan, and AJK (unfilled nomination seats converted to merit; fractions >0.5 rounded up, <0.5 rounded down).
- **Merit Weightage (Engineering Technology):** 10% SSC (Matric), 40% DAE/FSc (Pre-Engg), 50% Entry Test (matches Fall 2026 policy).
- **Credit Load & Graduation:** 15–18 Cr. Hrs. normal load (max 21 with Dean/HoD approval); 130–140 Cr. Hrs. for degree; min 4 years, max 7 years; min CGPA `2.00`; 6 Cr. Hrs. Project; 1,280 hours (32 weeks) Supervised Industrial/Field Training.
- **Attendance & Examination:** 75% mandatory attendance; Theory = 25% Sessional / 25% Mid / 50% Final; Lab = 25% Sessional / 25% Mid / 25% Final / 25% Viva Voce.
- **Grading & Probation:** 0.00–4.00 scale (`4.00, 3.67, 3.33, 3.00, 2.67, 2.33, 2.00, 1.67, 1.33, 1.00, <1.00 F`); improvement allowed below `C` for max 6 courses (suffix `R`); 1st Probation → 2nd Probation → 1-Year Demotion → Dropped if CGPA stays below `2.00`.
- **Hostel Admission Form (`Hostel-Admission-Form_22.pdf`):** Requires student/parent CNIC, domicile, blood group, monthly family income, emergency contact, passport photograph, and signed undertaking to pay dues on time and abide by hostel rules.
