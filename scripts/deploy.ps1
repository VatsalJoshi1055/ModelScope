param(
    [switch]$ConfirmDeploy
)

if (-not $ConfirmDeploy) {
    Write-Error "Refusing to deploy. Run this only after cloud provisioning is explicitly authorized."
    exit 1
}

$ErrorActionPreference = "Stop"
if (-not $env:GROQ_API_KEY -or -not $env:MODELSCOPE_ADMIN_TOKEN) {
    Write-Error "Export GROQ_API_KEY and MODELSCOPE_ADMIN_TOKEN in the shell first. Do not paste them into this file."
    exit 1
}

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
sam build --template-file infra/template.yaml
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# sam build on Windows installs host binaries. Lambda needs Linux wheels.
$target = Join-Path $root ".aws-sam\build\ApiFunction"
Get-ChildItem -Path $target -Recurse -Include *.pyd,*.dll -File -ErrorAction SilentlyContinue | Remove-Item -Force
python -m pip install --disable-pip-version-check --no-cache-dir `
    --requirement (Join-Path $root "backend\requirements.txt") `
    --platform manylinux2014_x86_64 `
    --implementation cp `
    --python-version 3.13 `
    --only-binary=:all: `
    --upgrade `
    --target $target
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$linuxBinary = Get-ChildItem -Path (Join-Path $target "pydantic_core") -Filter "*.so" -File -ErrorAction SilentlyContinue
if (-not $linuxBinary) {
    Write-Error "Lambda package is missing the Linux pydantic_core binary."
    exit 1
}

sam deploy `
    --template-file .aws-sam/build/template.yaml `
    --stack-name modelscope `
    --region us-east-2 `
    --profile modelscope `
    --capabilities CAPABILITY_IAM `
    --resolve-s3 `
    --no-confirm-changeset `
    --no-fail-on-empty-changeset `
    --parameter-overrides "GroqApiKey=$env:GROQ_API_KEY AdminToken=$env:MODELSCOPE_ADMIN_TOKEN"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$bucket = aws cloudformation describe-stacks --stack-name modelscope --region us-east-2 --profile modelscope --query "Stacks[0].Outputs[?OutputKey=='FrontendBucketName'].OutputValue" --output text
aws s3 sync frontend/dist "s3://$bucket" --region us-east-2 --profile modelscope
$distribution = aws cloudformation describe-stacks --stack-name modelscope --region us-east-2 --profile modelscope --query "Stacks[0].Outputs[?OutputKey=='WebsiteUrl'].OutputValue" --output text
Write-Output $distribution
