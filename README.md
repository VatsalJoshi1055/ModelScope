# ModelScope

ModelScope compares language models on the same questions and keeps the measurements. Accuracy, latency, throughput, token use, and reliability come from real API responses. The app does not invent scores.

The live site is [https://dwxzefo8yqj8z.cloudfront.net](https://dwxzefo8yqj8z.cloudfront.net). Anyone can read the saved runs. Starting a benchmark or ingesting documents requires the administrator token.

The verified Groq free-tier models are:

- `openai/gpt-oss-20b`
- `openai/gpt-oss-120b`
- `qwen/qwen3.8-27b`

## Technology stack

- React, TypeScript, and Vite, with plain CSS, Recharts, and Lucide
- Python FastAPI, served by Mangum on AWS Lambda
- Groq free-tier chat completions for the model calls
- Amazon Bedrock Titan Text Embeddings V2 for 1024-dimensional embeddings
- Amazon OpenSearch Serverless NextGen for cosine k-NN search
- DynamoDB for saved runs, SQLite for local development
- S3 and CloudFront for the website, plus a private bucket for source documents
- AWS SAM and CloudFormation for the application stack

LangChain is used only for `RecursiveCharacterTextSplitter`. There is no managed Bedrock Knowledge Base.

## Genuine benchmark results

The 20-question comparison, run `25a524b0435d`, asked each model the same 20 items. All 60 calls completed.

| Model | Accuracy | Median latency | Throughput |
| --- | ---: | ---: | ---: |
| GPT-OSS 20B | 95% (19/20) | 263 ms | 960 tok/s |
| GPT-OSS 120B | 95% (19/20) | 356 ms | 480 tok/s |
| Qwen 3.8 27B | 80% (16/20) | 292 ms | 436 tok/s |

Latency is the wall-clock time of the Groq HTTP call, including network and queue time. Throughput is Groq's completion-token count divided by Groq's completion time.

The RAG run `1aca7e989522` asked 10 questions whose answers exist only in the private Harborline documents. Each model answered every question twice, once alone and once with retrieved context. That is 60 calls and 0 API failures.

| Model | Without RAG | With RAG | End-to-end median | Source hits |
| --- | ---: | ---: | ---: | ---: |
| GPT-OSS 20B | 0/10 | 10/10 | 634 ms | 10/10 |
| GPT-OSS 120B | 0/10 | 10/10 | 684 ms | 10/10 |
| Qwen 3.8 27B | 0/10 | 10/10 | 630 ms | 10/10 |

Median embedding time was 178 ms. Median vector search time was 154 ms. The first search after the collection woke from zero took about 24 seconds. On this set, either smaller model with retrieval scored 100%, and the 120B model without the documents scored 0%. For the grant amount, that model guessed `$5,000` alone and answered `48250` after the matching chunk was retrieved.

## AWS architecture

The SAM stack is `modelscope` in `us-east-2`. `scripts/deploy.ps1` refuses to run unless `-ConfirmDeploy` is passed. The OpenSearch collection group is created separately by `scripts/provision_rag.ps1 -ConfirmProvision`.

- **CloudFront** serves the live site. Requests to `/api/*` go to API Gateway and are not cached. Static files come from a private S3 bucket through origin access control.
- **API Gateway** is an HTTP API that invokes one Lambda function.
- **Lambda** `modelscope-api` runs the FastAPI app with 256 MB of memory and a 60 second timeout. The browser advances a benchmark one retrieval or one model call at a time.
- **DynamoDB** table `modelscope-results` stores both the original runs (`RUN#`) and the RAG runs (`RAGRUN#`, `RAGDOC#`). Capacity is 5 read and 5 write units on the table and on the `gsi1` index.
- **S3** holds the frontend build and, in a second private bucket, the original knowledge-base files.
- **Bedrock** embeds text with `amazon.titan-embed-text-v2:0`. The function may invoke only that model.
- **OpenSearch Serverless NextGen** collection `modelscope-rag` stores the vectors. Minimum indexing and search capacity are 0, so idle compute scales to zero after 10 minutes. The maximum is 2 OCUs for each. Index `modelscope-chunks` uses cosine k-NN, and GPU index builds are disabled.
- **IAM** limits the function to this table, these buckets, that embedding model, and this collection.
- **CloudWatch Logs** keeps `/aws/lambda/modelscope-api` for 3 days. Lambda writes there when it runs. The application is not hosted in CloudWatch.

The template does not use Route 53, a custom domain, EC2, RDS, a NAT gateway, or a load balancer. Groq and administrator secrets are `NoEcho` parameters passed from the shell at deploy time.

## RAG pipelines

Ingestion handles one document per request:

1. The original markdown is stored in the private knowledge bucket.
2. `RecursiveCharacterTextSplitter` splits it at 1,000 characters with 200 characters of overlap.
3. Titan returns a normalized 1,024-number vector.
4. OpenSearch stores the vector with the chunk text, chunk id, document id, and content hash.
5. A document whose text hash is already indexed is skipped. A changed document deletes its old vectors and is embedded again. A failure is saved as `failed`.

Retrieval happens once per question and is reused for every model:

1. The question is embedded with the same Titan settings.
2. OpenSearch returns the top 3 chunks and their scores.
3. The prompt contains that context and the question. The model is told to answer only from the context.
4. The call uses the same Groq settings as the normal benchmark: temperature 0, 64 max tokens, and low reasoning effort.
5. The existing scorers mark the answer. The row stores the chunks, scores, and the embedding, retrieval, model, and end-to-end times.

## Local setup

Requirements: Python 3.13, Node.js, and a Groq free-tier API key.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
cd ..\frontend
npm install
```

Create `.env` in the repository root. It is gitignored. `.env.example` lists the names only.

```text
GROQ_API_KEY=your_groq_key
MODELSCOPE_ADMIN_TOKEN=a_long_random_string
```

Start the API and the site:

```powershell
cd backend
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173`. Paste the administrator token into Run benchmark or RAG Benchmark. The token stays in that browser session and is not written into the frontend.

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -m "not smoke"
.\.venv\Scripts\python -m pytest -m smoke
cd ..\frontend
npm run build
```

The smoke test sends one live Groq request to each model. The other tests use a fake client.

## API

| Method | Path | Who can call it |
| --- | --- | --- |
| GET | `/api/health`, `/api/models`, `/api/categories`, `/api/stats` | Anyone |
| GET | `/api/benchmarks`, `/api/benchmarks/{id}` | Anyone |
| POST | `/api/benchmarks`, `/api/benchmarks/{id}/step`, `/api/benchmarks/{id}/cancel` | Administrator |
| GET | `/api/rag/documents`, `/api/rag/benchmarks`, `/api/rag/benchmarks/{id}` | Anyone |
| POST | `/api/rag/ingest`, `/api/rag/benchmarks`, `/api/rag/benchmarks/{id}/step`, `/api/rag/benchmarks/{id}/cancel` | Administrator |

Writes send `X-Admin-Token`. The comparison does not log the token.

## Project map

```text
backend/app/main.py            HTTP routes and the administrator check
backend/app/benchmark.py       One scored model call per step
backend/app/groq_client.py     Groq client
backend/app/scoring.py         Deterministic scoring
backend/app/question_bank.py   50 reference questions
backend/app/rag/              Ingestion, retrieval, and the RAG benchmark
frontend/src/pages/           Dashboard, run, compare, history, and RAG Benchmark
infra/template.yaml           SAM template
scripts/deploy.ps1            Application deploy
scripts/provision_rag.ps1     NextGen collection group and collection
```

## Remove the RAG resources

These commands remove the knowledge bucket and the OpenSearch collection. They do not delete the website or the original benchmark rows. Look up the ids in your own account rather than reusing another deployment's ids.

```powershell
$account = aws sts get-caller-identity --profile modelscope --query Account --output text
aws s3 rm "s3://modelscope-knowledge-$account-us-east-2" --recursive --profile modelscope --region us-east-2
$collection = aws opensearchserverless batch-get-collection --names modelscope-rag --profile modelscope --region us-east-2 --endpoint-url https://aoss.us-east-2.amazonaws.com --query "collectionDetails[0].id" --output text
$group = aws opensearchserverless batch-get-collection-group --names modelscope-rag --profile modelscope --region us-east-2 --endpoint-url https://aoss.us-east-2.amazonaws.com --query "collectionGroupDetails[0].id" --output text
aws opensearchserverless delete-collection --id $collection --profile modelscope --region us-east-2 --endpoint-url https://aoss.us-east-2.amazonaws.com
aws opensearchserverless delete-collection-group --id $group --profile modelscope --region us-east-2 --endpoint-url https://aoss.us-east-2.amazonaws.com
aws opensearchserverless delete-access-policy --name modelscope-rag-data --type data --profile modelscope --region us-east-2 --endpoint-url https://aoss.us-east-2.amazonaws.com
aws opensearchserverless delete-security-policy --name modelscope-rag-network --type network --profile modelscope --region us-east-2 --endpoint-url https://aoss.us-east-2.amazonaws.com
aws opensearchserverless delete-security-policy --name modelscope-rag-encryption --type encryption --profile modelscope --region us-east-2 --endpoint-url https://aoss.us-east-2.amazonaws.com
```

Then remove `KnowledgeBucket` from the template and deploy again so CloudFormation deletes that bucket. Do not delete the whole stack if you want to keep the site.

In the console, Bedrock shows Titan embedding requests, OpenSearch Serverless shows collection group `modelscope-rag`, and DynamoDB table `modelscope-results` keeps `RUN#` items separate from `RAGRUN#` items.
