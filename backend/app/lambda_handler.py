"""AWS Lambda entry point. SAM sets MODELSCOPE_STORAGE=dynamodb."""

from mangum import Mangum

from app.main import app

handler = Mangum(app)
