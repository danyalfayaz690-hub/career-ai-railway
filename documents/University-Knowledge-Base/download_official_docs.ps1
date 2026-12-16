# Downloads publicly accessible official UoT Nowshera PDFs into original_documents/
$OutDir = Join-Path $PSScriptRoot "original_documents"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$Docs = @(
    @{ Name = "UoT-Undergraduate-Prospectus-2024-25.pdf"; Url = "https://uotnowshera.edu.pk/wp-content/uploads/2024/07/propectus-2024.pdf" },
    @{ Name = "UoT-Prospectus-2018-Historical.pdf"; Url = "http://uotnowshera.edu.pk/wp-content/uploads/2018/07/UoT-Prospectus.pdf" },
    @{ Name = "Admissions-Fall-2026-Ad.pdf"; Url = "https://uotnowshera.edu.pk/wp-content/uploads/2026/06/1st-Admission-along-with-MS-1-1-v2.pdf" },
    @{ Name = "Admissions-Spring-2026-Ad.pdf"; Url = "https://uotnowshera.edu.pk/wp-content/uploads/2025/12/2nd-Final-Admission-along-with-MS.pdf" },
    @{ Name = "Academic-Calendar-2026-27.pdf"; Url = "https://uotnowshera.edu.pk/wp-content/uploads/2026/09/Academic-Calendar-2026-27.pdf" },
    @{ Name = "Energy-Engineering-Tech-Scheme-of-Studies.pdf"; Url = "https://uotnowshera.edu.pk/wp-content/uploads/2024/03/Semester-wise-Scheme-of-Studies-ENT-1.pdf" },
    @{ Name = "Civil-Engineering-Tech-Scheme-of-Studies-2021.pdf"; Url = "http://uotnowshera.edu.pk/wp-content/uploads/2021/06/Scheme-of-Studies-and-Course-Curriculum_21.pdf" },
    @{ Name = "Entrance-Test-Composition-2024.pdf"; Url = "https://uotnowshera.edu.pk/wp-content/uploads/2024/07/Entrance-Test-composition-2024.pdf" },
    @{ Name = "Hostel-Admission-Form-2022.pdf"; Url = "http://uotnowshera.edu.pk/wp-content/uploads/2022/10/Hostel-Admission-Form_22.pdf" }
)

foreach ($doc in $Docs) {
    $dest = Join-Path $OutDir $doc.Name
    Write-Host "Downloading $($doc.Name)..." -ForegroundColor Cyan
    try {
        Invoke-WebRequest -Uri $doc.Url -OutFile $dest -UseBasicParsing -TimeoutSec 60
        Write-Host "  [OK] Saved to $dest" -ForegroundColor Green
    } catch {
        Write-Host "  [WARN] Failed to download $($doc.Url): $($_.Exception.Message)" -ForegroundColor Yellow
    }
}
Write-Host "`nDone! Copy University-Knowledge-Base into your Career AI project's documents/ folder." -ForegroundColor Green
