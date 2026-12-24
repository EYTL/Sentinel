terraform {
  # 1.10 or newer: the S3 backend in envs/dev locks state with a lock file in the bucket
  # (use_lockfile), so no DynamoDB table is needed.
  required_version = ">= 1.10.0, < 2.0.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # No backend block on purpose: bootstrap creates the bucket that every other state lives in,
  # so its own (tiny) state stays on your laptop in terraform.tfstate. It is git-ignored.
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project    = "sentinel"
      managed_by = "terraform"
      stack      = "bootstrap"
    }
  }
}
