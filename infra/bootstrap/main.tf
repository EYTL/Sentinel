# bootstrap: run ONCE, by hand, before anything else (Gate 6, Floor 1: Base camp).
#
#   1. The AWS Budget, so the very first apply already watches the bill.
#   2. The S3 bucket that holds the Terraform state of envs/dev.
#
# Nothing here costs money on its own: the first two budgets in an account are free, and an
# almost-empty S3 bucket costs a fraction of a cent a month.

data "aws_caller_identity" "current" {}

# ---------------------------------------------------------------------------------------------
# 1. Budget first. The rule: nothing that can cost money exists before this does.
# ---------------------------------------------------------------------------------------------
resource "aws_budgets_budget" "monthly" {
  name         = "sentinel-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Count spend BEFORE credits. On the free plan, credits make the real bill look like zero
  # while they quietly run out; this way the alert tells you what you are actually using.
  cost_types {
    include_credit = false
    include_refund = false
  }

  # Email when real spend passes half the budget...
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 50
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }

  # ...and when AWS forecasts that the month will go over it.
  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = [var.alert_email]
  }
}

# ---------------------------------------------------------------------------------------------
# 2. The state bucket. Bucket names are global across all of AWS, so the account id goes in it.
# ---------------------------------------------------------------------------------------------
resource "aws_s3_bucket" "state" {
  bucket = "sentinel-tfstate-${data.aws_caller_identity.current.account_id}"

  # false: Terraform refuses to delete the bucket while it still holds state files.
  # Empty it by hand at the very end of the project (see the teardown checklist).
  force_destroy = false
}

# Every write keeps the old version, so a bad apply can be undone by restoring the state file.
resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# State can hold resource details you don't want on the internet: block every kind of public access.
resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# Old state versions are only useful for a few weeks; delete them after 30 days so they don't pile up.
resource "aws_s3_bucket_lifecycle_configuration" "state" {
  bucket = aws_s3_bucket.state.id

  rule {
    id     = "expire-old-state-versions"
    status = "Enabled"

    filter {}

    noncurrent_version_expiration {
      noncurrent_days = 30
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  depends_on = [aws_s3_bucket_versioning.state]
}

# Refuse any request that isn't HTTPS.
resource "aws_s3_bucket_policy" "state" {
  bucket = aws_s3_bucket.state.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.state.arn, "${aws_s3_bucket.state.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })

  depends_on = [aws_s3_bucket_public_access_block.state]
}
