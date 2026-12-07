$ErrorActionPreference = 'Stop'
foreach ($name in @('Word.Application', 'Kwps.Application')) {
    $app = $null
    $doc = $null
    try {
        $app = New-Object -ComObject $name
        $app.Visible = $false
        $app.DisplayAlerts = 0
        $app.AutomationSecurity = 3
        $app.Options.UpdateLinksAtOpen = $false
        $doc = $app.Documents.Open($env:REVIEW_DOC_INPUT, $false, $true, $false)
        $outputPath = $env:REVIEW_DOC_OUTPUT
        $fileFormat = 12
        $doc.SaveAs([ref]$outputPath, [ref]$fileFormat)
        exit 0
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
    } finally {
        if ($null -ne $doc) { $doc.Close(0) }
        if ($null -ne $app) { $app.Quit() }
    }
}
exit 1
