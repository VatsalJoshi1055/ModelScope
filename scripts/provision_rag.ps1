param(
    [switch]$ConfirmProvision
)

if (-not $ConfirmProvision) {
    Write-Error "Refusing to create OpenSearch resources. Re-run with -ConfirmProvision after cost review."
    exit 1
}

$ErrorActionPreference = "Stop"
$region = "us-east-2"
$profile = "modelscope"
$group = "modelscope-rag"
$collection = "modelscope-rag"
$endpoint = "https://aoss.$region.amazonaws.com"

function Invoke-Aoss {
    param([string[]]$Arguments)
    & aws @Arguments --profile $profile --region $region --endpoint-url $endpoint
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$role = aws cloudformation describe-stack-resources --stack-name modelscope --profile $profile --region $region --query "StackResources[?LogicalResourceId=='ApiFunctionRole'].PhysicalResourceId" --output text
if (-not $role -or $role -eq "None") { throw "Lambda role was not found. Deploy the stack first." }
$roleArn = aws iam get-role --role-name $role --profile $profile --query "Role.Arn" --output text
$callerArn = aws sts get-caller-identity --profile $profile --query "Arn" --output text
Write-Output "lambda_role=$roleArn"

$policyDir = Join-Path $env:TEMP "modelscope-rag-policies"
New-Item -ItemType Directory -Force -Path $policyDir | Out-Null
$env:RAG_ROLE_ARN = $roleArn
$env:RAG_CALLER_ARN = $callerArn
$env:RAG_POLICY_DIR = $policyDir
python -c @"
import json, os
from pathlib import Path
name = 'modelscope-rag'
out = Path(os.environ['RAG_POLICY_DIR'])
(out / 'encryption.json').write_text(json.dumps({'Rules': [{'ResourceType': 'collection', 'Resource': [f'collection/{name}']}], 'AWSOwnedKey': True}), encoding='utf-8')
(out / 'network.json').write_text(json.dumps([{'Rules': [{'ResourceType': 'collection', 'Resource': [f'collection/{name}']}, {'ResourceType': 'dashboard', 'Resource': [f'collection/{name}']}], 'AllowFromPublic': True}]), encoding='utf-8')
(out / 'data.json').write_text(json.dumps([{'Rules': [{'ResourceType': 'index', 'Resource': [f'index/{name}/*'], 'Permission': ['aoss:CreateIndex', 'aoss:DescribeIndex', 'aoss:UpdateIndex', 'aoss:DeleteIndex', 'aoss:ReadDocument', 'aoss:WriteDocument']}, {'ResourceType': 'collection', 'Resource': [f'collection/{name}'], 'Permission': ['aoss:DescribeCollectionItems']}], 'Principal': [os.environ['RAG_ROLE_ARN'], os.environ['RAG_CALLER_ARN']]}]), encoding='utf-8')
"@
$encryption = "file://$($policyDir -replace '\\','/')/encryption.json"
$network = "file://$($policyDir -replace '\\','/')/network.json"
$data = "file://$($policyDir -replace '\\','/')/data.json"

foreach ($policy in @(
    @{ Name = "modelscope-rag-encryption"; Type = "encryption"; Document = $encryption },
    @{ Name = "modelscope-rag-network"; Type = "network"; Document = $network }
)) {
    $names = aws opensearchserverless list-security-policies --type $policy.Type --profile $profile --region $region --endpoint-url $endpoint --query "securityPolicySummaries[?name=='$($policy.Name)'].name" --output text
    if (-not $names) {
        Invoke-Aoss @("opensearchserverless", "create-security-policy", "--name", $policy.Name, "--type", $policy.Type, "--policy", $policy.Document)
    }
}
$access = aws opensearchserverless list-access-policies --type data --profile $profile --region $region --endpoint-url $endpoint --query "accessPolicySummaries[?name=='modelscope-rag-data'].name" --output text
if (-not $access) {
    Invoke-Aoss @("opensearchserverless", "create-access-policy", "--name", "modelscope-rag-data", "--type", "data", "--policy", $data)
} else {
    Invoke-Aoss @("opensearchserverless", "update-access-policy", "--name", "modelscope-rag-data", "--type", "data", "--policy", $data, "--policy-version", (aws opensearchserverless get-access-policy --name modelscope-rag-data --type data --profile $profile --region $region --endpoint-url $endpoint --query "accessPolicyDetail.policyVersion" --output text))
}

$existingGroup = aws opensearchserverless batch-get-collection-group --names $group --profile $profile --region $region --endpoint-url $endpoint --query "collectionGroupDetails[0].name" --output text 2>$null
if (-not $existingGroup -or $existingGroup -eq "None") {
    Invoke-Aoss @(
        "opensearchserverless", "create-collection-group",
        "--name", $group,
        "--generation", "NEXTGEN",
        "--standby-replicas", "ENABLED",
        "--capacity-limits", "minIndexingCapacityInOCU=0,maxIndexingCapacityInOCU=2,minSearchCapacityInOCU=0,maxSearchCapacityInOCU=2"
    )
}
$existing = aws opensearchserverless batch-get-collection --names $collection --profile $profile --region $region --endpoint-url $endpoint --query "collectionDetails[0].id" --output text 2>$null
if (-not $existing -or $existing -eq "None") {
    Invoke-Aoss @(
        "opensearchserverless", "create-collection",
        "--name", $collection,
        "--type", "VECTORSEARCH",
        "--collection-group-name", $group,
        "--standby-replicas", "ENABLED"
    )
}

for ($attempt = 0; $attempt -lt 40; $attempt++) {
    $status = aws opensearchserverless batch-get-collection --names $collection --profile $profile --region $region --endpoint-url $endpoint --query "collectionDetails[0].status" --output text
    Write-Output "collection_status=$status"
    if ($status -eq "ACTIVE") { break }
    if ($status -eq "FAILED") { throw "OpenSearch collection creation failed." }
    Start-Sleep -Seconds 10
}

$collectionId = aws opensearchserverless batch-get-collection --names $collection --profile $profile --region $region --endpoint-url $endpoint --query "collectionDetails[0].id" --output text
Invoke-Aoss @("opensearchserverless", "update-collection", "--id", $collectionId, "--vector-options", "ServerlessVectorAcceleration=DISABLED")
$limits = aws opensearchserverless batch-get-collection-group --names $group --profile $profile --region $region --endpoint-url $endpoint --output json
Write-Output $limits
if ($limits -notmatch "NEXTGEN") {
    throw "Collection group is not NEXTGEN. Stopping before any Classic capacity is left running."
}
if ($limits -notmatch "minIndexingCapacityInOCU" -or $limits -notmatch "0\.0" ) {
    throw "Scale-to-zero minimums are not zero. Delete the collection group before continuing."
}
Write-Output "nextgen_scale_to_zero=verified"
