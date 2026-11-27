# Vercel Deployment Verification Script
# Run this after deployment completes to verify all endpoints

$BaseUrl = "https://codelens-rosy.vercel.app"
$Green = "Green"
$Red = "Red"

Write-Host "`n=== CodeLens Deployment Verification ===" -ForegroundColor Cyan
Write-Host "Testing: $BaseUrl`n"

function Test-Endpoint {
    param(
        [string]$Url,
        [string]$Method = "GET",
        [string]$Body = $null,
        [string]$Description
    )
    
    Write-Host "Testing: $Description" -NoNewline
    
    try {
        $params = @{
            Uri = $Url
            Method = $Method
            TimeoutSec = 10
        }
        
        if ($Body) {
            $params.Body = $Body
            $params.ContentType = "application/json"
        }
        
        $response = Invoke-WebRequest @params -UseBasicParsing
        
        if ($response.StatusCode -ge 200 -and $response.StatusCode -lt 300) {
            Write-Host " ✓ PASS" -ForegroundColor $Green
            Write-Host "   Status: $($response.StatusCode)" -ForegroundColor Gray
            return $true
        } else {
            Write-Host " ✗ FAIL" -ForegroundColor $Red
            Write-Host "   Status: $($response.StatusCode)" -ForegroundColor Gray
            return $false
        }
    } catch {
        Write-Host " ✗ FAIL" -ForegroundColor $Red
        Write-Host "   Error: $($_.Exception.Message)" -ForegroundColor Gray
        return $false
    }
}

# Test Frontend
Write-Host "`n--- Frontend Tests ---" -ForegroundColor Yellow
Test-Endpoint -Url "$BaseUrl/" -Description "Home Page"

# Test Backend API
Write-Host "`n--- Backend API Tests ---" -ForegroundColor Yellow
Test-Endpoint -Url "$BaseUrl/api/health" -Description "Health Check"
Test-Endpoint -Url "$BaseUrl/api/reviews" -Description "List Reviews"

# Test Code Analysis (requires body)
Write-Host "`nTesting: Code Analysis Endpoint" -NoNewline
try {
    $testBody = @{
        code = "print('hello world')"
        language = "python"
        title = "Test Review"
        use_ai = $false
    } | ConvertTo-Json
    
    $response = Invoke-WebRequest -Uri "$BaseUrl/api/reviews/analyze" -Method POST -Body $testBody -ContentType "application/json" -TimeoutSec 15 -UseBasicParsing
    
    if ($response.StatusCode -eq 200) {
        Write-Host " ✓ PASS" -ForegroundColor $Green
        $result = $response.Content | ConvertFrom-Json
        Write-Host "   Score: $($result.score)" -ForegroundColor Gray
        Write-Host "   Findings: $($result.findings.Count)" -ForegroundColor Gray
    } else {
        Write-Host " ✗ FAIL" -ForegroundColor $Red
        Write-Host "   Status: $($response.StatusCode)" -ForegroundColor Gray
    }
} catch {
    Write-Host " ✗ FAIL" -ForegroundColor $Red
    Write-Host "   Error: $($_.Exception.Message)" -ForegroundColor Gray
}

Write-Host "`n=== Verification Complete ===`n" -ForegroundColor Cyan
