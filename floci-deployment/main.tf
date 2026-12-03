variable "team" {
  default = "1"
}

# Provider para Floci (emulador local)
provider "aws" {
  region                      = "us-east-1"
  access_key                  = "test"
  secret_key                  = "test"
  skip_credentials_validation = true
  skip_metadata_api_check     = true
  skip_requesting_account_id  = true
  s3_use_path_style           = true

  endpoints {
    s3       = "http://localhost:4566"
    sqs      = "http://localhost:4566"
    dynamodb = "http://localhost:4566"
  }
}

resource "aws_sqs_queue" "jobs_queue" {
  name = "ccu4-jobs-team-${var.team}"
}

resource "aws_s3_bucket" "data_bucket" {
  bucket = "ccu4-data-bucket-team-${var.team}"
}

resource "aws_s3_bucket_notification" "bucket_notification" {
  bucket = aws_s3_bucket.data_bucket.id

  queue {
    queue_arn = aws_sqs_queue.jobs_queue.arn
    events    = ["s3:ObjectCreated:*"]
  }
}

resource "aws_dynamodb_table" "state_table" {
  name         = "ccu4-state-team-${var.team}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "JobId"

  attribute {
    name = "JobId"
    type = "S"
  }
}
